"""CLI arguments for ``orb providers add`` / ``update`` with ``--provider-type kubeswift``.

Every provider's CLI spec adds its flags to the same argparse parser, so these
use a ``--kubeswift-`` prefix instead of the Kubernetes provider's
``--namespace`` / ``--kubeconfig`` / ``--kube-context``.
"""

from __future__ import annotations

import argparse
import re
from typing import Any


class KubeSwiftCLISpec:
    """CLI spec for the KubeSwift provider."""

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        """Add the KubeSwift provider's arguments to *parser*."""
        parser.add_argument(
            "--kubeswift-namespace",
            dest="kubeswift_namespace",
            help="Namespace for this KubeSwift provider's sandboxes (default: 'default').",
        )
        parser.add_argument(
            "--kubeswift-kubeconfig",
            dest="kubeswift_kubeconfig",
            help="Path to a kubeconfig file. Defaults to the KUBECONFIG env var or in-cluster auth.",
        )
        parser.add_argument(
            "--kubeswift-context",
            dest="kubeswift_context",
            help="kubeconfig context name to select when loading.",
        )

    def extract_config(self, args: argparse.Namespace) -> dict[str, Any]:
        """Return a full provider config dict from parsed args (add path)."""
        # getattr throughout this method: the parser may not have this provider's flags.
        return {
            "namespace": getattr(args, "kubeswift_namespace", None) or "default",
            "kubeconfig_path": getattr(args, "kubeswift_kubeconfig", None),
            "context": getattr(args, "kubeswift_context", None),
        }

    def extract_partial_config(self, args: argparse.Namespace) -> dict[str, Any]:
        """Return only the fields the operator supplied (update path)."""
        # getattr throughout this method: the parser may not have this provider's flags.
        result: dict[str, Any] = {}
        if getattr(args, "kubeswift_namespace", None) is not None:
            result["namespace"] = args.kubeswift_namespace
        if getattr(args, "kubeswift_kubeconfig", None) is not None:
            result["kubeconfig_path"] = args.kubeswift_kubeconfig
        if getattr(args, "kubeswift_context", None) is not None:
            result["context"] = args.kubeswift_context
        return result

    def validate_add(self, args: argparse.Namespace) -> list[str]:
        """No required flags: auth and namespace have auto-detected defaults."""
        return []

    def generate_name(self, args: argparse.Namespace) -> str:
        """Generate an instance name from the kubeconfig context and namespace."""
        # getattr throughout this method: the parser may not have this provider's flags.
        context = getattr(args, "kubeswift_context", None) or ""
        namespace = getattr(args, "kubeswift_namespace", None) or "default"
        sanitized_context = re.sub(r"[^a-zA-Z0-9\-_]", "-", context)
        sanitized_namespace = re.sub(r"[^a-zA-Z0-9\-_]", "-", namespace)
        return f"kubeswift_{sanitized_context}_{sanitized_namespace}"

    def format_display(self, config: dict[str, Any]) -> list[tuple[str, str]]:
        """Return (label, value) pairs for display."""
        placeholder = "—"
        return [
            ("Namespace", config.get("namespace") or placeholder),
            ("Kubeconfig", config.get("kubeconfig_path") or placeholder),
            ("Context", config.get("context") or placeholder),
        ]


__all__ = ["KubeSwiftCLISpec"]
