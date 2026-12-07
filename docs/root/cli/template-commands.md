# Template Management Commands

The template management commands provide CRUD (Create, Read, Update, Delete) operations for compute templates in the Open Resource Broker. These commands use the TemplateConfigurationManager as the single source of truth.

> **Note:** For complete CLI reference including all flags and argument patterns, see [CLI Reference](cli-reference.md).

## Available Commands

### List Templates

List all available templates:

```bash
orb templates list
```

List with detailed configuration fields:

```bash
orb templates list --long
```

Filter by provider API:

```bash
orb templates list --provider-api aws
```

Output formats:

```bash
orb templates list --format table
orb templates list --format yaml
orb templates list --format json
orb templates list --format list
```

### Show Template Details

Show detailed information about a specific template:

```bash
orb templates show TEMPLATE_ID
```

Show with different output formats:

```bash
orb templates show my-template --format yaml
orb templates show my-template --format table
```

### Create Template

Create a new template from a configuration file:

```bash
orb templates create --file template.json
```

Create with validation only (don't save):

```bash
orb templates create --file template.json --validate-only
```

#### Template Configuration File Format

Templates can be defined in JSON or YAML format:

**JSON Format:**
```json
{
  "template_id": "my-aws-template",
  "name": "My AWS Template",
  "provider_api": "aws",
  "image_id": "ami-12345678",
  "machine_type": "t3.medium",
  "key_name": "my-keypair",
  "security_group_ids": ["sg-12345678"],
  "subnet_ids": ["subnet-12345678"],
  "user_data": "#!/bin/bash\necho 'Hello World'",
  "tags": {
    "Environment": "development",
    "Project": "hostfactory"
  },
  "version": "1.0"
}
```

**YAML Format:**
```yaml
template_id: my-aws-template
name: My AWS Template
provider_api: aws
image_id: ami-12345678
machine_type: t3.medium
key_name: my-keypair
security_group_ids:
  - sg-12345678
subnet_ids:
  - subnet-12345678
user_data: |
  #!/bin/bash
  echo 'Hello World'
tags:
  Environment: development
  Project: hostfactory
version: "1.0"
```

### Update Template

Update an existing template:

```bash
orb templates update TEMPLATE_ID --file updated-template.json
```

### Delete Template

Delete a template:

```bash
orb templates delete TEMPLATE_ID
```

Force deletion without confirmation:

```bash
orb templates delete TEMPLATE_ID --force
```

### Validate Template

Validate a template configuration file:

```bash
orb templates validate --file template.json
```

### Refresh Templates

Refresh the template cache and reload from files:

```bash
orb templates refresh
```

Force complete refresh:

```bash
orb templates refresh --force
```

## Template File Hierarchy

The system supports provider-specific template files with hierarchical loading:

1. **Instance Files**: `{provider}inst_templates.json` (Priority 1)
2. **Type Files**: `{provider}type_templates.json` (Priority 2)
3. **Main Files**: `{provider}prov_templates.json` (Priority 3)
4. **Legacy Files**: `templates.json` (Priority 4)

Templates are merged with higher priority files overriding lower priority ones.

## Examples

### Basic Usage

```bash
# List all templates
$ orb templates list
{
  "success": true,
  "templates": [
    {
      "template_id": "aws-basic",
      "name": "Basic AWS Template",
      "provider_api": "aws",
      "image_id": "ami-12345678",
      "machine_type": "t3.medium"
    }
  ],
  "total_count": 1,
  "message": "Retrieved 1 templates successfully"
}

# Show specific template
$ orb templates show aws-basic
{
  "success": true,
  "template": {
    "template_id": "aws-basic",
    "name": "Basic AWS Template",
    "provider_api": "aws",
    "image_id": "ami-12345678",
    "machine_type": "t3.medium",
    "key_name": "my-keypair",
    "security_group_ids": ["sg-12345678"],
    "subnet_ids": ["subnet-12345678"],
    "tags": {
      "Environment": "production"
    }
  },
  "message": "Retrieved template aws-basic successfully"
}
```

### Template Creation

```bash
# Create template from file
$ orb templates create --file new-template.json
{
  "success": true,
  "message": "Template created successfully",
  "template_id": "new-aws-template"
}

# Validate template without creating
$ orb templates create --file new-template.json --validate-only
{
  "success": true,
  "message": "Template validation successful",
  "template_id": "new-aws-template"
}
```

### Template Validation

```bash
# Validate template file
$ orb templates validate --file template.json
{
  "success": true,
  "valid": true,
  "validation_errors": [],
  "validation_warnings": [],
  "template_id": "my-template",
  "message": "Validation completed"
}

# Validation with errors
$ orb templates validate --file invalid-template.json
{
  "success": false,
  "valid": false,
  "validation_errors": [
    "Missing required field: template_id",
    "Invalid machine_type: must be a valid instance type"
  ],
  "validation_warnings": [
    "No tags specified: recommended for resource management"
  ],
  "message": "Validation failed"
}
```

### Template Management

```bash
# Update template
$ orb templates update aws-basic --file updated-template.json
{
  "success": true,
  "message": "Template updated successfully",
  "template_id": "aws-basic"
}

# Delete template
$ orb templates delete old-template
{
  "success": true,
  "message": "Template deleted successfully",
  "template_id": "old-template"
}

# Refresh template cache
$ orb templates refresh
{
  "success": true,
  "message": "Templates refreshed successfully",
  "template_count": 5,
  "cache_stats": {
    "cache_hits": 0,
    "cache_misses": 5,
    "files_loaded": 3
  }
}
```

### Table Format Output

```bash
$ orb templates list --format table
+---------------+--------------------+------------+---------------+-------------+
│ Template ID     │ Name                 │ Provider API │ Image ID        │ Machine Type  │
+---------------+--------------------+------------+---------------+-------------+
│ aws-basic       │ Basic AWS Template   │ aws          │ ami-12345678    │ t3.medium     │
│ aws-spot        │ Spot Instance Temp   │ aws          │ ami-87654321    │ t3.large      │
│ aws-gpu         │ GPU Instance Temp    │ aws          │ ami-11111111    │ p3.2xlarge    │
+---------------+--------------------+------------+---------------+-------------+
```

## Error Handling

The template commands provide detailed error messages for common issues:

### Template Not Found

```bash
$ orb templates show nonexistent-template
{
  "success": false,
  "error": "Template not found: nonexistent-template",
  "template": null
}
```

### Invalid Template Configuration

```bash
$ orb templates create --file invalid.json
{
  "success": false,
  "error": "Invalid template configuration: Missing required field 'template_id'"
}
```

### Templates Skipped at Load

AWS, Azure, GCP, Kubernetes and OCI templates are checked against their
provider's rules when templates are loaded. A template that breaks a rule, such
as a malformed subnet ID, a Kubernetes namespace that is not a valid DNS label
or a Kubernetes resource quantity that cannot be parsed, is left out of
`orb templates list`, and `orb templates show` states the rule it broke:

```bash
$ orb templates show my-template
{
  "error": true,
  "message": "template my-template is invalid: Invalid AWS subnet ID format: bad",
  "type": "TemplateValidationError"
}
```

A template belongs to a provider by its `provider_type`, its `provider_api` or
a `provider_name` that matches a provider instance. A template that states none
of these belongs to the provider whose file it is in, such as
`k8s_templates.json`. A template in the shared `templates.json` that states none
of these, or an AWS template that names no provider, is not checked at load.

Correct the template and run `orb templates validate` to confirm it.

Before upgrading, run `orb templates validate` on each templates file. A
template that breaks one of these rules is left out of `orb templates list`:

- AWS: an image that does not start with `ami-`, `/`, `ssm:` or `resolve:ssm:`
  (MicroVM also accepts `arn:aws:`); a subnet ID that does not start with
  `subnet-`; a security group ID that does not start with `sg-`; a `fleet_type`
  that EC2Fleet or SpotFleet does not support; `percent_on_demand` outside 0 to
  100.
- Azure: `location` and `region` set to different values; `provider_data` or
  `allocation_strategy` set; `VMSSUniform` without Uniform orchestration;
  `spot_percentage` on a template that is not VMSS-based, without Flexible
  orchestration, or with Low priority; `eviction_policy` or
  `billing_profile_max_price` on a template that is not Spot;
  `zone_balance` without `zones`; `overprovision` without Uniform orchestration;
  a capacity reservation group on a Spot template; no image source; no SSH key
  on a template that is not CycleCloud; no `cluster_name` on a CycleCloud
  template; `custom_data` that is not valid base64; repeated entries in
  `vm_sizes` or `vm_size_preferences`, or a `vm_sizes` entry that repeats
  `vm_size`; `vm_size_preferences` without the Prioritized allocation strategy.
- GCP: a `template_id` that is not an RFC 1035 label; `key_name` set; a zonal
  MIG without exactly one zone; a regional MIG with only one zone; a SingleVM
  template without `max_machines` of 1 and exactly one zone; no `source_image`
  and no `source_image_family` with `source_image_project`; more than one
  machine type, a machine type weight other than 1, or separate on-demand and
  priority machine type pools.
- Kubernetes: `max_machines` below 1; a `provider_api` other than Pod,
  Deployment, StatefulSet or Job; an empty `machine_image`; a `namespace` that
  is not a DNS-1123 label; a `service_account` that is not a DNS-1123
  subdomain; a CPU or memory quantity that cannot be parsed; a toleration that
  is not valid; a `restart_policy` of `Always` on a Job, or `Never` or
  `OnFailure` on a Deployment or StatefulSet.
- OCI: a `capacity_type` other than `ondemand` or `preemptible`; `ocpus`,
  `memory_gbs` or `boot_volume_gbs` of 0 or less.
- Any template whose `provider_api` is VMSS, VMSSUniform, CycleCloud or MIG
  while no provider of that type is enabled.

A missing AWS image does not skip the template at load.

A `fleet_type` on an AWS template that uses ASG, RunInstances or MicroVM does not
skip the template. Those APIs do not read the field, so `orb templates validate`
reports a warning and the template stays valid. EC2Fleet and SpotFleet templates
with a `fleet_type` those APIs do not support are skipped.

### File Access Issues

```bash
$ orb templates create --file missing-file.json
{
  "success": false,
  "error": "Template file not found: missing-file.json"
}
```

## Integration with Other Commands

Template commands integrate seamlessly with other CLI operations:

- **Machine Requests**: Use template IDs from `templates list` in `machines request`
- **Provider Operations**: Templates are provider-specific and work with provider commands
- **Scheduler Integration**: Templates work with all scheduler strategies via global `--scheduler` flag

### Global Scheduler Override

```bash
# Use different scheduler for template operations
orb --scheduler default templates list
orb --scheduler hostfactory templates show aws-basic
```

## Additional Features

### Caching

The template system includes effective caching:

- **File Modification Tracking**: Automatically detects file changes
- **TTL-based Expiration**: Configurable cache timeout
- **Manual Refresh**: Force cache refresh with `templates refresh`

### Provider-Specific Files

Templates are organized by provider with hierarchical loading:

```
config/
├── awsinst_templates.json    # AWS instance-specific (highest priority)
├── awstype_templates.json    # AWS type-specific
├── awsprov_templates.json    # AWS provider templates
└── templates.json            # Legacy templates (lowest priority)
```

### Template Merging

Templates from multiple files are merged with priority:
1. Higher priority files override lower priority
2. Individual fields are merged (not whole templates)
3. Arrays and objects are merged intelligently

This allows for flexible template organization and inheritance patterns.