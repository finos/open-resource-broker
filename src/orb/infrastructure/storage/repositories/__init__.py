"""Single repository implementations using storage strategy composition."""

from .machine_repository import (
    MachineSerializer,
    StorageMachineRepository as MachineRepository,
)
from .request_repository import (
    RequestSerializer,
    StorageRequestRepository as RequestRepository,
)
from .template_repository import (
    StorageTemplateRepository as TemplateRepository,
    TemplateSerializer,
)

__all__: list[str] = [
    "MachineRepository",
    "MachineSerializer",
    "RequestRepository",
    "RequestSerializer",
    "TemplateRepository",
    "TemplateSerializer",
]
