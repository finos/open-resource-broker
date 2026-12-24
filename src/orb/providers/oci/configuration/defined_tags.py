"""Case-preserving OCI defined tag namespaces, keys and JSON values."""

from typing import Annotated, Union

from pydantic import BeforeValidator, ConfigDict, TypeAdapter
from typing_extensions import TypeAliasType

_TagValue = TypeAliasType(
    "_TagValue",
    Union[None, bool, int, float, str, list["_TagValue"], dict[str, "_TagValue"]],
)
_TagMap = dict[str, dict[str, _TagValue]]
_tag_map = TypeAdapter(_TagMap, config=ConfigDict(strict=True, allow_inf_nan=False))


def validate_defined_tags(value: object) -> _TagMap:
    """Validate tag namespaces and values before encoding the OCI request."""
    return _tag_map.validate_python(value)


DefinedTags = Annotated[_TagMap, BeforeValidator(validate_defined_tags)]
