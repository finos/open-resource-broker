"""KubeSwift ``SwiftSandbox`` handler: API group, kinds and the provider API name."""

GROUP = "sandbox.kubeswift.io"
VERSION = "v1alpha1"
SANDBOX_KIND = "SwiftSandbox"
SANDBOX_PLURAL = "swiftsandboxes"
POOL_PLURAL = "swiftsandboxpools"

#: The provider API of a KubeSwift template.
PROVIDER_API = "KubeSwiftSandbox"

__all__ = ["GROUP", "POOL_PLURAL", "PROVIDER_API", "SANDBOX_KIND", "SANDBOX_PLURAL", "VERSION"]
