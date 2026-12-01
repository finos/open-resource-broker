"""Tag resources with ``orb:resource-id`` after the call that created them.

EC2 Fleet, Spot Fleet and RunInstances return their resource ids only in the
create response, so the tag cannot be part of the create call. The tagging call
that follows must never undo a launch whose resources already exist: it is
warn-only in every ``on_tag_failure`` mode, and its outcome is returned so the
caller can record it in the request result.
"""

from __future__ import annotations

from typing import Any, Optional

from orb.providers.aws.resilience.call_executor import EVENTUAL_CONSISTENCY_ERRORS
from orb.providers.aws.resilience.retry_classifier import error_code

RESOURCE_ID_TAG_KEY = "orb:resource-id"

# CreateTags accepts a limited number of resources per call.
CREATE_TAGS_BATCH_SIZE = 500

# Ids just returned by a create call can be briefly unknown to CreateTags.
TAG_PROPAGATION_ERRORS = EVENTUAL_CONSISTENCY_ERRORS | {"InvalidSpotInstanceRequestID.NotFound"}

# A missing permission fails on the first attempt instead of using up the retries.
_PERMISSION_ERRORS = ["AccessDenied", "UnauthorizedOperation"]


def tag_after_launch(
    handler: Any, resource_ids: list[Optional[str]], resource_id: str
) -> Optional[dict[str, Any]]:
    """Tag ``resource_ids`` with ``orb:resource-id=<resource_id>``; never raise.

    ``handler`` is an AWS handler (it supplies the EC2 client, the retry helper,
    the logger and the ``on_tag_failure`` mode). Ids are de-duplicated, missing
    values are skipped, and the call is chunked. Each chunk is tried through the
    ``read_only`` retry policy, so a persistently unknown id costs one backoff
    sleep per chunk (0.5 s with the default two attempts); chunks after a failed
    one are still tried.

    Returns:
        None when everything was tagged, else ``{"resource_ids": [...untagged],
        "error": <first error code or type>}``.
    """
    ids = list(dict.fromkeys(i for i in resource_ids if i))
    if not ids:
        return None

    tags = [{"Key": RESOURCE_ID_TAG_KEY, "Value": str(resource_id)}]
    untagged: list[str] = []
    first_error = ""
    for start in range(0, len(ids), CREATE_TAGS_BATCH_SIZE):
        chunk = ids[start : start + CREATE_TAGS_BATCH_SIZE]
        try:
            handler._retry_with_backoff(
                lambda chunk=chunk: handler.aws_client.ec2_client.create_tags(
                    Resources=chunk, Tags=tags
                ),
                operation_type="read_only",
                operation_name="create_tags",
                retryable_errors=TAG_PROPAGATION_ERRORS,
                non_retryable_errors=_PERMISSION_ERRORS,
                preserve_client_error=True,
            )
        except Exception as e:
            untagged.extend(chunk)
            code = error_code(e) or type(e).__name__
            first_error = first_error or code
            log = (
                handler._logger.error
                if handler._get_tag_failure_mode() == "fail"
                else handler._logger.warning
            )
            log(
                "Failed to tag %d resource(s) with %s (%s); the launch is kept: %s",
                len(chunk),
                RESOURCE_ID_TAG_KEY,
                code,
                chunk,
            )
    return {"resource_ids": untagged, "error": first_error} if untagged else None
