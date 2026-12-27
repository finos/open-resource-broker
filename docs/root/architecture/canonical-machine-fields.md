# Canonical Machine Field Specification

**Status: specification, not implemented.** This page records how machine and
template field names differ today across schedulers and providers, and
proposes one neutral vocabulary. Nothing described under "Proposed" exists in
the code. Names found in code are cited by file; every other name is marked
"proposed".

## Why

A machine or template field is spelled differently depending on the scheduler
that presents it and the provider that backs it. The same concept (the
machine type, the image, the SSH key, the subnets) appears under several
internal names. Scheduler code and provider code each carry their own
knowledge of these differences, so adding a provider or scheduler means
touching both sides.

## Today

### Scheduler side

Each scheduler has a field mapper that translates between the scheduler's
external vocabulary and ORB's internal names.

| Scheduler | Mapper | Behaviour today |
|-----------|--------|-----------------|
| default | `src/orb/infrastructure/scheduler/default/field_mapper.py` | Identity mapping; no translation. |
| HostFactory | `src/orb/infrastructure/scheduler/hostfactory/field_mapper.py` | camelCase external names to snake_case internal names, using the generic table in `src/orb/infrastructure/scheduler/hostfactory/field_mappings.py` plus the provider table registered for the active provider. |
| SLURM | `src/orb/infrastructure/scheduler/slurm/field_mapper.py` | Maps partition and node vocabulary using the tables in `src/orb/infrastructure/scheduler/slurm/field_mappings.py`. |

The shared base is `src/orb/infrastructure/scheduler/base/field_mapper.py`.
Providers contribute HostFactory entries through the `FieldMappingPort`
protocol in `src/orb/infrastructure/scheduler/hostfactory/field_mapping_port.py`,
registered in `src/orb/infrastructure/scheduler/hostfactory/field_mapping_registry.py`.

### Provider side

Each provider registers its own HostFactory table in
`src/orb/providers/<provider>/scheduler/hostfactory_field_mapping.py`
(`aws`, `azure`, `gcp`, `k8s`, `kubeswift`, `oci`). The same concept maps to
different internal names (`kubeswift` extends the `k8s` table and matches its
column):

| Concept | Generic (HostFactory) | AWS | Azure | GCP | OCI | Kubernetes |
|---------|-----------------------|-----|-------|-----|-----|------------|
| Machine type | `vmType`, `vmTypes` to `machine_types` | generic | `vmType` to `vm_size`, `vmTypes` to `vm_sizes` | `vmType` to `machine_type` | `shape` to `provider_config.shape` | none; resources set through `resourceRequests` and `resourceLimits` |
| Subnets | none | `subnetId`, `subnetIds` to `subnet_ids` | `subnetId` to `network_config.subnet_id` | `subnetwork` to `subnetwork` | `subnetId`, `subnetIds` to `subnet_ids` | none |
| Security groups | none | `securityGroupIds` to `security_group_ids` | `securityGroupIds` to `network_config.network_security_group_id` | none | `securityGroupIds` to `security_group_ids` | none |
| SSH key | `keyName` to `machine_ssh_key` | generic | `keyName` and `sshKeyName` to `ssh_key_name` | none | `sshAuthorizedKeys` to `provider_config.ssh_authorized_keys` | none |
| Boot script | none | `userDataScript` to `machine_bootstrap` | `customData` to `custom_data` | none | `userDataScript` to `machine_bootstrap` | `command`, `args` |
| Image | `imageId` to `machine_image` | generic | generic | `sourceImage`, `sourceImageFamily`, `sourceImageProject` | generic | generic |
| Disk size | `rootDeviceVolumeSize` to `machine_disk_size_gb` | generic | `osDisk` to `os_disk` | `bootDiskSizeGb` to `boot_disk_size_gb` | `bootVolumeSizeInGBs` to `provider_config.boot_volume_gbs` | none |

Observations from the code:

- The generic table already uses neutral names for several concepts
  (`machine_types`, `machine_image`, `machine_ssh_key`, `machine_disk_size_gb`).
- Azure, GCP and OCI override or bypass those neutral names with
  provider-shaped ones (`vm_size`, `machine_type`, `provider_config.shape`).
