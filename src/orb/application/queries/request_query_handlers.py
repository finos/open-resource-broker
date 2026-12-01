"""Query handlers for request domain queries.

Naming convention: a query handler that writes as a side effect of answering
(syncing machine and request state from the provider and persisting it) carries
the ``SyncAnd`` prefix, so the name tells the reader the query is not read-only.
Split a sync path into its own command when it needs its own failure or retry
semantics.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Any, Optional

from orb.application.base.handlers import BaseQueryHandler
from orb.application.decorators import query_handler
from orb.application.dto.queries import (
    ListReclaimedMachinesQuery,
    SyncAndGetRequestQuery,
    SyncAndListActiveRequestsQuery,
    SyncAndListReturnRequestsQuery,
)
from orb.application.dto.responses import RequestDTO
from orb.application.factories.request_dto_factory import RequestDTOFactory
from orb.application.machine.dto import MachineDTO
from orb.application.ports.cache_service_port import CacheServicePort
from orb.application.request.queries import ListRequestsQuery
from orb.application.services.deadline_release_service import DeadlineReleaseService
from orb.application.services.machine_sync_service import MachineSyncService
from orb.application.services.orchestration.dtos import Paginated
from orb.application.services.orchestration.page_cursor import KeysetPaginated
from orb.application.services.provider_registry_service import ProviderRegistryService
from orb.application.services.request_query_service import RequestQueryService
from orb.application.services.request_reconciler import RequestSyncSettings, is_recently_synced
from orb.application.services.request_status_service import RequestStatusService
from orb.domain.base import UnitOfWorkFactory
from orb.domain.base.exceptions import EntityNotFoundError, ProviderContractError
from orb.domain.base.pagination import (
    Position,
    SortSpec,
    StoragePage,
    paginate_in_memory,
)
from orb.domain.base.ports import ErrorHandlingPort, EventPublisherPort, LoggingPort
from orb.domain.base.ports.config_sections_port import ConfigSectionsPort
from orb.domain.base.ports.config_value_port import ConfigValuePort
from orb.domain.request.fulfilment_state_machine import FulfilmentStateMachine
from orb.domain.services.generic_filter_service import GenericFilterService


@query_handler(SyncAndGetRequestQuery)
class SyncAndGetRequestHandler(BaseQueryHandler[SyncAndGetRequestQuery, RequestDTO]):
    """Handler for getting request details with live provider sync.

    For non-terminal requests this handler refreshes machine state from the
    provider and persists any changes before returning. See ADR-0001.
    """

    _deadline_release: Optional[DeadlineReleaseService] = None

    def __init__(
        self,
        uow_factory: UnitOfWorkFactory,
        logger: LoggingPort,
        error_handler: ErrorHandlingPort,
        provider_registry_service: ProviderRegistryService,
        machine_sync_service: MachineSyncService,
        cache_service: CacheServicePort,
        event_publisher: EventPublisherPort,
        state_machine: FulfilmentStateMachine,
        deadline_release: Optional[DeadlineReleaseService] = None,
    ) -> None:
        """Initialize the instance."""
        super().__init__(logger, error_handler)
        self.uow_factory = uow_factory
        self._deadline_release = deadline_release
        self._provider_registry_service = provider_registry_service
        self._machine_sync_service = machine_sync_service
        self._cache_service = cache_service
        self.event_publisher = event_publisher

        self._query_service = RequestQueryService(uow_factory, logger)
        self._state_machine = state_machine
        self._status_service = RequestStatusService(
            uow_factory,
            logger,
            state_machine=self._state_machine,
            event_publisher=event_publisher,
            deadline_release=deadline_release,
        )
        self._dto_factory = RequestDTOFactory()

    async def execute_query(self, query: SyncAndGetRequestQuery) -> RequestDTO:
        """Execute sync-and-get request query."""
        self.logger.info("Getting request details for: %s", query.request_id)

        try:
            if (
                not query.skip_cache
                and self._cache_service
                and self._cache_service.is_caching_enabled()
            ):
                cached_result = self._cache_service.get_cached_request(query.request_id)
                if cached_result:
                    self.logger.info("Cache hit for request: %s", query.request_id)
                    return cached_result

            request = await self._query_service.get_request(query.request_id)

            if query.lightweight:
                # No provider round-trip on the lightweight path, so the only
                # signal that can move an expired request is the deadline sweep.
                # It is safe to run here because there is no later provider
                # verdict that it could stale-short-circuit.
                request = await self._evaluate_deadline_and_persist(request)
                request_dto = self._dto_factory.create_from_domain(request, [])
                self.logger.info("Retrieved lightweight request: %s", query.request_id)
                return request_dto

            # Read-through sync: refresh the read model (DB) from live AWS state before
            # returning. This is intentional — the DB is a cache of provider state, and
            # status queries must reflect reality. Do NOT remove this in the name of
            # "CQRS purity". A query refreshing its own read model is not a domain command;
            # no domain invariants are enforced here, no domain events are raised.
            # The alternative (background polling) requires infrastructure that doesn't
            # exist yet. If you want to remove this, implement a background sync first.
            #
            # Terminal requests are immutable — skip the provider describe round-trip
            # and return the persisted machines directly.
            db_machines: list = []
            # A request the create flow has not yet recorded any resource for
            # has nothing to ask the provider about; serve it as stored too.
            if request.awaiting_resources:
                # Nothing to poll, but an expired deadline can still end it.
                request = await self._evaluate_deadline_and_persist(request)
            if request.status.is_terminal() or request.awaiting_resources:
                self._enqueue_owed_release(request)
                db_machines = await self._query_service.get_machines_for_request(request)
                # Terminal requests skip the live provider sync — return persisted data.
                # first/last_status_check are stamped by MachineSyncService during the
                # sync cycle that produced the terminal status transition.
                return self._dto_factory.create_from_domain(request, db_machines)
            try:
                await self._machine_sync_service.populate_missing_machine_ids(request)
                # populate_missing_machine_ids writes to the DB via the
                # PopulateMachineIdsCommand but does not refresh the local
                # ``request`` variable. Re-read so subsequent steps see
                # the updated machine_ids — without this, the status
                # update path below sees stale (often empty) machine_ids
                # and the successful_count reconciliation can't fire.
                request = await self._query_service.get_request(query.request_id)
                db_machines = await self._query_service.get_machines_for_request(request)
                (
                    provider_machines,
                    provider_metadata,
                ) = await self._machine_sync_service.fetch_provider_machines(request, db_machines)
                synced_machines, _ = await self._machine_sync_service.sync_machines_with_provider(
                    request, db_machines, provider_machines
                )
                new_status, status_message = self._status_service.determine_status_from_machines(
                    db_machines, synced_machines, request, provider_metadata
                )
                if new_status:
                    await self._status_service.update_request_status(
                        request,
                        new_status,
                        status_message or "",
                        provider_metadata,
                        provider_machines,
                    )
                request = await self._query_service.get_request(query.request_id)

                # Deadline sweep runs AFTER the provider sync so the latest
                # provider verdict is applied first. A pre-sync sweep on stale DB
                # counts could flip the request to a terminal outcome and then
                # permanently short-circuit further reconciliation — the exact
                # bug the PARTIAL_PENDING holding state exists to prevent. Only a
                # request that is genuinely still non-terminal AND past its
                # deadline after the fresh sync is swept here.
                request = await self._evaluate_deadline_and_persist(request)
            except ProviderContractError:
                raise
            except Exception as sync_err:
                self.logger.warning(
                    "Error syncing request %s, returning stored state: %s",
                    query.request_id,
                    sync_err,
                )
                return self._dto_factory.create_from_domain(request, db_machines)

            # first/last_status_check are now stamped by MachineSyncService.sync_machines_with_provider
            # which already runs above and performs the write in the correct command layer.
            machine_objects = await self._query_service.get_machines_for_request(request)
            request_dto = self._dto_factory.create_from_domain(request, machine_objects)

            # Only cache terminal requests.  Non-terminal requests (in_progress,
            # pending, provisioning) must be re-synced against the provider on
            # every poll so that status transitions (→ completed, → failed) are
            # picked up promptly.  Caching in_progress responses causes the
            # poll loop to receive stale status for the full TTL window and the
            # request appears stuck until the cache expires.
            if (
                self._cache_service
                and self._cache_service.is_caching_enabled()
                and request.status.is_terminal()
            ):
                self._cache_service.cache_request(query.request_id, request_dto)

            self.logger.info("Retrieved request: %s", query.request_id)
            return request_dto

        except EntityNotFoundError:
            self.logger.error("Request not found: %s", query.request_id)
            raise
        except Exception as e:
            self.logger.error("Failed to get request: %s", e)
            raise

    def _enqueue_owed_release(self, request) -> None:
        """Start the background release a terminal request owes; reads never wait for it."""
        if self._deadline_release is not None:
            self._deadline_release.enqueue_if_owed(request)

    async def _evaluate_deadline_and_persist(self, request):
        """Lazily sweep an expired request to terminal and persist the flip.

        Only writes when the status actually changes and the request is not
        already terminal. Uses a short OCC retry loop so a concurrent poll does
        not surface a raw ConcurrencyError on a read path. A persist failure is
        logged and the in-memory swept request is still returned.
        """

        from orb.domain.base.exceptions import ConcurrencyError

        if request.status.is_terminal():
            self._enqueue_owed_release(request)
            return request

        state_machine = self._state_machine
        try:
            swept = state_machine.evaluate_deadline(request, now=state_machine.now())
        except Exception as exc:
            # A malformed / test-double request whose deadline_at is not a real
            # datetime must never break the read path — skip the sweep.
            self.logger.debug("Deadline evaluation skipped: %s", exc)
            return request
        if swept is request or swept.status == request.status:
            return request

        _MAX_RETRIES = 3
        for attempt in range(_MAX_RETRIES + 1):
            try:
                with self.uow_factory.create_unit_of_work() as uow:
                    events = uow.requests.save(swept)
                # Publish only after commit so an OCC retry never emits the
                # same transition twice.
                for event in events or []:
                    self.event_publisher.publish(event)
                self._enqueue_owed_release(swept)
                return swept
            except ConcurrencyError:
                if attempt >= _MAX_RETRIES:
                    self.logger.warning(
                        "Deadline sweep persist lost the race for %s; returning in-memory state",
                        request.request_id.value,
                    )
                    return swept
                # Reload, re-evaluate, retry.
                reloaded = await self._query_service.get_request(str(request.request_id.value))
                if reloaded is None or reloaded.status.is_terminal():
                    return reloaded or swept
                swept = state_machine.evaluate_deadline(reloaded, now=state_machine.now())
                if swept is reloaded or swept.status == reloaded.status:
                    return reloaded
            except Exception as exc:
                self.logger.warning("Deadline sweep persist failed: %s", exc)
                return swept
        return swept


@query_handler(ListRequestsQuery)
class ListRequestsHandler(BaseQueryHandler[ListRequestsQuery, Paginated[RequestDTO]]):
    """Handler for listing requests with filtering."""

    def __init__(
        self,
        uow_factory: UnitOfWorkFactory,
        logger: LoggingPort,
        error_handler: ErrorHandlingPort,
        generic_filter_service: GenericFilterService,
    ) -> None:
        super().__init__(logger, error_handler)
        self.uow_factory = uow_factory
        self._generic_filter_service = generic_filter_service

    async def execute_query(self, query: ListRequestsQuery) -> Paginated[RequestDTO]:
        """Execute list requests query.

        Pipeline: load → status/template/type/provider filters → q → sort
                  → total → slice → DTO factory → filter_expressions.

        Pagination metadata reflects the post-filter total before the
        slice. ``filter_expressions`` operate on the DTO form and run
        after the slice; they should not be relied on for cross-page
        filtering.
        """
        self.logger.info("Listing requests with filters")

        try:
            with self.uow_factory.create_unit_of_work() as uow:
                spec = SortSpec.parse(getattr(query, "sort", None))
                start_idx = query.offset or 0
                next_position: Optional[Position] = None
                pushed = self._push_down(uow, query, spec)

                if pushed is not None:
                    # The database filtered, ordered and cut the page
                    requests = pushed.items
                    total_count = pushed.total_count
                    total_unfiltered = None  # the database counted only the filtered rows
                    next_position = pushed.next_position
                else:
                    requests = uow.requests.find_all()
                    total_unfiltered = len(requests)

                    if query.provider_name:
                        requests = [r for r in requests if r.provider_name == query.provider_name]

                    if query.provider_type:
                        requests = [r for r in requests if r.provider_type == query.provider_type]

                    if query.status:
                        from orb.domain.request.value_objects import RequestStatus

                        status_filter = RequestStatus(query.status)
                        requests = [r for r in requests if r.status == status_filter]

                    if query.template_id:
                        requests = [r for r in requests if r.template_id == query.template_id]

                    if query.request_type:
                        requests = [
                            r
                            for r in requests
                            if getattr(r, "request_type", None) == query.request_type
                        ]

                    # q: substring across user-visible fields
                    if getattr(query, "q", None):
                        needle = query.q.lower()  # type: ignore[union-attr]  # declared Optional; lower is only reached once the value is set
                        searchable = ("request_id", "template_id", "provider_api", "provider_name")
                        requests = [
                            r
                            for r in requests
                            if any(
                                needle in str(getattr(r, f, "") or "").lower() for f in searchable
                            )
                        ]

                    if query.start_time or query.end_time:
                        requests = [
                            r
                            for r in requests
                            if self._in_range(r.created_at, query.start_time, query.end_time)
                        ]

                    total_count = len(requests)

                    limit: Optional[int] = None
                    if query.limit is not None:
                        limit = min(query.limit, 1000)
                        if query.limit > 1000:
                            self.logger.warning(
                                "ListRequestsQuery.limit=%d clamped to 1000; "
                                "total_count=%d. Consumers needing full counts "
                                "should rely on total_count, not len(requests).",
                                query.limit,
                                total_count,
                            )

                    if spec is not None:
                        # Ordered by (sort text, id) after the cursor; the whole
                        # filtered set is held in memory for this backend/query.
                        in_memory = paginate_in_memory(
                            requests,
                            spec,
                            query.after,
                            limit,
                            id_of=lambda r: str(r.request_id),
                            skip=0 if query.after is not None else start_idx,
                        )
                        requests = in_memory.items
                        next_position = in_memory.next_position
                    elif limit is None:
                        requests = requests[start_idx:]
                    elif limit > 0:
                        requests = requests[start_idx : start_idx + limit]
                    else:
                        requests = []

                dto_factory = RequestDTOFactory()
                request_dtos = []
                for request in requests:
                    machines = []
                    if request.machine_ids:
                        machines = uow.machines.find_by_ids(request.machine_ids)

                    request_dto = dto_factory.create_from_domain(request, machines)
                    request_dtos.append(request_dto)

                if query.filter_expressions:
                    request_dicts = [dto.model_dump() for dto in request_dtos]
                    filtered_dicts = self._generic_filter_service.apply_filters(
                        request_dicts, query.filter_expressions
                    )
                    request_dtos = [RequestDTO.model_validate(d) for d in filtered_dicts]

                self.logger.info(
                    "Found %s requests (total: %s, unfiltered: %s)",
                    len(request_dtos),
                    total_count,
                    total_unfiltered,
                )
                if spec is not None:
                    return KeysetPaginated(
                        items=request_dtos,
                        total_count=total_count,
                        total_unfiltered=total_unfiltered,
                        next_position=next_position,
                    )
                return Paginated(
                    items=request_dtos,
                    total_count=total_count,
                    total_unfiltered=total_unfiltered,
                )

        except Exception as e:
            self.logger.error("Failed to list requests: %s", e)
            raise

    @staticmethod
    def _in_range(
        created_at: Optional[datetime], start: Optional[datetime], end: Optional[datetime]
    ) -> bool:
        """True when created_at lies within the inclusive bounds; naive values are UTC."""
        if created_at is None:
            return False
        if created_at.tzinfo is None:
            created_at = created_at.replace(tzinfo=timezone.utc)
        return (start is None or created_at >= start) and (end is None or created_at <= end)

    @staticmethod
    def _push_down(uow: Any, query: ListRequestsQuery, spec: Optional[SortSpec]) -> Any:
        """The page from the database, or None when this query must page in process.

        Only plain equality filters can be pushed down; free-text search,
        expression filters and an offset without a cursor cannot.
        """
        if (
            spec is None
            or query.limit is None
            or query.limit <= 0
            or getattr(query, "q", None)
            or query.filter_expressions
            or query.start_time
            or query.end_time
            or (query.offset and query.after is None)
        ):
            return None
        find_page = getattr(uow.requests, "find_page", None)
        if not callable(find_page):
            return None

        criteria: dict[str, str] = {}
        if query.status:
            from orb.domain.request.value_objects import RequestStatus

            criteria["status"] = RequestStatus(query.status).value
        if query.provider_name:
            criteria["provider_name"] = query.provider_name
        if query.provider_type:
            criteria["provider_type"] = query.provider_type
        if query.template_id:
            criteria["template_id"] = query.template_id
        if query.request_type:
            criteria["request_type"] = str(getattr(query.request_type, "value", query.request_type))

        page = find_page(criteria, spec, query.after, min(query.limit, 1000))
        return page if isinstance(page, StoragePage) else None


@query_handler(SyncAndListReturnRequestsQuery)
class SyncAndListReturnRequestsHandler(
    BaseQueryHandler[SyncAndListReturnRequestsQuery, Paginated[RequestDTO]]
):
    """Handler for listing return requests with live provider sync.

    Each non-terminal return request is refreshed from the provider and any
    state changes (including status transitions) are persisted before the
    response is assembled. See ADR-0001.
    """

    _config: ConfigSectionsPort | None = None

    def __init__(
        self,
        uow_factory: UnitOfWorkFactory,
        logger: LoggingPort,
        error_handler: ErrorHandlingPort,
        generic_filter_service: GenericFilterService,
        machine_sync_service: MachineSyncService,
        config: ConfigSectionsPort | None = None,
        event_publisher: Optional[EventPublisherPort] = None,
    ) -> None:
        super().__init__(logger, error_handler)
        self.uow_factory = uow_factory
        self._generic_filter_service = generic_filter_service
        self._machine_sync_service = machine_sync_service
        self._status_service = RequestStatusService(
            uow_factory, logger, event_publisher=event_publisher
        )
        self._query_service = RequestQueryService(uow_factory, logger)
        self._dto_factory = RequestDTOFactory()
        self._config = config

    async def execute_query(self, query: SyncAndListReturnRequestsQuery) -> Paginated[RequestDTO]:
        """Execute sync-and-list return requests query."""
        self.logger.info("Listing return requests")

        status_filter = None
        if query.status:
            from orb.domain.request.exceptions import RequestValidationError
            from orb.domain.request.value_objects import RequestStatus

            try:
                status_filter = RequestStatus(query.status).value
            except ValueError:
                valid = ", ".join(s.value for s in RequestStatus)
                raise RequestValidationError(
                    f"Invalid status '{query.status}'; expected one of: {valid}"
                ) from None

        try:
            with self.uow_factory.create_unit_of_work() as uow:
                from orb.domain.request.value_objects import RequestType

                return_requests = uow.requests.find_by_type(RequestType.RETURN)

            # Read-through sync: refresh each non-terminal return request from
            # live provider state so a return that has actually completed at the
            # provider transitions to COMPLETED in the DB.  Without this, a
            # caller polling list_return_requests would see a request stuck in
            # IN_PROGRESS forever and may retry the return — triggering
            # provider-side double-decrement (e.g. ASG capacity off by one).
            # List views read stored state first: a request the background
            # reconcile loop (or an earlier read) refreshed recently is served
            # as stored instead of calling the provider again.
            staleness_window = RequestSyncSettings.from_config(self._config).list_staleness_window
            for request in return_requests:
                if request.status.is_terminal():
                    continue
                if is_recently_synced(request, staleness_window):
                    continue
                try:
                    db_machines = await self._query_service.get_machines_for_request(request)
                    (
                        provider_machines,
                        provider_metadata,
                    ) = await self._machine_sync_service.fetch_provider_machines(
                        request, db_machines
                    )
                    (
                        synced_machines,
                        _,
                    ) = await self._machine_sync_service.sync_machines_with_provider(
                        request, db_machines, provider_machines
                    )
                    new_status, status_message = (
                        self._status_service.determine_status_from_machines(
                            db_machines, synced_machines, request, provider_metadata
                        )
                    )
                    if new_status:
                        await self._status_service.update_request_status(
                            request,
                            new_status,
                            status_message or "",
                            provider_metadata,
                            provider_machines,
                        )
                except Exception as sync_err:
                    self.logger.warning(
                        "Sync failed for return request %s, returning stored state: %s",
                        request.request_id.value,
                        sync_err,
                    )

            with self.uow_factory.create_unit_of_work() as uow:
                from orb.domain.request.value_objects import RequestType

                return_requests = uow.requests.find_by_type(RequestType.RETURN)

                request_dtos = []
                for request in return_requests:
                    machines = []
                    if request.machine_ids:
                        machines = uow.machines.find_by_ids(request.machine_ids)

                    request_dto = self._dto_factory.create_from_domain(request, machines)
                    request_dtos.append(request_dto)

                if query.provider_name:
                    request_dtos = [
                        r for r in request_dtos if r.provider_name == query.provider_name
                    ]

                if query.provider_type:
                    request_dtos = [
                        r for r in request_dtos if r.provider_type == query.provider_type
                    ]

                if query.status:
                    request_dtos = [r for r in request_dtos if r.status == status_filter]

                if query.machine_names:
                    machine_name_set = set(query.machine_names)
                    filtered = []
                    for dto in request_dtos:
                        dto_dict = dto.model_dump()
                        machines = (
                            dto_dict.get("machines") or dto_dict.get("machine_references") or []
                        )
                        names = {
                            m.get("name") or m.get("machine_id") or m.get("instance_id")
                            for m in machines
                            if isinstance(m, dict)
                        }
                        if names & machine_name_set:
                            filtered.append(dto)
                    request_dtos = filtered

                if query.filter_expressions:
                    request_dicts = [dto.model_dump() for dto in request_dtos]
                    filtered_dicts = self._generic_filter_service.apply_filters(
                        request_dicts, query.filter_expressions
                    )
                    request_dtos = [RequestDTO.model_validate(d) for d in filtered_dicts]

                # q + sort BEFORE slice so pagination is honest.
                if getattr(query, "q", None):
                    needle = str(query.q).lower()
                    searchable = (
                        "request_id",
                        "template_id",
                        "provider_api",
                        "provider_name",
                    )
                    request_dtos = [
                        d
                        for d in request_dtos
                        if any(needle in str(getattr(d, f, "") or "").lower() for f in searchable)
                    ]

                total_count = len(request_dtos)
                offset = query.offset or 0
                limit: Optional[int] = None
                if query.limit is not None:
                    limit = min(query.limit, 1000)
                    if query.limit > 1000:
                        self.logger.warning(
                            "SyncAndListReturnRequestsQuery.limit=%d clamped to 1000; "
                            "total_count=%d. Consumers needing full counts "
                            "should rely on total_count, not len(requests).",
                            query.limit,
                            total_count,
                        )

                spec = SortSpec.parse(getattr(query, "sort", None))
                next_position: Optional[Position] = None
                if spec is not None:
                    # Every return request was just refreshed from the provider, so
                    # the whole set is in memory; page it by (sort text, id).
                    in_memory = paginate_in_memory(
                        request_dtos,
                        spec,
                        query.after,
                        limit,
                        id_of=lambda d: str(d.request_id),
                        skip=0 if query.after is not None else offset,
                    )
                    request_dtos = in_memory.items
                    next_position = in_memory.next_position
                elif limit is None:
                    request_dtos = request_dtos[offset:]
                else:
                    request_dtos = request_dtos[offset : offset + limit] if limit > 0 else []

                self.logger.info(
                    "Found %s return requests (total: %s, offset: %s)",
                    len(request_dtos),
                    total_count,
                    offset,
                )
                if spec is not None:
                    return KeysetPaginated(
                        items=request_dtos,
                        total_count=total_count,
                        next_position=next_position,
                    )
                return Paginated(
                    items=request_dtos,
                    total_count=total_count,
                )

        except Exception as e:
            self.logger.error("Failed to list return requests: %s", e)
            raise


@query_handler(SyncAndListActiveRequestsQuery)
class SyncAndListActiveRequestsHandler(
    BaseQueryHandler[SyncAndListActiveRequestsQuery, Paginated[RequestDTO]]
):
    """Handler for listing active requests with live provider sync per request.

    Each non-terminal request on the returned page is refreshed from the provider
    in parallel and any state changes are persisted before the response is
    assembled. See ADR-0001.
    """

    _DEFAULT_SYNC_TIMEOUT: float = 30.0
    _config: ConfigValuePort | None = None
    _config_sections_port: ConfigSectionsPort | None = None
    _deadline_release: Optional[DeadlineReleaseService] = None

    def __init__(
        self,
        uow_factory: UnitOfWorkFactory,
        logger: LoggingPort,
        error_handler: ErrorHandlingPort,
        generic_filter_service: GenericFilterService,
        machine_sync_service: MachineSyncService,
        state_machine: FulfilmentStateMachine,
        config: ConfigValuePort | None = None,
        event_publisher: Optional[EventPublisherPort] = None,
        deadline_release: Optional[DeadlineReleaseService] = None,
        config_sections_port: ConfigSectionsPort | None = None,
    ) -> None:
        super().__init__(logger, error_handler)
        self.uow_factory = uow_factory
        self._deadline_release = deadline_release
        self._generic_filter_service = generic_filter_service
        self._machine_sync_service = machine_sync_service
        self._status_service = RequestStatusService(
            uow_factory,
            logger,
            state_machine=state_machine,
            event_publisher=event_publisher,
            deadline_release=deadline_release,
        )
        self._query_service = RequestQueryService(uow_factory, logger)
        self._dto_factory = RequestDTOFactory()
        self._sync_timeout: float = self._resolve_sync_timeout(config)
        self._config = config
        self._config_sections_port = config_sections_port

    def _resolve_sync_timeout(self, config: ConfigValuePort | None) -> float:
        """Read sync_timeout_seconds from performance config, falling back to default."""
        if config is None:
            return self._DEFAULT_SYNC_TIMEOUT
        try:
            app_cfg = config.app_config
            if app_cfg is not None and hasattr(app_cfg, "performance"):
                return float(app_cfg.performance.sync_timeout_seconds)
        except Exception:
            # Missing / malformed performance config falls back to the default
            # timeout rather than crashing the query handler on cold start.
            return self._DEFAULT_SYNC_TIMEOUT
        return self._DEFAULT_SYNC_TIMEOUT

    async def execute_query(self, query: SyncAndListActiveRequestsQuery) -> Paginated[RequestDTO]:
        """Execute sync-and-list active requests query.

        Pagination is applied before the per-row read-through sync to
        bound the AWS API call cost to one round per page rather than
        one per active request. As a consequence, ``q`` and ``sort`` are
        not honoured on this code path. ``total_count`` reflects the
        post-status-filter total.
        """
        self.logger.info("Listing active requests")

        try:
            with self.uow_factory.create_unit_of_work() as uow:
                if query.all_resources:
                    requests = uow.requests.find_all()
                else:
                    from orb.domain.request.value_objects import RequestStatus

                    active_statuses = [RequestStatus.PENDING, RequestStatus.IN_PROGRESS]
                    all_requests = uow.requests.find_all()
                    requests = [r for r in all_requests if r.status in active_statuses]

                if query.template_id:
                    requests = [r for r in requests if r.template_id == query.template_id]

                total_count = len(requests)
                limit = min(query.limit or 50, 1000)
                offset = query.offset or 0
                requests = requests[offset : offset + limit]

            # Read-through sync: refresh each request's read model from live AWS state.
            # See SyncAndGetRequestHandler for rationale — do NOT remove in the name of CQRS purity.
            # Run in parallel bounded by a semaphore so a 50-request page
            # stops costing 50× the AWS round-trip latency. The cap (8)
            # comes from typical EC2 DescribeInstances rate-limit
            # headroom; raise if the provider permits more.
            _sync_concurrency = asyncio.Semaphore(8)

            # List views read stored state first: a request the background
            # reconcile loop (or an earlier read) refreshed recently is served
            # as stored instead of calling the provider again.
            _staleness_window = RequestSyncSettings.from_config(
                self._config_sections_port
            ).list_staleness_window

            async def _sync_one(request):
                if request.awaiting_resources:
                    # Nothing to poll, but an expired deadline can still end it.
                    try:
                        self._status_service.sweep_expired_deadline(request)
                    except Exception as sweep_err:
                        self.logger.warning(
                            "Deadline sweep of request %s failed: %s",
                            request.request_id.value,
                            sweep_err,
                        )
                    return
                if is_recently_synced(request, _staleness_window):
                    return
                async with _sync_concurrency:

                    async def _do_sync():
                        nonlocal request
                        await self._machine_sync_service.populate_missing_machine_ids(request)
                        refreshed = await self._query_service.get_request(
                            str(request.request_id.value)
                        )
                        if refreshed is not None:
                            request = refreshed
                        db_machines = await self._query_service.get_machines_for_request(request)
                        (
                            provider_machines,
                            provider_metadata,
                        ) = await self._machine_sync_service.fetch_provider_machines(
                            request, db_machines
                        )
                        (
                            synced_machines,
                            _,
                        ) = await self._machine_sync_service.sync_machines_with_provider(
                            request, db_machines, provider_machines
                        )
                        new_status, status_message = (
                            self._status_service.determine_status_from_machines(
                                db_machines, synced_machines, request, provider_metadata
                            )
                        )
                        if new_status:
                            await self._status_service.update_request_status(
                                request,
                                new_status,
                                status_message or "",
                                provider_metadata,
                                provider_machines,
                            )

                    try:
                        await asyncio.wait_for(_do_sync(), timeout=self._sync_timeout)
                    except asyncio.TimeoutError:
                        self.logger.warning(
                            "Sync timed out for request %s (machine_ids=%s, timeout_seconds=%s),"
                            " returning last known stored state",
                            request.request_id.value,
                            request.machine_ids,
                            self._sync_timeout,
                        )
                    except Exception as sync_err:
                        self.logger.warning(
                            "Sync failed for request %s, returning stored state: %s",
                            request.request_id.value,
                            sync_err,
                        )

            # Use return_exceptions=True so that a BaseException raised inside a
            # coroutine (KeyboardInterrupt, SystemExit, etc.) is returned as a
            # value rather than propagated through gather, which would otherwise
            # cancel all sibling coroutines and surface an unhandled exception at
            # the caller.  CancelledError is re-raised so the event loop can still
            # clean up normally when the task itself is cancelled.
            _sync_results = await asyncio.gather(
                *(_sync_one(r) for r in requests), return_exceptions=True
            )
            for _sync_exc in _sync_results:
                if isinstance(_sync_exc, BaseException) and not isinstance(_sync_exc, Exception):
                    # Non-Exception BaseException (KeyboardInterrupt, SystemExit, …).
                    # Log at ERROR level with context, then re-raise so the runtime
                    # can shut down cleanly.
                    self.logger.error(
                        "ListActiveRequests fanout hit non-recoverable BaseException "
                        "(request_ids=%s): %r",
                        [str(r.request_id.value) for r in requests],
                        _sync_exc,
                    )
                    raise _sync_exc

            request_dtos = []
            owed_release_ids: list[str] = []
            for request in requests:
                request = await self._query_service.get_request(str(request.request_id.value))
                db_machines = await self._query_service.get_machines_for_request(request)

                request_dto = self._dto_factory.create_from_domain(request, db_machines)
                request_dtos.append(request_dto)
                if DeadlineReleaseService.is_owed(request):
                    owed_release_ids.append(str(request.request_id.value))
            # Only listings that read all requests (`all_resources`) include finished
            # ones. Without background reconciliation, plain list handlers do not
            # enqueue releases; those start from status polls, single reads, the
            # startup scan and the next command that polls the request.
            if self._deadline_release is not None and owed_release_ids:
                # A listing starts at most a few releases, never one per row.
                self._deadline_release.enqueue_many(owed_release_ids)

            if query.provider_name:
                request_dtos = [r for r in request_dtos if r.provider_name == query.provider_name]

            if query.provider_type:
                request_dtos = [r for r in request_dtos if r.provider_type == query.provider_type]

            if query.filter_expressions:
                request_dicts = [dto.model_dump() for dto in request_dtos]
                filtered_dicts = self._generic_filter_service.apply_filters(
                    request_dicts, query.filter_expressions
                )
                request_dtos = [RequestDTO.model_validate(d) for d in filtered_dicts]

            self.logger.info(
                "Found %s active requests (total: %s, limit: %s, offset: %s)",
                len(request_dtos),
                total_count,
                limit,
                offset,
            )
            return Paginated(items=request_dtos, total_count=total_count)

        except Exception as e:
            self.logger.error("Failed to list active requests: %s", e)
            raise


@query_handler(ListReclaimedMachinesQuery)
class SyncAndListReclaimedMachinesHandler(
    BaseQueryHandler[ListReclaimedMachinesQuery, list[MachineDTO]]
):
    """Handler for listing machines the provider has reclaimed.

    A machine counts as reclaimed when the provider reports it as shutting down
    or terminated and no return request of ours owns it, so returns that ORB
    started itself are excluded. The machines are refreshed from the provider
    first: a request that already completed is no longer synced by the status
    polls, so stored state alone would not show a later interruption. See
    ADR-0001.

    Known gaps: a spot instance that is stopped or hibernated on interruption
    reports ``stopped`` and is not listed (a stop is not a reclaim); the
    provider purges terminated instances after about an hour, after which they
    can no longer be read; detection starts when the provider reports the
    shutdown, with no advance warning.
    """

    def __init__(
        self,
        uow_factory: UnitOfWorkFactory,
        logger: LoggingPort,
        error_handler: ErrorHandlingPort,
        machine_sync_service: MachineSyncService,
    ) -> None:
        super().__init__(logger, error_handler)
        self.uow_factory = uow_factory
        self._machine_sync_service = machine_sync_service

    async def execute_query(self, query: ListReclaimedMachinesQuery) -> list[MachineDTO]:
        """Refresh the named machines from the provider and list the reclaimed ones."""
        from orb.application.services.machine_sync_service import FailedProviderFetch
        from orb.domain.machine.machine_status import MachineStatus
        from orb.domain.request.request_identifiers import RequestId

        by_request: dict[str, list[Any]] = {}
        for machine in self._find_machines(query.identifiers):
            if machine.request_id:
                by_request.setdefault(machine.request_id, []).append(machine)

        reclaimed: list[MachineDTO] = []
        for request_id, machines in by_request.items():
            with self.uow_factory.create_unit_of_work() as uow:
                request = uow.requests.get_by_id(RequestId(value=request_id))
            if request is None:
                continue
            provider_machines, _ = await self._machine_sync_service.refresh_instance_status(
                request, machines
            )
            if isinstance(provider_machines, FailedProviderFetch):
                self.logger.warning(
                    "Provider read failed for request %s; not reporting its machines this poll",
                    request_id,
                )
                continue
            synced, _ = await self._machine_sync_service.sync_machines_with_provider(
                request, machines, provider_machines
            )
            reclaimed.extend(
                MachineDTO.from_domain(m)
                for m in synced
                if m.status in (MachineStatus.SHUTTING_DOWN, MachineStatus.TERMINATED)
                and not m.return_request_id
            )
        return reclaimed

    def _find_machines(self, identifiers: list[str]) -> list[Any]:
        """Stored machines whose id or name is one of ``identifiers``."""
        wanted = [i for i in dict.fromkeys(identifiers) if i]
        if not wanted:
            return []
        with self.uow_factory.create_unit_of_work() as uow:
            found = {str(m.machine_id.value): m for m in uow.machines.find_by_ids(wanted)}
            matched = set(found) | {m.name for m in found.values() if m.name}
            if any(i not in matched for i in wanted):
                names = set(wanted)
                for machine in uow.machines.get_all():
                    if machine.name in names:
                        found.setdefault(str(machine.machine_id.value), machine)
        return list(found.values())
