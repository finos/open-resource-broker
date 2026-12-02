"""Single repository implementations using storage strategy composition."""

from .machine_repository import (
    StorageMachineRepository as MachineRepository,
    MachineSerializer,
)
from .request_repository import (
    StorageRequestRepository as RequestRepository,
    RequestSerializer,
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
