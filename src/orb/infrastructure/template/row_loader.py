"""Read the rows of every templates file, with the provider type each file belongs to."""

from typing import Any, Optional


def load_rows(
    scheduler_strategy: Any, template_paths: list[str], provider_override: Optional[str]
) -> tuple[list[dict[str, Any]], dict[str, str]]:
    """Rows of ``template_paths`` as read, and a map of template id to file provider type.

    The map keys on template id and holds only ids whose file belongs to one
    provider type.  Rows are later de-duplicated by id keeping the first, so a
    duplicate id belongs to the first file that has it, typed or not.  The rows
    themselves are not changed.
    """
    rows: list[dict[str, Any]] = []
    file_types: dict[str, str] = {}
    seen: set[str] = set()
    type_of_file = getattr(scheduler_strategy, "template_file_type", None)
    for template_path in template_paths:
        template_dicts = scheduler_strategy.load_templates_from_path(
            template_path, provider_override
        )
        rows.extend(template_dicts)
        file_type = type_of_file(template_path) if callable(type_of_file) else None
        for row in template_dicts:
            template_id = row.get("template_id") or row.get("templateId")
            if template_id and str(template_id) not in seen:
                seen.add(str(template_id))
                if isinstance(file_type, str):
                    file_types[str(template_id)] = file_type
    return rows, file_types
