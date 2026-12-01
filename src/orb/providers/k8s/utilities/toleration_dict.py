"""A toleration given as a dict, checked against the toleration model."""

from typing import Annotated, Any

from pydantic import AfterValidator

from orb.providers.k8s.domain.template.k8s_template_aggregate import K8sToleration


def _check_toleration_dict(entry: dict[str, Any]) -> dict[str, Any]:
    """Reject a toleration the pod template would reject; the dict is kept as written."""
    K8sToleration.model_validate(entry)
    return entry


#: A toleration passed to the Kubernetes client as written (e.g. a configured default).
TolerationDict = Annotated[dict[str, Any], AfterValidator(_check_toleration_dict)]