- `HostFactoryFieldMappings.MAPPINGS` in
  `src/orb/infrastructure/scheduler/hostfactory/field_mappings.py` still
  carries a fallback copy of the AWS and Kubernetes tables for callers that do
  not bootstrap a provider.
- Each provider's `derive_attributes` decides whether the HostFactory
  `attributes` object (CPU and memory) can be derived. Only the AWS adapter
  derives it today.

## Proposed

Everything in this section is a proposal.

### Canonical names

One neutral internal name per concept, taken from the generic table where one
exists:

| Concept | Proposed canonical name |
|---------|-------------------------|
| Machine type | `machine_types` (existing generic name) |
| Image | `machine_image` (existing generic name) |
| SSH key | `machine_ssh_key` (existing generic name) |
| Boot script | `machine_bootstrap` (existing name used by AWS and OCI) |
| Disk size | `machine_disk_size_gb` (existing generic name) |
| Subnets | `subnet_ids` (existing name used by AWS and OCI) |
| Security groups | `security_group_ids` (existing name used by AWS and OCI) |

Provider-specific settings that have no neutral meaning stay under the
provider's own namespace (for example `provider_config.*`), not in the
canonical set.

### Machine-record vocabulary

The machine record (`src/orb/domain/machine/aggregate.py`) already uses one
set of names for every provider, and the HostFactory strategy
(`src/orb/infrastructure/scheduler/hostfactory/hostfactory_strategy.py`)
renames them for output. These names are the proposed machine-record
vocabulary; the table lists today's record name against the HostFactory
output name.

| Concept | Record field | HostFactory output |
|---------|--------------|--------------------|
| Identity | `machine_id` | `machineId` |
| Display name | `name` | `name` |
| Lifecycle status | `status` | `status` and `result` |
| Status detail | `status_reason` | `message` |
| Private address | `private_ip` | `privateIpAddress` |
| Public address | `public_ip` | `publicIpAddress` |
| Start time | `launch_time` | `launchtime` (epoch seconds) |
| Owning request | `request_id` | `requestId` |
| Return request | `return_request_id` | `returnRequestId` |
| Template | `template_id` | `templateId` |
| Image | `image_id` | `imageId` |
| Provider | `provider_name` | `providerName` |
| Provider handle | `resource_id` | none |

Provider-native values that have no row above go in `provider_data`, not in a
new top-level record field.

### Extension channel

A provider adds scheduler vocabulary only through `FieldMappingPort`
(`get_mappings`, `apply_defaults`, `derive_attributes`,
`get_output_mappings`, `derive_native_names`), registered in
`FieldMappingRegistry`. The rules:

- A provider entry may add a name the generic table does not have, or map a
  generic external name to a provider-specific internal name. It does not
  rewrite the meaning of a canonical name.
- A concept in the canonical table is mapped to its canonical name unless the
  provider has no such concept, in which case it has no entry.
- `derive_attributes` returns `None` when the provider cannot derive CPU and
  memory; callers must not guess.
- Scheduler code never imports a provider package to read these tables; it
  reads the registry.

### Provider emission rule

A provider maps its own native names to the canonical names when it produces a
template or machine record. After that step, nothing outside the provider
package needs the native name for the concepts in the table above.

### Scheduler consumption rule

A scheduler mapper reads only canonical names (plus its own external names)
and never branches on the provider type. Presenting a field in a scheduler's
vocabulary becomes a lookup from canonical name to external name.

### Lookup

The mapping is looked up by the pair (scheduler, provider), with the generic
entry for the scheduler as the fallback when the provider has no entry. This
generalises the existing `FieldMappingRegistry`, which is keyed by provider
only.

### Migration order

1. Add the canonical-name table as data, with a test that every provider table
   resolves each canonical concept it supports.
2. Make providers emit canonical names alongside the native ones.
3. Move scheduler mappers to read canonical names.
4. Remove the native-name branches and the fallback copies in
   `src/orb/infrastructure/scheduler/hostfactory/field_mappings.py`.

Compatibility for stored templates that use native names is part of step 2 and
needs its own design before work starts.
