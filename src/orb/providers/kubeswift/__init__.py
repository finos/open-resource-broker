"""KubeSwift provider: KubeSwift ``SwiftSandbox`` microVMs as ORB machines (experimental).

Built on the Kubernetes provider (``orb.providers.k8s``): it reuses its client,
handler base, strategy dispatch and registration helpers through the hooks for
Kubernetes-based provider types, and adds its own config, template model,
validator and handler.
"""
