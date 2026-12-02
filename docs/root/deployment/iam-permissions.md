# IAM Permissions Guide

This guide covers the AWS IAM permissions required to run Open Resource Broker (ORB). Permissions are grouped by handler type and feature area so you can build a least-privilege policy for your deployment.

For OCI, see [broker instance-principal permissions](oci-integration.md#broker-instance-principal-setup).

## Required permissions by handler

### EC2Fleet

Used when `provider_api` is `EC2Fleet`.

```
ec2:CreateFleet
ec2:DeleteFleets
ec2:ModifyFleet
ec2:DescribeFleets
ec2:DescribeFleetInstances
ec2:DescribeInstances
ec2:TerminateInstances
```

### SpotFleet

Used when `provider_api` is `SpotFleet`.

```
ec2:RequestSpotFleet
ec2:CancelSpotFleetRequests
ec2:ModifySpotFleetRequest
ec2:DescribeSpotFleetRequests
ec2:DescribeSpotFleetInstances
ec2:DescribeInstances
ec2:TerminateInstances
sts:GetCallerIdentity
```

`sts:GetCallerIdentity` is needed to resolve the `AWSServiceRoleForEC2SpotFleet` ARN when a short role name or cross-service role alias is configured.

### ASG (Auto Scaling Group)

Used when `provider_api` is `ASG`.

```
autoscaling:CreateAutoScalingGroup
autoscaling:UpdateAutoScalingGroup
autoscaling:DeleteAutoScalingGroup
autoscaling:TerminateInstanceInAutoScalingGroup
autoscaling:DescribeAutoScalingGroups
autoscaling:DescribeAutoScalingInstances
autoscaling:CreateOrUpdateTags
autoscaling:SetDesiredCapacity
ec2:DescribeInstances
ec2:TerminateInstances
```

### RunInstances

Used when `provider_api` is `RunInstances`.

```
ec2:RunInstances
ec2:DescribeInstances
ec2:TerminateInstances
```

## Launch template management

All handler types create and manage EC2 launch templates. These permissions are always required.

```
ec2:CreateLaunchTemplate
ec2:CreateLaunchTemplateVersion
ec2:DescribeLaunchTemplates
ec2:DescribeLaunchTemplateVersions
ec2:DeleteLaunchTemplate
ec2:DeleteLaunchTemplateVersions
```

`ec2:DeleteLaunchTemplate` and `ec2:DeleteLaunchTemplateVersions` are only exercised when cleanup is enabled (`cleanup.enabled: true` and `cleanup.delete_launch_template: true` in provider config). They can be omitted if you disable launch template cleanup. Before deleting a template, cleanup also calls `ec2:DescribeInstances` to confirm no live instance still uses it; if that call fails the template is kept.

`ec2:DeleteLaunchTemplateVersions` removes the versions ORB adds to a launch template you provide when a template sets overrides. Once the last instance of the request is returned, ORB deletes only the version it created for that request: it must carry the description ORB wrote for the request and must not be the default version. The same version is deleted right away when AWS rejects the launch outright, since nothing can be using it; after a timeout or a transient error the launch may have succeeded, so the version is kept until the request is returned. Versions you created, and the template itself, are never touched. Without the permission the versions stay in place and a warning is logged.

### Cleaning up unused ORB launch templates

Whole-resource cancels that cannot read the resource's instances keep the ORB-created launch template so a template that is still in use is never deleted. `orb providers exec cleanup-orphaned-resources --provider-name <aws-instance>` is an explicit maintenance command that removes such leftovers. It deletes a template only when it carries the `orb:managed-by` tag, has the exact name ORB generates for it, is older than `min_age_hours` (default 24, minimum 1 unless `force` is set; pass them as `--param min_age_hours=N`), has no pending, running, stopping or stopped instance, and is not referenced by an Auto Scaling group, EC2 Fleet or Spot Fleet request that is still active. It is also gated by `cleanup.enabled` and `cleanup.delete_launch_template`. Use `--dry-run` to list what would be deleted.

Every template is judged before any is deleted, so a failed lookup ends the command with nothing deleted. A delete that fails part-way is reported with the templates deleted and failed. The sweep covers the account and region of the selected provider instance, one region per provider instance; because `orb:managed-by` is the same for every ORB installation, it also covers unused templates of other installations in that account and region. It needs these read permissions in addition to the ones above:

```
autoscaling:DescribeAutoScalingGroups
ec2:DescribeFleets
ec2:DescribeSpotFleetRequests
```

To limit the delete permissions to what ORB creates, `ec2:DeleteLaunchTemplate` can carry a tag condition, which also bounds the sweep:

```json
{
  "Effect": "Allow",
  "Action": "ec2:DeleteLaunchTemplate",
  "Resource": "*",
  "Condition": {"StringEquals": {"aws:ResourceTag/orb:managed-by": "open-resource-broker"}}
}
```

`ec2:DeleteLaunchTemplateVersions` cannot be limited this way for the versions ORB adds to a template you provide: that template is yours and is not tagged by ORB, so grant it on the templates you use with overrides, or accept the warning logged when it is denied.

## Tagging (optional)

ORB tags all resources it creates with `orb:` prefixed keys (`orb:managed-by`, `orb:request-id`, `orb:template-id`, `orb:provider-api`, `orb:created-at`).

EC2 Fleets, Auto Scaling groups, Spot Fleet requests, the instances and spot instance requests ORB launches directly, and the launch templates ORB creates also carry `orb:resource-id`, the identifier of the ORB-created resource that owns the tag:

| Resource | `orb:resource-id` value |
|----------|-------------------------|
| Auto Scaling group | the group name |
| Instances launched by the group | the group name (propagated at launch) |
| Launch template created by ORB | the template ID; the template name if the follow-up tagging call fails and `on_tag_failure` is `warn` |
| EC2 Fleet | the fleet ID |
| Instances of an `instant` EC2 Fleet | the fleet ID |
| Instances of a `maintain` or `request` EC2 Fleet | the fleet ID, written by the request sync once the instances exist |
| Spot Fleet request | the Spot Fleet request ID |
| Instances of a Spot Fleet | the Spot Fleet request ID, written by the request sync once the instances exist |
| EBS volumes attached at launch to any of the instances above | the same ID as the instance, written by the request sync |
| Instances launched with RunInstances | the reservation ID |
| Spot instance requests created by RunInstances | the reservation ID |

Instances of `maintain` and `request` EC2 Fleets and of Spot Fleets launch after the create call returns, so ORB tags them (volumes first, then the instance) from the request sync that already updates request and machine state. The same sync tags the volumes of Auto Scaling group and RunInstances instances that are still untagged. For those instances, finding the volumes that still need the tag uses `ec2:DescribeVolumes`; without it the step logs one warning per resource, leaves their volumes untagged and does not look them up again until the server restarts. Reading a request's status never writes tags. A volume or instance whose tagging fails is retried on the next sync, and an instance that already carries the tag is not touched. Once every instance of a resource carries the tag, later syncs make no describe calls for it while its instance set is unchanged. Disks attached after launch are not tagged. Existing resources are not re-tagged. Fleets, Spot Fleet requests, RunInstances instances and spot instance requests are tagged by a `CreateTags` call that follows the create call, because their IDs are known only from the create response. ORB retries that call briefly while EC2 makes a new ID visible. If `ec2:CreateTags`, `ec2:DescribeInstances` or `ec2:DescribeVolumes` is denied, the tagging step logs one warning and does not call again for that resource until the server restarts. Another lookup failure, such as an instance that no longer exists, is logged once per resource and retried quietly on later syncs. The tagging call uses:

```
ec2:CreateTags
```

For ASG resources, tagging uses the Auto Scaling API instead:

```
autoscaling:CreateOrUpdateTags
```

### What happens when tagging permissions are absent

Tagging is non-fatal by default. The `on_tag_failure` setting in the provider `tagging` config block controls the behaviour:

- `warn` (default) — ORB logs a warning and the provisioning request continues normally. Resources are created but will not carry `orb:` tags.
- `fail` — ORB raises an error and the request fails. This applies only to tagging done at or before creation (Auto Scaling group tags, launch template tags, tags sent with the create call). Once a resource has been created, ORB never fails the request because tagging failed, in either mode: `warn` logs a warning and `fail` logs an error. This covers the `orb:resource-id` tagging of fleets, Spot Fleet requests, RunInstances instances and spot instance requests. The untagged resource IDs and the error code are recorded in the request result as `provider_data.tag_failure`, except when an `instant` EC2 Fleet returns only errors and the request fails, where the log line is the only record.

Because the default is `warn`, missing `ec2:CreateTags` permission will not prevent instance provisioning. You will see log lines like:

```
WARNING Failed to tag resources [...]: An error occurred (UnauthorizedOperation) ...
```

To change the behaviour:

```json
{
  "provider": {
    "providers": [{
      "name": "aws",
      "config": {
        "tagging": {
          "on_tag_failure": "fail"
        }
      }
    }]
  }
}
```

Keep `"Resource": "*"` on the `ec2:CreateTags` statement and do not add an `ec2:CreateAction` condition to it. ORB tags fleets, Spot Fleet requests, RunInstances instances and spot instance requests after they are created, and a `CreateTags` call made after creation carries no `ec2:CreateAction`, so such a condition denies it and those resources silently stay without `orb:resource-id`.

## Launch template describe / version-create

When a template pins an existing `launch_template_id`, ORB attempts to describe it and, if override fields are also set, attempts to create a new launch template version.

`Describe` is best-effort: IAM denials (`UnauthorizedOperation`, `AccessDenied`, `AccessDeniedException`) and `InvalidLaunchTemplateId.NotFound` warn-and-pass-through the operator-supplied id/version as-is. Any other error propagates.

`CreateLaunchTemplateVersion` failure handling is controlled by `launch_template.on_update_failure`:

- `warn_on_iam_denial` (default) — fall back to the existing LT only on IAM-denial codes from `CreateLaunchTemplateVersion`; any other error propagates. Lets a minimal-permission role omit `ec2:CreateLaunchTemplateVersion` while still surfacing genuine API failures.
- `warn` — log a warning and fall back to the existing LT on any `CreateLaunchTemplateVersion` ClientError. ORB-internal errors and AWS errors from other operations (e.g. tagging) propagate.
- `fail` — propagate any failure; request fails.

This makes `ec2:DescribeLaunchTemplates*` and `ec2:CreateLaunchTemplateVersion` optional in the runtime role under the default mode.

## AMI resolution via SSM (conditional)

When a template's `image_id` is an SSM parameter path (e.g. `/aws/service/ami-amazon-linux-latest/al2023-ami-kernel-6.1-x86_64`) rather than an `ami-*` id, ORB resolves it via SSM at request time:

```
ssm:GetParameter
```

This is required when:

- A template inherits the default `image_id` from `aws_defaults.json` (the AL2023 SSM parameter).
- A template explicitly sets `image_id` to any `/aws/service/...` path.

It is **not** required when every template either pins a literal `ami-*` id, or pins a `launch_template_id` whose stored data already carries a resolved AMI.

Without `ssm:GetParameter`, the AMI resolution step fails before any EC2 call, surfacing as an opaque resolution error rather than as a missing-IAM error. Either grant the permission or override `image_id` per template.

## Machine metrics via CloudWatch (optional)

`GET /api/v1/machines/{machine_id}/metrics` reads CPU, network and memory for a machine from CloudWatch. It needs:

```
cloudwatch:GetMetricData
cloudwatch:ListMetrics
```

`cloudwatch:GetMetricData` is required. `cloudwatch:ListMetrics` is used only to find the dimension set the CloudWatch agent publishes memory under; without it the memory series is reported as unavailable with reason `permission` and the other series still work. Neither action supports resource-level permissions, so the resource is `*`.

```json
{
  "Sid": "CloudWatchMachineMetrics",
  "Effect": "Allow",
  "Action": ["cloudwatch:GetMetricData", "cloudwatch:ListMetrics"],
  "Resource": "*"
}
```

Without `cloudwatch:GetMetricData` the endpoint still answers `200`; `source` is `unavailable` and every series carries reason `permission`. Provisioning is not affected. See [Machine metrics](monitoring.md#get-apiv1machinesmachine_idmetrics) for the data sources and cost.

## Failure behaviour

| Flag | Config key | Values | Default | Effect |
|---|---|---|---|---|
| `ORB_AWS_TAGGING__ON_TAG_FAILURE` | `tagging.on_tag_failure` | `warn`, `fail` | `warn` | `warn` — logs a warning and provisioning continues; resources are created without `orb:` tags. `fail` — request fails if tagging fails at or before creation; tagging after creation never fails the request. |
| `ORB_AWS_LAUNCH_TEMPLATE__ON_UPDATE_FAILURE` | `launch_template.on_update_failure` | `fail`, `warn`, `warn_on_iam_denial` | `warn_on_iam_denial` | `warn_on_iam_denial` — fall back to existing LT only on IAM denials from `CreateLaunchTemplateVersion`; other errors propagate. `warn` — fall back on any `CreateLaunchTemplateVersion` ClientError; tagging and non-AWS errors propagate. `fail` — propagate any failure. |
| `ORB_AWS_SPOT_PLACEMENT_SCORE_ENABLED` | `spot_placement_score_enabled` | `true`, `false` | `false` | `true` — before a one-shot spot launch, ORB asks EC2 for zone scores and narrows the template's subnets to the top-scoring zones (see [Spot placement scoring](#spot-placement-scoring-optional)). Any failure, including a denied call, logs a warning and the launch proceeds with the template's own subnets. |

## Spot placement scoring (optional)

Needed only when `spot_placement_score_enabled` is `true` (default `false`). ORB then calls `ec2:GetSpotPlacementScores` and `ec2:DescribeSubnets` once each before a one-shot spot launch. Neither action supports resource-level permissions, so the statement uses `"Resource": "*"`.

| Action | Why |
|---|---|
| `ec2:GetSpotPlacementScores` | Scores each availability zone for the template's instance types |
| `ec2:DescribeSubnets` | Maps the template's subnets to zone ids, which is how scores are reported |

If either call is denied or fails, ORB logs a warning (at most once per failure type every 15 minutes) and launches with the template's subnets unchanged. Scoring never blocks provisioning.

AWS limits scoring: the target capacity accepted is based on your recent Spot usage, and AWS can limit new request configurations within a 24-hour period. A request over either limit fails, and ORB falls back as above.

## Example least-privilege IAM policy

The policy below covers all four handler types with tagging and launch template management. Remove the blocks for handler types you do not use.

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "EC2FleetPermissions",
      "Effect": "Allow",
      "Action": [
        "ec2:CreateFleet",
        "ec2:DeleteFleets",
        "ec2:ModifyFleet",
        "ec2:DescribeFleets",
        "ec2:DescribeFleetInstances"
      ],
      "Resource": "*"
    },
    {
      "Sid": "SpotFleetPermissions",
      "Effect": "Allow",
      "Action": [
        "ec2:RequestSpotFleet",
        "ec2:CancelSpotFleetRequests",
        "ec2:ModifySpotFleetRequest",
        "ec2:DescribeSpotFleetRequests",
        "ec2:DescribeSpotFleetInstances"
      ],
      "Resource": "*"
    },
    {
      "Sid": "ASGPermissions",
      "Effect": "Allow",
      "Action": [
        "autoscaling:CreateAutoScalingGroup",
        "autoscaling:UpdateAutoScalingGroup",
        "autoscaling:DeleteAutoScalingGroup",
        "autoscaling:TerminateInstanceInAutoScalingGroup",
        "autoscaling:DescribeAutoScalingGroups",
        "autoscaling:DescribeAutoScalingInstances",
        "autoscaling:CreateOrUpdateTags",
        "autoscaling:SetDesiredCapacity"
      ],
      "Resource": "*"
    },
    {
      "Sid": "RunInstancesPermissions",
      "Effect": "Allow",
      "Action": [
        "ec2:RunInstances"
      ],
      "Resource": "*"
    },
    {
      "Sid": "InstanceManagement",
      "Effect": "Allow",
      "Action": [
        "ec2:DescribeInstances",
        "ec2:DescribeVolumes",
        "ec2:TerminateInstances"
      ],
      "Resource": "*"
    },
    {
      "Sid": "LaunchTemplateManagement",
      "Effect": "Allow",
      "Action": [
        "ec2:CreateLaunchTemplate",
        "ec2:CreateLaunchTemplateVersion",
        "ec2:DescribeLaunchTemplates",
        "ec2:DescribeLaunchTemplateVersions",
        "ec2:DeleteLaunchTemplate",
        "ec2:DeleteLaunchTemplateVersions"
      ],
      "Resource": "*"
    },
    {
      "Sid": "Tagging",
      "Effect": "Allow",
      "Action": [
        "ec2:CreateTags"
      ],
      "Resource": "*"
    },
    {
      "Sid": "STSForSpotFleetRoleResolution",
      "Effect": "Allow",
      "Action": [
        "sts:GetCallerIdentity"
      ],
      "Resource": "*"
    },
    {
      "Sid": "SSMForAMIResolution",
      "Effect": "Allow",
      "Action": [
        "ssm:GetParameter"
      ],
      "Resource": "arn:aws:ssm:*::parameter/aws/service/*"
    },
    {
      "Sid": "SpotPlacementScoringOptional",
      "Effect": "Allow",
      "Action": [
        "ec2:GetSpotPlacementScores",
        "ec2:DescribeSubnets"
      ],
      "Resource": "*"
    }
  ]
}
```

`SpotPlacementScoringOptional` is needed only when spot placement scoring is enabled (see [Spot placement scoring](#spot-placement-scoring-optional)).

`SSMForAMIResolution` can be omitted if no template ever uses an SSM-style `image_id` (see [AMI resolution via SSM](#ami-resolution-via-ssm-conditional)). The resource scopes access to the AWS-published public parameters under `/aws/service/`.

- **Partition:** the ARN uses the `aws` partition. In `aws-cn` and `aws-us-gov` use `arn:aws-cn:ssm:*::parameter/aws/service/*` or `arn:aws-us-gov:ssm:*::parameter/aws/service/*` (or `arn:${AWS::Partition}:...` in CloudFormation).
- **Your own parameters:** ORB reads SSM parameters with decryption enabled. If a template's `image_id` points at a parameter in your own account, widen the resource to that parameter's ARN (`arn:aws:ssm:<region>:<account-id>:parameter/<path>`), and for a `SecureString` parameter also allow `kms:Decrypt` on its key.

### Minimal policy (EC2Fleet only, tagging optional)

If you only use EC2Fleet and are comfortable with the default `on_tag_failure: warn` behaviour, you can omit `ec2:CreateTags` and the policy reduces to the one below. Without `ec2:CreateTags`, fleets, instant fleet instances, Spot Fleet requests, RunInstances instances and spot instance requests carry no `orb:` tags set after creation, and a warning is logged for each:

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "ORBMinimal",
      "Effect": "Allow",
      "Action": [
        "ec2:CreateFleet",
        "ec2:DeleteFleets",
        "ec2:ModifyFleet",
        "ec2:DescribeFleets",
        "ec2:DescribeFleetInstances",
        "ec2:DescribeInstances",
        "ec2:TerminateInstances",
        "ec2:CreateLaunchTemplate",
        "ec2:CreateLaunchTemplateVersion",
        "ec2:DescribeLaunchTemplates",
        "ec2:DescribeLaunchTemplateVersions",
        "ec2:DeleteLaunchTemplate",
        "ec2:DeleteLaunchTemplateVersions"
      ],
      "Resource": "*"
    }
  ]
}
```

Add `ssm:GetParameter` if any template uses an SSM-style `image_id` (including the default `image_id` shipped in `aws_defaults.json`).

## IAM role for SpotFleet

SpotFleet requires a service-linked role so the EC2 Spot Fleet service can launch and terminate instances on your behalf. If the role does not already exist in your account, create it once:

```bash
aws iam create-service-linked-role --aws-service-name spotfleet.amazonaws.com
```

The role ARN takes the form:

```
arn:aws:iam::<account-id>:role/aws-service-role/spotfleet.amazonaws.com/AWSServiceRoleForEC2SpotFleet
```

ORB resolves short role aliases (e.g. `AWSServiceRoleForEC2SpotFleet`) to the full ARN automatically using `sts:GetCallerIdentity`.

## PassRole

If ORB assumes an IAM role to interact with AWS (via `ORB_AWS_ROLE_ARN`), the calling principal needs `iam:PassRole` on that role:

```json
{
  "Effect": "Allow",
  "Action": "iam:PassRole",
  "Resource": "arn:aws:iam::<account-id>:role/<orb-role-name>"
}
```
