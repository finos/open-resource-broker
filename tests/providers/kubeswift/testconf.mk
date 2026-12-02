# KubeSwift provider test configuration fragment.
# Included by makefiles/providers.mk via -include $(wildcard tests/providers/*/testconf.mk)
#
# The unit tests mock the Kubernetes API (a fake SwiftSandbox API), so they
# need no cluster and parallelise freely.
WORKERS_kubeswift := -n 2
