"""Image resolution domain exception."""

from orb.domain.base.exceptions import DomainException


class ImageResolutionError(DomainException):
    """Raised when image specification cannot be resolved to actual image ID."""

    def __init__(self, message: str, image_specification: str = None):  # type: ignore[assignment]  # default None does not match the annotation str
        super().__init__(message)
        self.image_specification = image_specification
