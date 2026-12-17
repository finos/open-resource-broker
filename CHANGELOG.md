# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](http://keepachangelog.com/en/1.0.0/)
and this project adheres to [Semantic Versioning](http://semver.org/spec/v2.0.0.html).

<!-- insertion marker -->

## v1.12.0 (2026-12-17)

### Bug Fixes

- Align scheduler field mapper defaults
  ([`df1966b`](https://github.com/finos/open-resource-broker/commit/df1966bbe3467148914fa30052bb571f32e929fb))

- Classify storage export and import in the help sweep, stop logging the request id, run the column
  layout probe in CI
  ([`6aad662`](https://github.com/finos/open-resource-broker/commit/6aad662244c28ab0388c9a7b6fc87e44fbe1ad6c))

- Detect registered SSE router for worker warning
  ([`cac598b`](https://github.com/finos/open-resource-broker/commit/cac598bdcc62c99d87161f704eeaed985d9625b6))

- Format worker warning test imports
  ([`5e63cd0`](https://github.com/finos/open-resource-broker/commit/5e63cd0771145b48799f2f70108181fa8befb20f))

- Keep file-size ceilings at their prior values, retry a stuck return-request cancel, rerun the
  startup reconcile after a lost lease and roll DynamoDB upgrades
  ([`3a91f5d`](https://github.com/finos/open-resource-broker/commit/3a91f5d0a08aaeae09892c6d7798cf6f665f6999))

- Keep the typed operation fields resolvable for pydantic, log without user text and add missing
  docstrings
  ([`61b74f7`](https://github.com/finos/open-resource-broker/commit/61b74f7a386f61495ec9b1f2e63a2a3394ecd6c7))

- Preserve HostFactory output default
  ([`e279dcd`](https://github.com/finos/open-resource-broker/commit/e279dcd670d0b4a8fbe74a1fa1a051e5fcf99751))

- Preserve OCI launch choices after template reload
  ([`b1369bb`](https://github.com/finos/open-resource-broker/commit/b1369bb715575eca9bd9a0f52c501bdf2ecf544b))

- Support OCI IMDSv2-only worker launches
  ([`7e9f2e1`](https://github.com/finos/open-resource-broker/commit/7e9f2e1a2fc2d339b23ef09627664d85cd981932))

- **api**: Return the standard error envelope for an unknown request on the correlation route
  ([`78d0afa`](https://github.com/finos/open-resource-broker/commit/78d0afad4a8fe5826937571c0b7ef051710d238e))

- **auth**: Clear the CodeQL repeated-import findings and pass the session token in the correlation
  test
  ([`bc2fac7`](https://github.com/finos/open-resource-broker/commit/bc2fac74813a0f280c53f0bcc92aab922f349491))

- **auth**: Hand the generated admin password over in a private file instead of printing it
  ([`aef170e`](https://github.com/finos/open-resource-broker/commit/aef170e72ae49841a6126ef4bd0b6cbdaddcf03a))

- **auth**: Harden JWKS fetching
  ([`d4d76d4`](https://github.com/finos/open-resource-broker/commit/d4d76d4cd3baccabcf1528ae0d29fee561ebe093))

- **auth**: Keep the generated password out of the data flow that reaches the console message
  ([`fd4c5f2`](https://github.com/finos/open-resource-broker/commit/fd4c5f290f7784d2a951e041d6e88088a3515a52))

- **auth**: Pass the login field autocomplete hint as a custom attribute, refresh the API spec
  ([`d2f4254`](https://github.com/finos/open-resource-broker/commit/d2f4254619ab50ed4dae21437e889f38fc6249ab))

- **auth**: Treat a deeply nested session token payload as not a session token
  ([`0a64353`](https://github.com/finos/open-resource-broker/commit/0a64353315988c324c4986c49d43e733f326841e))

- **auth**: Warn on in-memory logout state and answer a bad credential file with a generic 401
  ([`19d531c`](https://github.com/finos/open-resource-broker/commit/19d531c56af05cfde035fa4716c513af053ca348))

- **aws**: Alert on skipped request-fleet teardown, restore only the capacity subtracted, cover
  cancel paths
  ([`3da49c0`](https://github.com/finos/open-resource-broker/commit/3da49c0ad9827eefd7be68469f9fb08c748559cd))

- **aws**: Break the import cycle between the strategy and health registration
  ([`fc77e40`](https://github.com/finos/open-resource-broker/commit/fc77e40678812ebae5e79780d2c5eff2321f7e48))

- **aws**: Carry the metrics window and resource tagging flag on typed operation fields
  ([`85cb626`](https://github.com/finos/open-resource-broker/commit/85cb626e8652fe579784de1ad9c7408f7cc918e5))

- **aws**: Default the image cache provider name to aws when the strategy is unnamed
  ([`2938946`](https://github.com/finos/open-resource-broker/commit/2938946cfb3e3ad80157d6b515a451ceeba3ec5d))

- **aws**: Keep defaults for config-port stand-ins in the fleet role lookup
  ([`6b5e84c`](https://github.com/finos/open-resource-broker/commit/6b5e84c50b2311c581bf84d0a30eff169aa04cd4))

- **aws**: Report instances AWS did not accept for termination on the adapter and fleet paths
  ([`d9c2c2b`](https://github.com/finos/open-resource-broker/commit/d9c2c2b93e837371880ec99c6f9c1201180a82a5))

- **aws**: Report instances the direct terminate call did not stop as failed
  ([`416aaa4`](https://github.com/finos/open-resource-broker/commit/416aaa40fe1dd5083a52812468d3f23fde2b5828))

- **aws**: Report stale machine metrics as unavailable and do not cache a failed memory lookup
  ([`3b34c7f`](https://github.com/finos/open-resource-broker/commit/3b34c7f2d3653d1de6f9e788b8ba52a2f82bb92e))

- **aws**: Resolve a single enabled instance for any row and narrow the MicroVM image form
  ([`79017f5`](https://github.com/finos/open-resource-broker/commit/79017f5a399b8077b5fc41b6aaf348ace23234ac))

- **aws**: Restore the lowered fleet target when the terminate call fails as a whole
  ([`3be2b0a`](https://github.com/finos/open-resource-broker/commit/3be2b0a34abe4f0c5c910d8c55310be700c64c2c))

- **azure**: Reference an SSH key in the generated VM example templates
  ([`994df86`](https://github.com/finos/open-resource-broker/commit/994df8607a25da1b579b03c87a83e44c39bbd2b1))

- **azure,gcp**: Accept the attributes object stored in a HostFactory row
  ([`a869935`](https://github.com/finos/open-resource-broker/commit/a869935f9891f5b9e563d839355f2f8e4be5cdaf))

- **ci**: Batch the request benchmarks above the comparison floor and document the benchmark script
  ([`f3a2fb9`](https://github.com/finos/open-resource-broker/commit/f3a2fb96bc74c42575e719caeccdab8582b390e2))

- **ci**: Classify the new request commands, export the new routes and keep shellcheck clean
  ([`7aabd57`](https://github.com/finos/open-resource-broker/commit/7aabd5751879663a733cc8ab71be9791c3602b9c))

- **ci**: Detect unused imports from the AST so the check needs no extra tool
  ([`ed613f1`](https://github.com/finos/open-resource-broker/commit/ed613f1948a3574043f502a868f209da0fe474c2))

- **ci**: Do not refile security exception issues that already exist
  ([`cd534a7`](https://github.com/finos/open-resource-broker/commit/cd534a7ce1f10aab12b26edd409215186d5741a9))

- **ci**: Ignore malformed Retry-After headers when retrying licence fetches
  ([`48c3232`](https://github.com/finos/open-resource-broker/commit/48c3232dd897f44e6a23f97592f36740f4919d9f))

- **ci**: Read project config with the runner's yq instead of a Docker image
  ([`52c03f4`](https://github.com/finos/open-resource-broker/commit/52c03f428821b89744af9772096a5b1d430267b8))

- **ci**: Read unused imports from Ruff F401 so the check runs without autoflake
  ([`20f0a33`](https://github.com/finos/open-resource-broker/commit/20f0a33effc1b3b311a780ed2e0926b5661da1b8))

- **ci**: Report SDK licence metadata fetch failures as fetch errors
  ([`d41ebe4`](https://github.com/finos/open-resource-broker/commit/d41ebe447689095ba81db22bf9b4b8ed3bcd4c0d))

- **ci**: Report unused imports on their own line and correct the local-run docs
  ([`cc514d5`](https://github.com/finos/open-resource-broker/commit/cc514d50bb27369c77b0ce5b9f95ec225cf76054))

- **ci**: Write audit status lines without print
  ([`b02ca0a`](https://github.com/finos/open-resource-broker/commit/b02ca0a5046c437e7b4907a053947a3d102fb59d))

- **cli**: Classify providers scaffold in the help sweep and tidy operation mirror
  ([`9f95310`](https://github.com/finos/open-resource-broker/commit/9f953109adeee89c256a93c679a1f4ebc7e13903))

- **cli**: Write provider and infrastructure changes to the loaded config file
  ([`2962b7d`](https://github.com/finos/open-resource-broker/commit/2962b7d022e534725309d8a9bf81b5ce9bcb883d))

- **config**: Apply --config to every configuration consumer
  ([`ce8cfa0`](https://github.com/finos/open-resource-broker/commit/ce8cfa0d9ccc47147a05259c25e9f9eb19586a0a))

- **config**: Honour ORB_CONFIG_FILE when no path is given
  ([`9ba3a1e`](https://github.com/finos/open-resource-broker/commit/9ba3a1e6ea63e91c4d10e1289bada3297e69e251))

- **config**: Keep the seeded configuration manager when a container build fails
  ([`94bf052`](https://github.com/finos/open-resource-broker/commit/94bf052aa9c9494a48ee2a5d9805eb1835e08ce7))

- **config**: Leave BUILD_DATE unset in .env.example
  ([`6148682`](https://github.com/finos/open-resource-broker/commit/6148682fdfc7f84812f1b40ece42ed8604a452c7))

- **csharp**: Bump System.Text.Json to 10.0.16
  ([`9fe5486`](https://github.com/finos/open-resource-broker/commit/9fe5486f8298270392fc981fa5b5f1c1104be8f5))

- **deps**: Keep the lock diff to the filelock requirement lines
  ([`fb35a4d`](https://github.com/finos/open-resource-broker/commit/fb35a4d755447f2c192607681969248b1d87c265))

- **deps**: Split the filelock requirement by Python version
  ([`5cbba2c`](https://github.com/finos/open-resource-broker/commit/5cbba2c5f16dcad84816ef977f261538ccbfe593))

- **deps**: Update semver to 3.2.0 in changelog tool requirements
  ([`219bc0f`](https://github.com/finos/open-resource-broker/commit/219bc0f4f65c8be0cc4f2c7869b3e98df5836782))

- **docs**: Read the OpenAPI description from the package description, add docstrings to the licence
  check and merge repeated /me wording
  ([`961028b`](https://github.com/finos/open-resource-broker/commit/961028bb281744c8aa0adb564d1e2d0ce888d5b1))

- **domain**: Read the capitalised Key/Value shape in ResourceTag.from_dict
  ([`6b99364`](https://github.com/finos/open-resource-broker/commit/6b993647e51dffddc0de25e23653849c877e1139))

- **domain**: Reject non-ASCII digits and leading-zero octets in CIDR validation
  ([`de8fb59`](https://github.com/finos/open-resource-broker/commit/de8fb5981534ecf2536d32ef9f4ba4323df6028b))

- **init**: Honour --config and ORB_CONFIG_FILE as the init target
  ([`a77d273`](https://github.com/finos/open-resource-broker/commit/a77d273895aa58c88821dbac3c757766857d153b))

- **interface**: Use one import style per init handler test module and guard the strategy import
  cycle
  ([`60d1672`](https://github.com/finos/open-resource-broker/commit/60d167234b7bbb8ccadb91a997abf3c7dce16977))

- **k8s**: Delete orphan pods with a uid precondition
  ([`4e6c924`](https://github.com/finos/open-resource-broker/commit/4e6c924f561ff42db18d78ceb6823e16ebe35c62))

- **k8s**: Fail invalid-placement machines in a return without the unreadable wait
  ([`5bb3436`](https://github.com/finos/open-resource-broker/commit/5bb3436b3dcccab0e920f49ecc0a6450a8dded1d))

- **k8s**: Keep legacy request id lookup on the cancel path
  ([`4d355c2`](https://github.com/finos/open-resource-broker/commit/4d355c2e3f284b4d5b02518f4588aea7a99de58b))

- **k8s**: List instance-registered handlers in example templates
  ([`c119632`](https://github.com/finos/open-resource-broker/commit/c119632ed8f0ee92e3a269fa0e62cdf6f644a59e))

- **k8s**: Map userDataScript to machine_bootstrap without replacing the container command
  ([`deada01`](https://github.com/finos/open-resource-broker/commit/deada0107d13964dc0d887f9583bf04d54548bb1))

- **k8s**: Name invalid-placement machines in the failed return message
  ([`21facc7`](https://github.com/finos/open-resource-broker/commit/21facc7f06c82bbea11da1a56638f49cd57e42b6))

- **k8s**: Orphan GC review follow-ups from #859 and #858
  ([`3a32805`](https://github.com/finos/open-resource-broker/commit/3a328053342396f3a3f82d9ec4482edd0ecca20d))

- **k8s**: Pass the cancel request id as a string
  ([`51094cc`](https://github.com/finos/open-resource-broker/commit/51094cc77e38eb6a17e2aa3a54e80028769ff78e))

- **k8s**: Plain __all__ assignment so CodeQL sees K8S_PROVIDER_APIS exported
  ([`b2cb03e`](https://github.com/finos/open-resource-broker/commit/b2cb03e4923d0b5221790189465dc10aeefd1195))

- **k8s**: Record invalid placement ids on the failed return request
  ([`b282970`](https://github.com/finos/open-resource-broker/commit/b2829702c3628fb264dfc786fa5dae6848b5ef0e))

- **k8s**: Report the rejected field of a k8s template dict and limit toleration operators
  ([`7feb3a1`](https://github.com/finos/open-resource-broker/commit/7feb3a17279ef00a4ec1acfc1a79260304945619))

- **k8s**: Route every last_error write through the helper; warn once per uid-less object
  ([`a1a58ce`](https://github.com/finos/open-resource-broker/commit/a1a58ce9d5d60febd732b60c0e65d54ef89e9d95))

- **k8s**: Route the restart_policy warning through the handler logger in the Deployment and
  StatefulSet spec builders
  ([`aaabc9f`](https://github.com/finos/open-resource-broker/commit/aaabc9f9f905fa2d7f0e5449f9daf3e5d46454e1))

- **k8s**: Skip cancellation when an operation carries no request id
  ([`702b3c5`](https://github.com/finos/open-resource-broker/commit/702b3c5bf96c48a8de84999a765c53dc88f5b158))

- **k8s**: Test that default tolerations need a string value, and drop a needless lambda in a
  template test
  ([`fc34cc9`](https://github.com/finos/open-resource-broker/commit/fc34cc9732a6fb955599754f64ce5a0d195e2fa5))

- **k8s**: Update last_error and the warned set under the GC stats lock
  ([`dffc835`](https://github.com/finos/open-resource-broker/commit/dffc83505b5f5ecfa8a4847d3ca0ec360ed1941a))

- **kubeswift**: Drop the get_supported_apis override that repeats the base method
  ([`1a69a50`](https://github.com/finos/open-resource-broker/commit/1a69a50e1af14996ffb396264043aefd09567c1e))

- **kubeswift**: Leave userDataScript unmapped so loading and creating a row agree
  ([`fa67572`](https://github.com/finos/open-resource-broker/commit/fa67572858eb133043c0f4d58fe419c4cfb87df0))

- **kubeswift**: Review fixes for the sandbox handler
  ([`f9e8ed1`](https://github.com/finos/open-resource-broker/commit/f9e8ed105235a953c0c21addaae4dca2b35cdc4b))

- **logging**: Load the OpenTelemetry log handler from the package that ships it
  ([`7253c58`](https://github.com/finos/open-resource-broker/commit/7253c583bd9f30311ea75fb3fb03e6db655f150c))

- **mcp**: Require the operator role for get_provider_config
  ([`67ada6e`](https://github.com/finos/open-resource-broker/commit/67ada6ef71173840a89d6269e6d414daa0631928))

- **oci**: Reject public IPs on restricted subnets before launch
  ([`166be0f`](https://github.com/finos/open-resource-broker/commit/166be0f22766211b9964d11d1965569a8476f92b))

- **oci**: Treat an exact 'Out of host capacity' 500 as a capacity failure
  ([`1a5d5c7`](https://github.com/finos/open-resource-broker/commit/1a5d5c7a671a0e9713c9097d403b16a8e1487ebc))

- **plugins**: Bootstrap an entry-point provider type from its plugin instance
  ([`79b3cff`](https://github.com/finos/open-resource-broker/commit/79b3cff07e7930b6691e84c03cfcfdcab8ebb3b3))

- **providers**: Break the import cycle between strategy capabilities and value objects
  ([`257cc8a`](https://github.com/finos/open-resource-broker/commit/257cc8a160d00a54a39d53cd6445300aa1566174))

- **providers**: Log the provider type instead of derived module and function names on registration
  failure
  ([`84da7c6`](https://github.com/finos/open-resource-broker/commit/84da7c6fa8ec19f39fc3fb15f1ed15537fe71899))

- **providers**: Resolve the wired container for AWS and Kubernetes strategies
  ([`068c0d8`](https://github.com/finos/open-resource-broker/commit/068c0d8b7b6f3ae03dd6fa11784a2123ce3363a9))

- **release**: Accept the stamped changelog layout, cover the credentialed environment and keep
  config on main
  ([`2f3f674`](https://github.com/finos/open-resource-broker/commit/2f3f6748f63d91c53093df0552f765dcbbc0cf84))

- **release**: Check the stamped lock diff, cover the scan dispatch job and clean the release
  scripts
  ([`f70c3b3`](https://github.com/finos/open-resource-broker/commit/f70c3b373b94e1a3451c6cd0599671967acbe03e))

- **scheduler**: Keep native GCP and Azure HostFactory output and validate HostFactory rows
  ([`2e107d3`](https://github.com/finos/open-resource-broker/commit/2e107d31ffa402614ab778d6624166b06a0a274c))

- **scheduler**: List the stored attributes when a provider cannot derive them
  ([`a33fb7a`](https://github.com/finos/open-resource-broker/commit/a33fb7a4c7a7c3f83c073d53dcd8038f3b1559ef))

- **scheduler**: Tolerate field adapters without the output and native-name hooks
  ([`83a247b`](https://github.com/finos/open-resource-broker/commit/83a247b90db19cb8aa7143144a5eb9afc4cbe16e))

- **scripts**: Avoid pipefail grep races and portable cp in shell scripts
  ([`f9ff9f3`](https://github.com/finos/open-resource-broker/commit/f9ff9f3b52752ba8ac30119fffc5e4e4122fe560))

- **scripts**: Keep the original failure and validation paths in shell scripts
  ([`e03d52c`](https://github.com/finos/open-resource-broker/commit/e03d52c1c70282eddb75c08531c405e0949c8194))

- **sdk**: Keep the Gradle wrapper batch script on CRLF line endings
  ([`e7501db`](https://github.com/finos/open-resource-broker/commit/e7501dba4edd4d0990e371ccd4a488c9e0b99e96))

- **sdk**: Raise TypeScript SDK minimatch and cross-spawn overrides above the advisory ranges
  ([`4617fa7`](https://github.com/finos/open-resource-broker/commit/4617fa7fe4785d8a0add069cce69a090714fbe11))

- **sdk**: Regenerate C# lock file for System.Text.Json 10.0.16
  ([`90225de`](https://github.com/finos/open-resource-broker/commit/90225de3b3570e1d2598cea2f8a78788136efcc1))

- **sdk**: Update the Go conformance call for the optional stats filters
  ([`dfd9afa`](https://github.com/finos/open-resource-broker/commit/dfd9afa14cb6941756254646f1b2920cbcbf3333))

- **security**: Pick up patched packages and drop the resolved exceptions
  ([`5225b40`](https://github.com/finos/open-resource-broker/commit/5225b4033ed06b8685fdcf7bc637c34932d0c8d2))

- **server**: Pass the loaded configuration file to UI child processes
  ([`c191e7d`](https://github.com/finos/open-resource-broker/commit/c191e7d0f3be39dd5fc58a685122977d494b35d4))

- **server**: Reach the Lease API directly, ignoring proxy and netrc settings
  ([`90eb203`](https://github.com/finos/open-resource-broker/commit/90eb203c7fde18fb97708d3dac959b9e7199c765))

- **server**: Resolve a relative --config before handing it to the UI child
  ([`8a6efc5`](https://github.com/finos/open-resource-broker/commit/8a6efc51aacb4b2d4f9563e0a3b28a2e8448673f))

- **storage**: Resolve JSON repository files from storage.json_strategy
  ([`6646aea`](https://github.com/finos/open-resource-broker/commit/6646aea9c36ced0a2ba17de5bab08ec177b89fde))

- **template**: Validate a loaded row by its canonical field names
  ([`2c875d4`](https://github.com/finos/open-resource-broker/commit/2c875d4700452fda5ec9433690d7f16d071d3b1d))

- **templates**: Default the template region or location from the provider instance
  ([`98d6ba6`](https://github.com/finos/open-resource-broker/commit/98d6ba6d4b0dcdfb1383c28314e6df9e287b7a32))

- **templates**: Judge a row naming a Kubernetes or OCI instance by that type in any file
  ([`9179c12`](https://github.com/finos/open-resource-broker/commit/9179c12cae007b0bf0db21504f06dd356a771b80))

- **templates**: Keep an explicit nested provider_config region over the instance default
  ([`f481411`](https://github.com/finos/open-resource-broker/commit/f481411abb5f293f45ea8c0058b23c9466d01e9c))

- **templates**: Keep fleet_type a warning on APIs that ignore it and record how rows reach a
  provider
  ([`522c7a7`](https://github.com/finos/open-resource-broker/commit/522c7a7d2051954ef7a25af9a359bee72ddecd46))

- **templates**: Look for templates next to an explicitly named config file
  ([`6ec0d59`](https://github.com/finos/open-resource-broker/commit/6ec0d59b56232be9db4a337d4e61f797c90c179d))

- **templates**: Reject APIs of disabled providers, judge named k8s and OCI rows by their file, and
  test the GCP MIG rule
  ([`98d6de5`](https://github.com/finos/open-resource-broker/commit/98d6de5893971733026c50950004b3a1d388b80d))

- **templates**: Reject only Azure and GCP APIs of a disabled provider at load, and test duplicate
  ids across typed and untyped files
  ([`3e91f30`](https://github.com/finos/open-resource-broker/commit/3e91f308c7593381b27be41f7308e4167a09dd36))

- **templates**: Warn on untyped k8s and OCI template rows at load
  ([`51cc6c3`](https://github.com/finos/open-resource-broker/commit/51cc6c35e3797469abf93394f9e119ff49fbc016))

- **tests**: Align the authorization page with the /me permissions wording and run the benchmark
  floor check outside xdist
  ([`87b4cfc`](https://github.com/finos/open-resource-broker/commit/87b4cfc30c1c7a091dce710b5b69767bdbb20fcf))

- **ui**: End the dashboard session on a rejected token from every page
  ([`59b5882`](https://github.com/finos/open-resource-broker/commit/59b588296be5fb48f0d553e2a2f2836e5360ed68))

- **ui**: Fetch drawer telemetry off the poll path and test redaction on correlated logs
  ([`3de1ec0`](https://github.com/finos/open-resource-broker/commit/3de1ec080da90ee3a970ba51776dae846478d771))

- **ui**: Make column drag work in the browser and keep recorded timeline types stable
  ([`0bf3479`](https://github.com/finos/open-resource-broker/commit/0bf3479f467a858ea41637af55ae926532dfc399))

- **ui**: Show telemetry lines in the drawer for requests that already finished
  ([`dd65d73`](https://github.com/finos/open-resource-broker/commit/dd65d73a5e4b52cc34589fa706a8a9eaf3e29cb9))

### Features

- Add optional OCI launch compatibility preflight
  ([`5d7eee5`](https://github.com/finos/open-resource-broker/commit/5d7eee507a046bde39211dc9b5d9940f97742133))

- Honor explicit OCI public IP assignment
  ([`27a83d1`](https://github.com/finos/open-resource-broker/commit/27a83d1c8a2dff595ee0012f546169440988c669))

- Support OCI boot volume performance selection
  ([`b00fe65`](https://github.com/finos/open-resource-broker/commit/b00fe6575c5a8e469865dfe34c2b816a1bd28a11))

- **api**: Serve the request timeline and machine history from the event log
  ([`cd6281f`](https://github.com/finos/open-resource-broker/commit/cd6281f7323306efa1c564a89352ee717bc0fc7f))

- **auth**: Add a service-account JWT strategy
  ([`bfa264e`](https://github.com/finos/open-resource-broker/commit/bfa264ef4a9176ec2de909a0eee071e98f4b5d17))

- **auth**: Add an API key strategy
  ([`8e4d9c5`](https://github.com/finos/open-resource-broker/commit/8e4d9c58bcb54d0d703b4725ecd5a2a24efa55f0))

- **auth**: Add an OIDC strategy with discovery
  ([`82d2ac7`](https://github.com/finos/open-resource-broker/commit/82d2ac78b05943c5761e36365c038faf29337caf))

- **auth**: Authenticate from a verified client certificate
  ([`33187b3`](https://github.com/finos/open-resource-broker/commit/33187b33b2ff1b4f002a15f114a0b6b80bc77981))

- **auth**: Bootstrap the admin credential and add orb auth set-password
  ([`4ffaa94`](https://github.com/finos/open-resource-broker/commit/4ffaa9452bd87d9ab3cd50da53c9ea6bb4348b4d))

- **auth**: Expand roles to permissions at authentication time
  ([`820d8df`](https://github.com/finos/open-resource-broker/commit/820d8df61ddeedfe1f73054f2eb3c14e6334b240))

- **auth**: Local login with sessions, CSRF protection and login rate limiting
  ([`0a8b4e0`](https://github.com/finos/open-resource-broker/commit/0a8b4e07fd50409e85e4637895429c022e671dd9))

- **auth**: Rate limit failed bearer token attempts
  ([`480a047`](https://github.com/finos/open-resource-broker/commit/480a047e397a50dee6139e164892033617249ca3))

- **auth**: Rotate session tokens near expiry and add logout
  ([`1972f74`](https://github.com/finos/open-resource-broker/commit/1972f74373581a459b1a39241310f685dab2d9a8))

- **aws**: Add register_handler for plugin provider_api handlers
  ([`72e10a3`](https://github.com/finos/open-resource-broker/commit/72e10a3897b06f389898e7103d26384938208cff))

- **aws**: Score spot placements by availability zone before one-shot launches
  ([`a7d7c30`](https://github.com/finos/open-resource-broker/commit/a7d7c302269a5389f4dcb7d14e0940a49a0dca69))

- **aws**: Serve machine metrics from CloudWatch
  ([`dfa78f6`](https://github.com/finos/open-resource-broker/commit/dfa78f60349e0236fb5819dc5b9c71c428af3fff))

- **aws**: Share one tag key set across the AWS provisioning paths and document the capacity split
  per API
  ([`a6bdd05`](https://github.com/finos/open-resource-broker/commit/a6bdd05043cf5cbb1c0fcfb89c2b8f098373e187))

- **aws**: Tag fleets, spot requests and RunInstances resources with orb:resource-id
  ([`6589f26`](https://github.com/finos/open-resource-broker/commit/6589f261e90f4a88ccc3201ea784bdb4108c547f))

- **aws**: Validate AWS templates on the validate path
  ([`39a9645`](https://github.com/finos/open-resource-broker/commit/39a964585058998f65a565add6c4514ea8ad965b))

- **cli**: Add providers scaffold command
  ([`78d8a93`](https://github.com/finos/open-resource-broker/commit/78d8a930c91447467125eddf73f81c702c21382d))

- **cli**: Add storage export and import
  ([`d239fd6`](https://github.com/finos/open-resource-broker/commit/d239fd6c4fd5e06dc3dbeec0e8130a75041e5eec))

- **deploy**: Collector for metrics, traces and logs
  ([`91ff621`](https://github.com/finos/open-resource-broker/commit/91ff6217b0d62793f81b960f3be429c456ba5dd2))

- **deploy**: Service level objectives, burn-rate alerts, dashboards and runbooks
  ([`5d3293a`](https://github.com/finos/open-resource-broker/commit/5d3293a9d5e7cc4e76e081489287ca3688d54fdf))

- **events**: Record request and machine lifecycle events in the event log
  ([`c11f479`](https://github.com/finos/open-resource-broker/commit/c11f479edd37da0618e06af6c2e0dd38f61f4feb))

- **helm**: Accept more than one replica with DynamoDB storage and leader election
  ([`735a6cb`](https://github.com/finos/open-resource-broker/commit/735a6cb9c16544764def87c513cbb269b88eac25))

- **helm**: KubeSwift templates from provider.kubeswift.templates
  ([`05c9575`](https://github.com/finos/open-resource-broker/commit/05c9575b0c3c0c53cdddbb7566f7daec0b4fb527))

- **helm**: Support provider.type kubeswift
  ([`af4c133`](https://github.com/finos/open-resource-broker/commit/af4c1331db50c60762df78c11ddcd20a0d2697aa))

- **k8s**: One supported provider API list, overridable per provider class
  ([`4c5c183`](https://github.com/finos/open-resource-broker/commit/4c5c183506b673f16611eee8f80286ffd5fe6398))

- **k8s**: Sweep custom resource kinds supplied by the provider type in the orphan GC
  ([`fd5fdfb`](https://github.com/finos/open-resource-broker/commit/fd5fdfb9d5e9e350d41f510cbc97ec9bb915050c))

- **kubeswift**: KubeSwift provider type for SwiftSandbox microVMs (experimental)
  ([`f054e7a`](https://github.com/finos/open-resource-broker/commit/f054e7ac1757f40217360ff647087c03c40b6a23))

- **kubeswift**: Orphan cleanup of SwiftSandbox objects
  ([`ff81f1e`](https://github.com/finos/open-resource-broker/commit/ff81f1ef6a96a5de8979bae3aaf5f6ffd6dcc7fb))

- **observability**: Add provisioning duration statistics
  ([`e445295`](https://github.com/finos/open-resource-broker/commit/e4452958be72f406546e6af1db94df8d420ec5e8))

- **observability**: Enforce attribute allowlist and document the policy
  ([`65e7f78`](https://github.com/finos/open-resource-broker/commit/65e7f78d7fcac8fda7ba73b89cf994db5efa5a74))

- **observability**: Export logs over OTLP
  ([`c7fbb6c`](https://github.com/finos/open-resource-broker/commit/c7fbb6c4c74d8ba12050efd795debf5277d96d2a))

- **observability**: Join a request with its logs, traces and metrics
  ([`498da0f`](https://github.com/finos/open-resource-broker/commit/498da0fe19d831ba5357c908173003d62eadba60))

- **observability**: Ports for reading back logs, traces and metrics
  ([`ad00480`](https://github.com/finos/open-resource-broker/commit/ad004806a202c63fa6c3574aa88e4fd8d6ad2b23))

- **observability**: Serve a request with its telemetry on every interface
  ([`80cd21b`](https://github.com/finos/open-resource-broker/commit/80cd21b6547635471c54f8612099d60f97e123ce))

- **observability**: Tag spans, logs and metrics with request and machine ids
  ([`449aefe`](https://github.com/finos/open-resource-broker/commit/449aefe1c0b4110fb264603147e03d886045f147))

- **release**: Add release tooling for the release pull request flow
  ([`fdddf19`](https://github.com/finos/open-resource-broker/commit/fdddf1909c4b29f9a8928aba4e1d434371a942d1))

- **scheduler**: Declare output and native-name hooks on FieldMappingPort
  ([`9390603`](https://github.com/finos/open-resource-broker/commit/93906038aa3bc8f1f6a95ea9a686ab2c77185282))

- **scheduler**: Map azure, gcp, k8s fields to canonical machine names
  ([`728af64`](https://github.com/finos/open-resource-broker/commit/728af64e4dc6e36e7a1b40818b7bc29306d8a168))

- **sdk**: Accept provider and template filters on getProvisioningStats
  ([`e6643c7`](https://github.com/finos/open-resource-broker/commit/e6643c768f41d41d6bf7a4ad3c2875e6853ef331))

- **sdk**: Add getRequestCorrelation and getProvisioningStats to the five SDKs
  ([`586e7eb`](https://github.com/finos/open-resource-broker/commit/586e7eba6c82ea92a23bbdc28662bf1ca387bb92))

- **server**: Elect the request reconciler leader through a Kubernetes Lease
  ([`992b249`](https://github.com/finos/open-resource-broker/commit/992b249b7af2934068c4f4018114f876a604bb42))

- **server**: Run the Kubernetes provider's startup reconciler and orphan GC only on the elected
  leader, and retry stale writes
  ([`f729e63`](https://github.com/finos/open-resource-broker/commit/f729e63f1325db8984570d0575f4c432b63a5058))

- **storage**: Add a persisted event log for request and machine lifecycle events
  ([`f2b5bd6`](https://github.com/finos/open-resource-broker/commit/f2b5bd6c27c96271f1932137d5e90c4fd6fbf2bc))

- **storage**: Add backup, restore, wipe and compact commands
  ([`d752f51`](https://github.com/finos/open-resource-broker/commit/d752f5143ebc96541ff0f5900c3e0d9321c5b9e0))

- **templates**: Judge rows that name no provider by their API or the file they sit in
  ([`6acdd1f`](https://github.com/finos/open-resource-broker/commit/6acdd1ff1ffc7b586ff9cf3d70fac34ebf407086))

- **templates**: Skip AWS, Azure and GCP templates that break provider rules at load
  ([`97fbab7`](https://github.com/finos/open-resource-broker/commit/97fbab7c9cabc9128f834850d65edba227078d9a))

- **templates**: Skip k8s and OCI templates that break provider rules at load
  ([`ff23625`](https://github.com/finos/open-resource-broker/commit/ff2362531ba1e06a1c63c20ebf965db814b97c14))

- **ui**: History lists in the drawers and resizable, reorderable list columns
  ([`63630bc`](https://github.com/finos/open-resource-broker/commit/63630bc01f1259ddbb8441878f6f8e5de4cba77e))

- **ui**: Per-user dashboard identity from the login session
  ([`18ed1d5`](https://github.com/finos/open-resource-broker/commit/18ed1d50fdbab7bf47eeb81f68d23831687f8588))


## v1.11.0 (2026-11-27)

### Bug Fixes

- Apply k8s_legacy exception handlers on every call ([`b35836b`](https://github.com/finos/open-resource-broker/commit/b35836b127983d430a291625bd90b7a43f3123ff))

- Release what a deadline outcome left of a request with no machine ids ([`1105320`](https://github.com/finos/open-resource-broker/commit/110532051017781be726a7f4d05a1d8a20bd8f0f))

- **api**: Keep request values out of admin init log messages ([`a6d6657`](https://github.com/finos/open-resource-broker/commit/a6d665743b68cc2b734addca165cbf0f086a268f))

- **api**: Omit provider configuration from the provider list ([`3107bcd`](https://github.com/finos/open-resource-broker/commit/3107bcdd706a8c0f0dcb7a81e40833ef0c1be6ba))

- **api**: Reject unknown option names on the admin init endpoint ([`df75bd5`](https://github.com/finos/open-resource-broker/commit/df75bd511ef24cbfdcd7df54c6555045867a554b))

- **api**: Return fixed messages from admin init errors ([`19562ef`](https://github.com/finos/open-resource-broker/commit/19562ef9685b2ddfffb31a1bdc44eac6e82b41df))

- **api**: Return only per-check status from /readyz to anonymous callers ([`74a4ca1`](https://github.com/finos/open-resource-broker/commit/74a4ca18d9c9b450e30191a692ba9d7e20090e75))

- **application**: Fail the group when a failed termination reports every machine as terminated ([`7d11370`](https://github.com/finos/open-resource-broker/commit/7d113703718bec53ab671b8ec2cff4ead5ac584d))

- **aws**: Define allocation-strategy and price-type defaults once ([`8761308`](https://github.com/finos/open-resource-broker/commit/87613088c8b851cc5a4a481b0c26812a6757abb2))

- **aws**: Honour handler capabilities set without the legacy flags ([`35a9eb9`](https://github.com/finos/open-resource-broker/commit/35a9eb91e3953df129bcc0c592f179f83a8cf6aa))

- **aws**: Read every describe_instances page when finding RunInstances machines ([`e6331c9`](https://github.com/finos/open-resource-broker/commit/e6331c97bb0f4c00d4b3feff9d339c7315048fa2))

- **aws**: Remove the override launch template version when fleet or ASG creation fails ([`30a8f9a`](https://github.com/finos/open-resource-broker/commit/30a8f9a4e2eee161cb6a8040328556e633b532ab))

- **aws**: Surface describe_instances failures when finding RunInstances machines ([`ad746bd`](https://github.com/finos/open-resource-broker/commit/ad746bd05c0897aacd57cb74a666132d7ad120e1))

- **azure**: Keep an explicit max_machines when a default max_number is also present ([`59f0181`](https://github.com/finos/open-resource-broker/commit/59f01810ee0fdc3a2fe24ab74f2122da9624b1cf))

- **bootstrap**: Fail startup when an in-tree service module cannot be imported ([`c7eedc0`](https://github.com/finos/open-resource-broker/commit/c7eedc0269c696bf859cf4e22836787263c47ee2))

- **cli**: Log temp file cleanup failures in the update cache writer ([`51673ff`](https://github.com/finos/open-resource-broker/commit/51673ffcda85366028b77c6152f780602711c298))

- **cli**: Record a pending update lookup before starting it ([`f29f5d4`](https://github.com/finos/open-resource-broker/commit/f29f5d48c0323f77cc8691bf0e36b5890bc39f7f))

- **cli**: Report an unbuildable container once and resolve the template console on use ([`84102ab`](https://github.com/finos/open-resource-broker/commit/84102ab08026cbde9b6809ebe2f8b6bebcc3f694))

- **cli**: Run the update lookup in the background and tighten its input handling ([`92ed22a`](https://github.com/finos/open-resource-broker/commit/92ed22ab3c5ae950fce68173b101adb42720abf1))

- **config**: Warn when get_typed falls back for an unregistered provider ([`08e60cb`](https://github.com/finos/open-resource-broker/commit/08e60cbeea16d28eeb150cd275968b77ff299376))

- **health**: Report disk usage for the health directory instead of the root filesystem ([`62890e0`](https://github.com/finos/open-resource-broker/commit/62890e038dab54fb92e086f0541f375563c98282))

- **hostfactory**: Apply the input transformations once per template ([`350bebd`](https://github.com/finos/open-resource-broker/commit/350bebd6084f209f0ec2463adf1f9130e669afaf))

- **hostfactory**: Keep the image id in the shared machine shape ([`9d4c36f`](https://github.com/finos/open-resource-broker/commit/9d4c36fdec1c92d4adae2954ed225b26b18b9c3c))

- **hostfactory**: Remove the templateWizard scripts that call a missing command ([`9f84051`](https://github.com/finos/open-resource-broker/commit/9f840518ed6d1bff25a982980301164f2b2d30f8))

- **k8s**: Do not close out a return whose pods could not be listed ([`df82f59`](https://github.com/finos/open-resource-broker/commit/df82f59716376fe5f59dcee10b69daa981f358ae))

- **k8s**: Do not retry returns that failed only on an invalid stored namespace ([`537cf88`](https://github.com/finos/open-resource-broker/commit/537cf88de5bcd02ced4e51b393219a346fbf2768))

- **k8s**: Drain outstanding deletions on cleanup before cancelling ([`3546d91`](https://github.com/finos/open-resource-broker/commit/3546d91d4dd68ff8e449b647640f6c1cfe008c5a))

- **k8s**: Fail a return that stays unreadable past return_unreadable_timeout_seconds ([`4d104b0`](https://github.com/finos/open-resource-broker/commit/4d104b0c98f9da469faa14843b23126f3d6f7240))

- **k8s**: Ignore a controller's own name when releasing machines ([`cb749d3`](https://github.com/finos/open-resource-broker/commit/cb749d39a5106bd9e096774898403c1f942447ef))

- **k8s**: Keep strong references to background deletion and stop tasks ([`9bbb5d9`](https://github.com/finos/open-resource-broker/commit/9bbb5d9b8b3fd599e4da4f74ea0d517cd915fd9c))

- **k8s**: Read return status by origin request and namespace ([`21cd243`](https://github.com/finos/open-resource-broker/commit/21cd243e0d2438d03a512f1833b9296b93943309))

- **k8s**: Record only pods as machines for controller workloads ([`1e06085`](https://github.com/finos/open-resource-broker/commit/1e060850b51fe19774760caa7a9872f68c8a41f8))

- **k8s**: Release returned machines in their own namespace ([`babb740`](https://github.com/finos/open-resource-broker/commit/babb7400e48dbad3913f02e5b89ec770ebac7f9b))

- **k8s**: Suppress logger faults in the task done-callback with contextlib ([`6ad29ec`](https://github.com/finos/open-resource-broker/commit/6ad29eca3ac97bcd5990603c49b2b3e017cbc30a))

- **k8s**: Validate stored namespaces before using them in API calls ([`1f1c112`](https://github.com/finos/open-resource-broker/commit/1f1c112155d958149364fab97eafff5fb6dd8177))

- **k8s_legacy**: End handled exceptions with an explicit SystemExit ([`0e5e8c9`](https://github.com/finos/open-resource-broker/commit/0e5e8c964bad683a1cb7edb9dfa8c3d4a881280d))

- **k8s_legacy**: Return the wrapped function's value from handle_exceptions ([`d2c33c5`](https://github.com/finos/open-resource-broker/commit/d2c33c51f167780a281e0dc3ed5a4ace36489bb9))

- **providers**: Give template validation adapters the validate contract ([`b7f6dd3`](https://github.com/finos/open-resource-broker/commit/b7f6dd300b2689056e4b031feaa35964607820b5))

- **providers**: Map HostFactory rows to internal field names before provider validation ([`b6afdec`](https://github.com/finos/open-resource-broker/commit/b6afdeca25c55e12aa3540fe0f129b7d5f1748a9))

- **providers**: Pass provider config when creating a template validator ([`f8cc63d`](https://github.com/finos/open-resource-broker/commit/f8cc63de48e93194133c7ad942bb594682ab64c5))

- **providers**: Validate Azure and GCP templates with provider configuration ([`1b2042a`](https://github.com/finos/open-resource-broker/commit/1b2042a8a4f280bb8fc7f6eb3f0c62e84858da8a))

- **release**: Build historical packages in a separate worktree ([`0280649`](https://github.com/finos/open-resource-broker/commit/0280649041df04be8a3dfba83a2b039d6c1ae33c))

- **request**: Keep provider placement data on machines created from provisioning results ([`96e9012`](https://github.com/finos/open-resource-broker/commit/96e9012795054f50640d7a9907c1ae4ecd17f966))

- **request**: Keep the terminal state of a machine that is returned after it ended ([`7d0d1a7`](https://github.com/finos/open-resource-broker/commit/7d0d1a7f8e60aef4a481ba2ccc46e5a5d2d09473))

- **request**: Raise validation errors for empty or non-positive request inputs ([`4c6204e`](https://github.com/finos/open-resource-broker/commit/4c6204e922221b00cc4d9c05bcf8b01865e3380b))

- **requests**: Apply the status filter when listing return requests ([`6b3498d`](https://github.com/finos/open-resource-broker/commit/6b3498d3d52ddc30a1494650c8ef63c8c4b68f4e))

- **requests**: Reject range bounds that overflow when converted to UTC ([`a1d674d`](https://github.com/finos/open-resource-broker/commit/a1d674d1bf1fe25790ed48c283487a9317f2158c))

- **sdk**: Clear template cache on configuration and provider commands ([`433902f`](https://github.com/finos/open-resource-broker/commit/433902fdfc733224bc1e19b9298ea2cbc59cd504))

- **sdk**: Repair Java execute call site and C# test imports and listener disposal ([`f3bab7a`](https://github.com/finos/open-resource-broker/commit/f3bab7a866e31321295dacd6a7fbf9a852001b1e))

- **sdk-csharp**: Narrow error-body parse handling and dispose JSON documents ([`6ad5201`](https://github.com/finos/open-resource-broker/commit/6ad52017562f79b67fea7bd58b5caa648a84ba61))

- **sdk-java**: Reject malformed HTTP responses without retrying and tidy unused code ([`1351d78`](https://github.com/finos/open-resource-broker/commit/1351d788d56a4414f15ce25f116d789e438d53da))

- **storage**: Raise StorageError when a storage read fails ([`68e45aa`](https://github.com/finos/open-resource-broker/commit/68e45aa8a428a164559e2719d61121802e46b494))

- **storage**: Reject unsupported find_by_criteria operators on every backend ([`be63c8b`](https://github.com/finos/open-resource-broker/commit/be63c8b89164b5c07b9a0aec39292ea8dc04bec8))

- **templates**: Give untyped templates the provider type of the instance they resolve against ([`ef6663e`](https://github.com/finos/open-resource-broker/commit/ef6663e70213bdfd2a25ca6d725d52af92635dc9))

- **templates**: Keep the override provider's templates when loading with a provider override ([`a2dcbf0`](https://github.com/finos/open-resource-broker/commit/a2dcbf0b24206b5baf22a828a11c5696744d5946))

### Build System

- Install uv and build tools from the hash-locked requirements in the k8s-legacy dev venv script ([`67f1ac1`](https://github.com/finos/open-resource-broker/commit/67f1ac1a81d530b784073ded0082eed93a382907))

- Install uv from the hash-locked requirements in the dev install script and pin glob ([`e5cd654`](https://github.com/finos/open-resource-broker/commit/e5cd654e45f9be2482868e5f23d4c1b2014b075e))

### Chores

- Bump the csharp-minor-patch group with 3 updates ([`8269e70`](https://github.com/finos/open-resource-broker/commit/8269e70fe29628c125bec26fc0bea85a493f5cc7))

- **deps**: Bump @aws-sdk/credential-providers ([`065cb66`](https://github.com/finos/open-resource-broker/commit/065cb666b64c8e703a3f0c29e78788f155a0fffa))

- **deps**: Bump @aws-sdk/credential-providers ([`7391d1f`](https://github.com/finos/open-resource-broker/commit/7391d1f0800210dffb1798c0b884ab2dd9aa4bd4))

- **deps**: Bump boto3 in /tests/e2e/microvm/worker ([`466d37b`](https://github.com/finos/open-resource-broker/commit/466d37bdf02ef1ae48cf59e1c879cb3fa6f741d3))

- **deps**: Bump boto3 in /tests/e2e/microvm/worker ([`0204c00`](https://github.com/finos/open-resource-broker/commit/0204c007e473d6318cdb01dd9a1496e89698b2d3))

- **deps**: Bump boto3 in /tests/e2e/microvm/worker ([`d2ed4f5`](https://github.com/finos/open-resource-broker/commit/d2ed4f5b0d0a80129736d7e4c331cd6c0287dfc3))

- **deps**: Bump the java-minor-patch group in /sdk/java with 3 updates ([`b72ef0a`](https://github.com/finos/open-resource-broker/commit/b72ef0ab3bdbc57935056fe58c41595a50c6748e))

- **deps**: Bump the java-minor-patch group in /sdk/java with 3 updates ([`9895340`](https://github.com/finos/open-resource-broker/commit/98953407bc2171cde6dcd97fdd543941017cb0a0))

- **deps**: Bump the java-minor-patch group in /sdk/java with 4 updates ([`1366f3e`](https://github.com/finos/open-resource-broker/commit/1366f3e7394a9c9177bb01a307ae7674670ac802))

- **deps**: Bump the kotlin-minor-patch group ([`433a3dc`](https://github.com/finos/open-resource-broker/commit/433a3dca450d91a017696d190c49036eb7eb95f4))

- **deps**: Bump the kotlin-minor-patch group ([`dcbcfb7`](https://github.com/finos/open-resource-broker/commit/dcbcfb77639d4af7e718da1adc936df6d83f7dd3))

- **deps**: Bump the kotlin-minor-patch group ([`a16624c`](https://github.com/finos/open-resource-broker/commit/a16624c303f297a56be464878a9eecc21cfb0a1d))

- **deps**: Bump the python-minor-patch group with 7 updates ([`7d3e579`](https://github.com/finos/open-resource-broker/commit/7d3e5795a93fc6f00f8c256381e4186ca25735e0))

- **deps**: Bump the python-minor-patch group with 9 updates ([`ad0e47f`](https://github.com/finos/open-resource-broker/commit/ad0e47fb4f05f480f95239c88e6d244b0e8d072a))

- **deps**: Bump the python-minor-patch group with 9 updates ([`bdc751c`](https://github.com/finos/open-resource-broker/commit/bdc751c2689a1dce8c967aee741f35ee4cead355))

- **deps**: Bump the typescript-minor-patch group ([`ee2a054`](https://github.com/finos/open-resource-broker/commit/ee2a054af35f3cc64a2895dd8641275b19c6409d))

- **deps-dev**: Bump cyclonedx-bom from 7.6.0 to 8.0.1 ([`07841f1`](https://github.com/finos/open-resource-broker/commit/07841f1f2e28d27f668af5ecfb6caefcacd732b0))

- **deps-dev**: Bump types-python-dateutil ([`3db103c`](https://github.com/finos/open-resource-broker/commit/3db103c6848746c8567790ff2d5e6f122bafaade))

- **deps-dev**: Bump types-python-dateutil ([`d8760b4`](https://github.com/finos/open-resource-broker/commit/d8760b4fd924508522039a4c990c3cb36c913870))

- **deps-dev**: Bump types-pyyaml ([`68c4c35`](https://github.com/finos/open-resource-broker/commit/68c4c35c072b5ae7a7b10fe98ce32b7b8692e6a0))

- **deps-dev**: Bump types-pyyaml ([`e9af1e6`](https://github.com/finos/open-resource-broker/commit/e9af1e64422837ce8759dbf910ba84a3a57307c4))

- **security**: Add a time-boxed Trivy exception for a second unfixed openssl QUIC issue ([`e458ba0`](https://github.com/finos/open-resource-broker/commit/e458ba0996b10948d78e9136cf1eda84c0ea625b))

- **security**: Add a time-boxed Trivy exception for an unfixed openssl QUIC issue ([`500ee6a`](https://github.com/finos/open-resource-broker/commit/500ee6a6970f6352038e1f63ac848f89339cba6e))

- **security**: Ignore the remaining open OpenSSL, glibc and libstdc++ CVEs with no fixed trixie version ([`ed77f4c`](https://github.com/finos/open-resource-broker/commit/ed77f4cc78c68d5734c78cbc9d143309cda6afbc))

- **security**: Ignore two OpenSSL QUIC CVEs that have no fixed Debian trixie version ([`988ad4f`](https://github.com/finos/open-resource-broker/commit/988ad4fdb524f2e73c24f745f391a380961d6ff3))

- **security**: Remove Trivy exceptions for vulnerabilities fixed in Debian trixie ([`38a0b07`](https://github.com/finos/open-resource-broker/commit/38a0b072a457b08f3571ac297c66c3676e2a4588))

### Code Style

- Sort imports in the list-requests orchestrator and drop an unused import ([`111670c`](https://github.com/finos/open-resource-broker/commit/111670ca99668068a8698407d98ff6f5ccb31f8f))

### Continuous Integration

- Add custom quality check job and OpenAPI export hook ([`90df662`](https://github.com/finos/open-resource-broker/commit/90df66243baf00d4b4b32a0d2c2945583c017719))

- Enforce file sizes against a per-file baseline ([`fbdcb06`](https://github.com/finos/open-resource-broker/commit/fbdcb066c01dfeb81c5795c96edddc0893c8cbfc))

- Let Dependabot refresh hashed tool locks and the semgrep lock ([`b9843b7`](https://github.com/finos/open-resource-broker/commit/b9843b7a07f1736d98a88df447d3e4e617872ae1))

- Name the right baseline command per violation and clean new files ([`afe8be7`](https://github.com/finos/open-resource-broker/commit/afe8be71718f2e96a4f729f721cf9870126403f3))

- Scope the SPA dependency cache key to the reflex version ([`c83d3ce`](https://github.com/finos/open-resource-broker/commit/c83d3ce57dc06e177de1107f6c621bdd1bdc190b))

- Use the reflex version in the semantic-release SPA cache key ([`81877fd`](https://github.com/finos/open-resource-broker/commit/81877fd3400fa8f3d679a0da828cee9fc3044dcb))

- **deps**: Bump actions/setup-go ([`a0258f0`](https://github.com/finos/open-resource-broker/commit/a0258f0e2919f40121d7f3a19a7941c376cc306e))

- **deps**: Bump semgrep from 1.183.0 to 1.185.0 in /dev-tools/ci/semgrep ([`3c29135`](https://github.com/finos/open-resource-broker/commit/3c291359327287e07fa5422f5e05c603d2fc5190))

- **deps**: Bump the github-actions-minor-patch group with 13 updates ([`f365f3b`](https://github.com/finos/open-resource-broker/commit/f365f3b3d2f1467ef72380583bf2978f8a354889))

- **deps**: Bump the github-actions-minor-patch group with 4 updates ([`0543651`](https://github.com/finos/open-resource-broker/commit/0543651d3e04a89567a54966bb9da0fa2b40aae7))

- **sdk**: Check the C# lock for drift instead of restoring in locked mode ([`8ab63ff`](https://github.com/finos/open-resource-broker/commit/8ab63ff3e08b1e3f55b5b54488c04cb5e2e61a9d))

- **security**: Allow EPL-2.0 and recognise Maven license names ([`8e5f97a`](https://github.com/finos/open-resource-broker/commit/8e5f97a04d67168b5882799ffe6cd5aba19c7948))

- **security**: Bound XML parse time and tighten the host check ([`8b96560`](https://github.com/finos/open-resource-broker/commit/8b96560a7f3a1dcd11366874464dc4a60a15a2f1))

- **security**: Check runtime licenses of the Java, Kotlin and C# SDKs ([`c32cd67`](https://github.com/finos/open-resource-broker/commit/c32cd67f602181ae2553f6fdef08c3a36eace464))

- **security**: Parse SDK registry XML with defusedxml ([`81417bb`](https://github.com/finos/open-resource-broker/commit/81417bbcaeeca0a3d2c509f326fcd1f0b59bdf69))

- **security**: Restrict redirects and XML in the SDK license check ([`db00775`](https://github.com/finos/open-resource-broker/commit/db00775f6163b9d0fdad3169f75e0e6930b0eb26))

### Documentation

- Add a guide to writing a scheduler strategy ([`bf08148`](https://github.com/finos/open-resource-broker/commit/bf08148bab47617e061d2acd78daf59d12395d78))

- Correct extension-point signatures in the provider authoring guide ([`c136322`](https://github.com/finos/open-resource-broker/commit/c13632210d8035063a4f02492adef77f59496835))

- Describe provider list fields and how to see full provider configuration ([`eb9deeb`](https://github.com/finos/open-resource-broker/commit/eb9deeb2dfe2c2cf678e47d8b2c59ad353a02313))

- Document per-call response formats, getReturnRequests and the HostFactory output ([`ca49687`](https://github.com/finos/open-resource-broker/commit/ca49687bfdafdbd2eb12afd5b504e036c6897f37))

- Document the CLI update notice, its setting and privacy impact ([`608ba9f`](https://github.com/finos/open-resource-broker/commit/608ba9f6f600dd66c6018e5f2c18601d11f6fd40))

- Document the request list start and end time filter ([`281d5da`](https://github.com/finos/open-resource-broker/commit/281d5dae7813cec365fc257a3686a9a7404d1fa1))

- Fix provider list examples, record accepted selection decisions, tighten doc tests ([`5486127`](https://github.com/finos/open-resource-broker/commit/54861278f71b99719efeee581c776e5f41131746))

- Make the provider strategy guide provider-neutral and fix Azure and GCP guides ([`1fbc1b3`](https://github.com/finos/open-resource-broker/commit/1fbc1b3a03f844101a981691ce49fae1fccf0879))

- Record decisions on provider selection, fallback and pricing ([`83c2cd8`](https://github.com/finos/open-resource-broker/commit/83c2cd86eb4a1d5a5549e0b1435d8c74538e8639))

- State the provider conformance requirements and keep them in step with the suites ([`4793053`](https://github.com/finos/open-resource-broker/commit/4793053629f12aa58c40610fc4327b3323a40b85))

- **api**: Refresh the OpenAPI descriptions of the cleanup and purge endpoints ([`b534719`](https://github.com/finos/open-resource-broker/commit/b5347196b4fc37e122cd00ad64e53b0ebd7ddb79))

- **api**: State that the provider list does not return config ([`f326668`](https://github.com/finos/open-resource-broker/commit/f3266688f706854543e32d5f7c0ad111cfab537b))

- **k8s**: Describe the machines of a controller request ([`70a6bdb`](https://github.com/finos/open-resource-broker/commit/70a6bdb49fc0f42b7c60d44ee3b850c53ba8b382))

- **mcp**: Describe get_provider_config as a configuration summary ([`39baa22`](https://github.com/finos/open-resource-broker/commit/39baa22e687243d5706dbfd28ccf5c645014b1ae))

- **sdk**: Add start_time and end_time to the list-requests OpenAPI spec ([`8291b82`](https://github.com/finos/open-resource-broker/commit/8291b823f1dc306b730536e0bbc8d9668290b24d))

- **sdk**: Add the template on-demand strategy and fallback fields to the OpenAPI spec ([`e85438f`](https://github.com/finos/open-resource-broker/commit/e85438f5f717435e04d5361a031ccd69dfa3ee1f))

- **sdk**: Format the caching example with ruff ([`6919d47`](https://github.com/finos/open-resource-broker/commit/6919d4768bbdc3435e77913fb9469a2fc7c292fb))

- **storage**: Document criteria operators per backend ([`3627e4b`](https://github.com/finos/open-resource-broker/commit/3627e4b2ac50d55bf90c7be6a56a80ac32ad04ae))

### Features

- **admin**: Warn when request history is pruned while the Kubernetes orphan GC deletes pods ([`9830c65`](https://github.com/finos/open-resource-broker/commit/9830c656edbc00c96e89ec60387f1b45d8836f4f))

- **api**: Describe the HostFactory request status format in the OpenAPI spec ([`1bd88ea`](https://github.com/finos/open-resource-broker/commit/1bd88eab25e957435889ba6191d4d52f92978fa8))

- **api**: Initialise ORB with a verified provider configuration over REST ([`55f2270`](https://github.com/finos/open-resource-broker/commit/55f227013d62db42c6869b716170f079ae2864fb))

- **api**: Let any caller pick the response format per call ([`e44ad8e`](https://github.com/finos/open-resource-broker/commit/e44ad8e0b4f175fd6f9642b3cd86c27e2a16e362))

- **api**: List providers through the shared operation and formatter ([`4526998`](https://github.com/finos/open-resource-broker/commit/4526998ac4f89c178d6fbc3264e396058bc97502))

- **aws**: Opt-in on-demand fallback for RunInstances spot launches ([`37a4c3b`](https://github.com/finos/open-resource-broker/commit/37a4c3bde4747d0e2c7f8237fe4cfa90d40f6e21))

- **aws**: Ship attribute-based instance selection example templates ([`2e01609`](https://github.com/finos/open-resource-broker/commit/2e01609a6d73fe57711d47c8d9fb392cd5fa0077))

- **aws**: Tag Auto Scaling groups and launch templates with orb:resource-id ([`662f5b6`](https://github.com/finos/open-resource-broker/commit/662f5b62ed71b7117a05e086afae760a119521d8))

- **cli**: Opt-in update-availability notice ([`6a91c8f`](https://github.com/finos/open-resource-broker/commit/6a91c8f491bff19ae661287ec21c20147ed884ac))

- **config**: Add cli.update_check setting, off by default ([`1f4a8f7`](https://github.com/finos/open-resource-broker/commit/1f4a8f717a0cbb8f3aa0fb348dec130487116713))

- **hostfactory**: Align HostFactory output with the documented format ([`978db08`](https://github.com/finos/open-resource-broker/commit/978db08833b06d72dc9f3993e500631a98ec072d))

- **hostfactory**: Report machines the provider reclaimed from getReturnRequests ([`5abd427`](https://github.com/finos/open-resource-broker/commit/5abd427a8b0bee82a01a8c25ac44e19a34879a66))

- **k8s**: Add a custom_objects_api accessor to K8sClient ([`0c4625b`](https://github.com/finos/open-resource-broker/commit/0c4625bd13c98eca2c31c80436bc00654f314d3d))

- **k8s**: Add hooks for Kubernetes-based provider types ([`a0130b6`](https://github.com/finos/open-resource-broker/commit/a0130b6429ab6b26699510f49e3731ecd69255a2))

- **k8s**: Add return_unreadable_timeout_seconds to the provider config ([`ee89114`](https://github.com/finos/open-resource-broker/commit/ee891144111f860bbc31d6b7575fc3f409f23ec1))

- **k8s**: Record the machines a failed unreadable return could not confirm ([`a9fa5dc`](https://github.com/finos/open-resource-broker/commit/a9fa5dcfe2206e852555801bc4006288a9d3db38))

- **requests**: Expose the deadline and partial-since timestamps on request status ([`60e36a5`](https://github.com/finos/open-resource-broker/commit/60e36a54f3414a3b0c26867299a287738412a784))

- **requests**: Filter the request list by creation time range ([`a2f0857`](https://github.com/finos/open-resource-broker/commit/a2f0857ce8598af39f818a51864c6e3ec0193a76))

- **sdk**: Add opt-in template listing cache and clear_cache ([`d897188`](https://github.com/finos/open-resource-broker/commit/d89718819cded03e5a2cf2df9c9cc6b67cd8a7eb))

- **sdk**: Name the response format on every call and reject a mismatched answer ([`4944988`](https://github.com/finos/open-resource-broker/commit/4944988343f9141ac63c43380809fc93a2708395))

- **sdk/csharp**: Add startTime and endTime to ListRequestsAsync ([`a81f17a`](https://github.com/finos/open-resource-broker/commit/a81f17a64a7552a90569f885a8452fc5e8816fa4))

- **sdk/go**: Add start and end time options to ListRequests ([`9d4b3f9`](https://github.com/finos/open-resource-broker/commit/9d4b3f9927884b9f2ca167438aa88d1594cb28c6))

- **sdk/java**: Add startTime and endTime to ListRequestsParams ([`f0ab823`](https://github.com/finos/open-resource-broker/commit/f0ab823c1d0bc3867b46269717b367f62aac3058))

- **sdk/kotlin**: Add startTime and endTime to ListRequestsParams ([`a4ebc8d`](https://github.com/finos/open-resource-broker/commit/a4ebc8d3786db872ce4170255ed0dd942caa0fe5))

- **sdk/typescript**: Add start_time and end_time to listRequests ([`b0092fd`](https://github.com/finos/open-resource-broker/commit/b0092fd3269e9ec63b0747c157ce091cb442ff1e))

### Refactoring

- Clear CodeQL and code-quality findings in Python, TypeScript and Go sources ([`3c1942a`](https://github.com/finos/open-resource-broker/commit/3c1942aad4c44522e4cdf7a5b13305e3f7d16a29))

- Remove the stub validate handler and dead AWS provider code ([`ba14026`](https://github.com/finos/open-resource-broker/commit/ba140269c8d43a3f88f4df12ba276b70a67062ad))

- Remove unused domain decorators, StrategyUnitOfWork and duplicate machine query ([`5fa819d`](https://github.com/finos/open-resource-broker/commit/5fa819df1ba6e95ce5bbdc7643539dca192c3ce5))

- **api**: Remove the unused request scheduler dependency ([`cc278e8`](https://github.com/finos/open-resource-broker/commit/cc278e851e6f7a8c6f627ad046cc1492493ab8e6))

- **application**: Name the machine list handler SyncAndListMachinesHandler ([`3134eb5`](https://github.com/finos/open-resource-broker/commit/3134eb57d1ef54b55734da9a5e7283c26122091e))

- **application**: Remove the unused BatchingPolicy value object ([`7c74021`](https://github.com/finos/open-resource-broker/commit/7c740210cd51ce9d909f0cd5d56b63d01c5f2ccb))

- **application**: Route admin and template handler logging through LoggingPort ([`e6620e4`](https://github.com/finos/open-resource-broker/commit/e6620e4903c6effee7aa5245a456d5f6460b4fa2))

- **aws**: Read IAM and Cognito auth settings through the typed AuthConfig ([`0a89c01`](https://github.com/finos/open-resource-broker/commit/0a89c018078582dd7418b3f44eff4e3dd20d832a))

- **aws**: Read launch template overrides directly from the AWSTemplate ([`0de600d`](https://github.com/finos/open-resource-broker/commit/0de600d61020761fa4c7b935556ef625a5f54768))

- **aws**: Read provider_api, provider_config and region_name as attributes ([`7b3051e`](https://github.com/finos/open-resource-broker/commit/7b3051ed1d6ae83a414b586b8784a4218c2aacb3))

- **aws**: Read request and template fields directly in the handlers ([`c56e2fa`](https://github.com/finos/open-resource-broker/commit/c56e2fae2e3d4c38d8084477eed3d4a6bdeb1ae0))

- **aws**: Stop mixing the context helpers into fleet and ASG handlers ([`bc80e1d`](https://github.com/finos/open-resource-broker/commit/bc80e1da4e9a0b78bc63424a9a2348e5e6b13cef))

- **cli**: Resolve handler classes through bind at dispatch time ([`597d00c`](https://github.com/finos/open-resource-broker/commit/597d00cf3f49bf2b1fa00c6767b26f76db9f4523))

- **domain**: Drive template deprecation warnings from one alias table ([`5dd5e82`](https://github.com/finos/open-resource-broker/commit/5dd5e822c839e6c7cee2fdba45510321eef35978))

- **init**: Build the non-interactive init configuration from plain values ([`aa3b817`](https://github.com/finos/open-resource-broker/commit/aa3b817b911476167a8a93fc0037d1daba0c82fa))

- **interface**: Inject config, scheduler and storage handler collaborators ([`c47b6a4`](https://github.com/finos/open-resource-broker/commit/c47b6a4f0674e183c20c26c773d9762bcf111ca1))

- **interface**: Inject machine handler collaborators through constructors ([`602209d`](https://github.com/finos/open-resource-broker/commit/602209d0c2c6fa687deb7662628915a653371fc5))

- **interface**: Inject request handler collaborators through constructors ([`a4ee3f2`](https://github.com/finos/open-resource-broker/commit/a4ee3f239468ad74242f5fe4ed956d8fbd4be67a))

- **interface**: Inject template handler collaborators through constructors ([`3900e54`](https://github.com/finos/open-resource-broker/commit/3900e54d70ac9433816a99e47e4ad2bb83ab41a1))

- **ports**: Remove the unreferenced MetricsPort protocol ([`1722336`](https://github.com/finos/open-resource-broker/commit/1722336b7a44eda533eaaf39fd19d8a4b36281e4))

- **templates**: Give each resolved provider type a single assignment ([`f436c05`](https://github.com/finos/open-resource-broker/commit/f436c0565eb05cc4ce0d6e258462a3327db9c061))

### Testing

- Drop sys.path edits from provider tests ([`7f8495a`](https://github.com/finos/open-resource-broker/commit/7f8495aed524531adff85ebd5ce6131104448e94))

- Drop sys.path edits from remaining tests ([`caa7cb8`](https://github.com/finos/open-resource-broker/commit/caa7cb832c90f0dd8c14bab0fec860800b3d9083))

- Guard the single default sites and check every interface reports them ([`bfe6ca8`](https://github.com/finos/open-resource-broker/commit/bfe6ca80aad0cdeb98616a103dc0e90f2a461711))

- Let the HostFactory status schema accept an empty private IP address ([`a64b67b`](https://github.com/finos/open-resource-broker/commit/a64b67bec49956af7f13a726ea156e1597dcf22f))

- Put src on the pytest pythonpath ([`764ab96`](https://github.com/finos/open-resource-broker/commit/764ab965f5028e6f2a0e9abba94a549840ddc897))

- Read provider code with ast when checking provider docs ([`33a6ccf`](https://github.com/finos/open-resource-broker/commit/33a6ccf58495334dd423e07803a8028f7d2053fe))

- Skip extractor tests below Python 3.11 and return explicitly on baseline errors ([`ee7c490`](https://github.com/finos/open-resource-broker/commit/ee7c490b129e6233bfc045e47136b044d52cd922))

- **ami-cache**: Advance a manual clock instead of sleeping through the TTL ([`2d7f927`](https://github.com/finos/open-resource-broker/commit/2d7f927192ccff7d0714f1eec982940c5fc2f1c7))

- **api**: Run the critical-path router tests in the unit suite ([`562b1ef`](https://github.com/finos/open-resource-broker/commit/562b1ef532b861cf811e8c26c57c8fa322707880))

- **architecture**: Lower the AWS getattr ceiling after the auth cleanup ([`c0db171`](https://github.com/finos/open-resource-broker/commit/c0db171f4b79794f82c59ecf2b75851192b95a1b))

- **architecture**: Lower the AWS getattr ceiling after the handler cleanup ([`5b0b071`](https://github.com/finos/open-resource-broker/commit/5b0b07144c9a7f408a5562614ce5dc7622eb5b5b))

- **architecture**: Ratchet reasonless suppressions and interface service-locator use ([`e8d9e95`](https://github.com/finos/open-resource-broker/commit/e8d9e954261386fb95aad4311e3b65015876e0f4))

- **architecture**: Replace the domain pydantic count with a reviewed convention ([`fef8124`](https://github.com/finos/open-resource-broker/commit/fef8124da74a7d366f181e624d774fba124f2be5))

- **architecture**: Tighten ratchet baselines and detectors ([`31fdef1`](https://github.com/finos/open-resource-broker/commit/31fdef1212fdda3bed5edfc509a696739da5c112))

- **architecture**: Tighten the AWS getattr ceiling to the measured count ([`cac194c`](https://github.com/finos/open-resource-broker/commit/cac194cecd8c197fa114fd9ce54cf79bef30c149))

- **auth**: Build back-dated tokens instead of sleeping in the expiry tests ([`e18cdc2`](https://github.com/finos/open-resource-broker/commit/e18cdc292f7bd2e7d59a4c72bfc01fc0ff2212bd))

- **aws**: Assert ABIS examples keep their requirements through round trips ([`e0668e6`](https://github.com/finos/open-resource-broker/commit/e0668e62502624a9fe3ee35aafda39bad9c02e66))

- **aws**: Cover default optional template and request fields with real objects ([`19356b1`](https://github.com/finos/open-resource-broker/commit/19356b111b421a74940ea7b437308c1d05810dd4))

- **aws**: Cover launch template version overrides for monitoring, disk size, type and iops ([`95e5876`](https://github.com/finos/open-resource-broker/commit/95e587682275e65eeafb5bc0414eb4f8f15afd44))

- **aws**: Cover the unknown-reservation swallow on the cancel lookup ([`29f60d3`](https://github.com/finos/open-resource-broker/commit/29f60d3f7183f409f37f6b5432bb290c8f1301bb))

- **aws**: Keep the ABIS example tests above the module entry point ([`08b8391`](https://github.com/finos/open-resource-broker/commit/08b83914a350ecb8cb412a984cf51eff58508f8c))

- **aws**: Stop the deadline release tests racing a background release ([`30866a9`](https://github.com/finos/open-resource-broker/commit/30866a92edba294acaa343e2b5fb4222a6a8d61d))

- **cli**: Pin handler wiring, registry parity and dispatch failure handling ([`8cedf06`](https://github.com/finos/open-resource-broker/commit/8cedf06bc4b58f203da0478aa6d0a82ccc41ffe2))

- **config**: Register AWSProviderConfig explicitly in multi-provider config tests ([`920a6df`](https://github.com/finos/open-resource-broker/commit/920a6dfca65afc18d1a806da0c11893adc2f6957))

- **k8s**: Await scheduled pod deletion instead of sleeping a fixed 10 ms ([`01a8d1b`](https://github.com/finos/open-resource-broker/commit/01a8d1b47433babe731663eaba2d01b91616605d))

- **k8s**: Cover a machine reported once in the pending ids of an unreadable return ([`d5d9117`](https://github.com/finos/open-resource-broker/commit/d5d9117e7a4b08fedbacd3949bdd4775792ce0c5))

- **k8s**: Cover a provider type built on the Kubernetes hooks ([`9c0d1e5`](https://github.com/finos/open-resource-broker/commit/9c0d1e5cd925aaa1001f99fd20d086bb698c43b1))

- **k8s**: Cover an unreadable return through the real status sync ([`701b78b`](https://github.com/finos/open-resource-broker/commit/701b78b4b8d44419eb28eceb27009c612e8af358))

- **k8s**: Cover CLI, SDK and MCP delivery for every workload kind ([`61108bb`](https://github.com/finos/open-resource-broker/commit/61108bb8e6cc07faf6966916e525f31d18fea4b1))

- **k8s**: Cover drain on a closed loop and on a blocked owning loop ([`56b9352`](https://github.com/finos/open-resource-broker/commit/56b9352b48dc2f4e8da60b6d813ab83507afa952))

- **k8s**: Expect an empty Deployment to be deleted at its deadline ([`91f11da`](https://github.com/finos/open-resource-broker/commit/91f11dafdab2514e2c141ed72935a6ba40bc8649))

- **k8s**: Expect untyped templates to take the instance's provider type ([`61064a4`](https://github.com/finos/open-resource-broker/commit/61064a4ea5758d9887dd2d4f68cf273a32257cdb))

- **k8s**: Tighten the custom-resource provider fixture ([`97e1b18`](https://github.com/finos/open-resource-broker/commit/97e1b181c3285138bf631cec48d542b666b229f9))

- **k8s**: Validate HostFactory output of every workload kind against the plugin schemas ([`9dd63ea`](https://github.com/finos/open-resource-broker/commit/9dd63ea3a970c61423e28facdcd60659c8ff5df0))

- **k8s_legacy**: Drop the issue reference from the module docstring ([`93438a9`](https://github.com/finos/open-resource-broker/commit/93438a980b184109f5e08b47e6a31f669c4f6eb0))

- **providers**: Record which providers create no template validator ([`b47ffca`](https://github.com/finos/open-resource-broker/commit/b47ffca268c4096166bab2d033d7199ba5651b5f))

- **request**: Read stored machine placement data back through the request query ([`67593fd`](https://github.com/finos/open-resource-broker/commit/67593fdae30ae8ca434f1357ce8db0d4d464b55f))

- **requests**: Cover the creation-time range on REST, CLI, MCP and the Python SDK ([`d99a7c3`](https://github.com/finos/open-resource-broker/commit/d99a7c34289d3d3bf599d0e6420514fd29266abb))

- **sdk**: Cover template cache invalidation wiring and command ordering ([`d4bb314`](https://github.com/finos/open-resource-broker/commit/d4bb314001cb3beca89c92e2e5e2e48540dd81b3))

- **sdk/csharp**: Keep the range test off the generated response type ([`b65b902`](https://github.com/finos/open-resource-broker/commit/b65b9025aebd32497f872e42730ab73630bad728))

- **sdk/csharp**: Reference the generated models from the unit tests instead of reflecting ([`6f5a4a9`](https://github.com/finos/open-resource-broker/commit/6f5a4a9cac38611d1e6a00fda9d4833a2b2f7b0c))

- **sdk/csharp**: Use a disposed socket listener and import the retry config in the range test ([`544f6d4`](https://github.com/finos/open-resource-broker/commit/544f6d4766d84d2eb524eb4cdb01b6157acb83fb))

- **storage**: Serve the DynamoDB endpoint one request at a time in the cross-process test ([`1c89758`](https://github.com/finos/open-resource-broker/commit/1c89758b46d38385601cee07419b9ed4ac38c80a))

---

**Detailed Changes**: [v1.10.0...v1.11.0](https://github.com/finos/open-resource-broker/compare/v1.10.0...v1.11.0)

## v1.10.0 (2026-11-09)

### Bug Fixes

- Accept the Z UTC designator in metrics date ranges on Python 3.10 ([`46a3bbb`](https://github.com/finos/open-resource-broker/commit/46a3bbbc9a714e064f8fabc2a9c6bb448f23690f))

- Avoid a cyclic import in the entrypoint and drop an unnecessary lambda ([`d0151ed`](https://github.com/finos/open-resource-broker/commit/d0151ed4ce5e8a2da94e2f7d0864260451fa2603))

- Avoid runtime APIs that Python 3.10 lacks ([`ebd14cd`](https://github.com/finos/open-resource-broker/commit/ebd14cd0581b2c108d724753fe7c50384fd908ac))

- Avoid unbounded recursion for provider names starting with a hyphen ([`80be83f`](https://github.com/finos/open-resource-broker/commit/80be83fc0f6afd1a14e0448ca13723ac89368406))

- Defer optional azure transport import ([`57e9c3d`](https://github.com/finos/open-resource-broker/commit/57e9c3d42d55fb1d01b25606be1d99b46de30973))

- Keep container runtime state in writable directories ([`d36527b`](https://github.com/finos/open-resource-broker/commit/d36527b4c17b9356f8a9153af3250e07cf002063))

- Keep release inputs portable and certificates current ([`119983e`](https://github.com/finos/open-resource-broker/commit/119983ecedb89de38ae0358d6b23a75d91c1e4fe))

- Limit container spec inputs to JSON and YAML ([`e010f5e`](https://github.com/finos/open-resource-broker/commit/e010f5ea56f21a04b17947e30dcda99b4e9163dd))

- Reject trailing newline in identifier and format validators ([`e883aae`](https://github.com/finos/open-resource-broker/commit/e883aae147ffe540cf79fd749b07862905a94ee0))

- Remove unbound-variable and dead-code patterns flagged by static analysis ([`c867ce7`](https://github.com/finos/open-resource-broker/commit/c867ce77ca60e82888d230de375a9b68107bb42b))

- Send oci launch retry token through signed request ([`cca6e9d`](https://github.com/finos/open-resource-broker/commit/cca6e9dbe558229474ea0c4f89951054aaca3ba0))

- **api**: Accept a Z UTC suffix in the event stream since parameter on Python 3.10 ([`7767d1f`](https://github.com/finos/open-resource-broker/commit/7767d1f3b69687f80e90b09357eaba3192636fae))

- **api**: Carry the specific message and machine ids in the shared 409 body ([`97ba631`](https://github.com/finos/open-resource-broker/commit/97ba63140fc7db120cc45a380b01c0e3ab9d6356))

- **api**: Distinguish complete, error and timeout on the request status stream ([`bd3fe84`](https://github.com/finos/open-resource-broker/commit/bd3fe84bbb2a89c0bb5eabe15a5ae348a0c13664))

- **api**: Let route errors reach the exception handlers past the auth middleware ([`3550db0`](https://github.com/finos/open-resource-broker/commit/3550db0880b8bf36c0a61a6198b9bd75b466fea9))

- **api**: Match public probe paths relative to the app mount point ([`484a12a`](https://github.com/finos/open-resource-broker/commit/484a12a3aa823677a131618fa62afc9455179d75))

- **api**: Report provider template rejection as a client error, add REST error contract suite ([`03d897b`](https://github.com/finos/open-resource-broker/commit/03d897b22b6c1834afa3dfbd80417907a1290373))

- **api**: Report unconfirmed terminations as 409 outside the confirm route ([`4719cb7`](https://github.com/finos/open-resource-broker/commit/4719cb703e07cfa8bb51b88ce579ca9fdc5e844d))

- **api**: Return an error when the provider configuration cannot be read ([`89e31a8`](https://github.com/finos/open-resource-broker/commit/89e31a8a76a3c745bb1cec76abbb9a87c702663b))

- **api**: Return only the overall status from /health to anonymous callers ([`090aa89`](https://github.com/finos/open-resource-broker/commit/090aa8971c0b7c1fb5ce8c90e721620cdfb6a9dc))

- **api**: Send a caller-safe reason with rejected templates and keep the CLI drain test current ([`00a580b`](https://github.com/finos/open-resource-broker/commit/00a580b38a341b4a92b39f0d0e122ddeae11314a))

- **aurora**: Resolve the connection from configuration on every storage path ([`6233316`](https://github.com/finos/open-resource-broker/commit/6233316434a1121085d5a079c616b7597b6baff5))

- **aws**: Carry the VPC id from the machine adapter through to machine output ([`afe2439`](https://github.com/finos/open-resource-broker/commit/afe2439ff0fdd987dfa75aa774e8388d72d8739b))

- **aws**: Classify RunInstances teardown separately from launch failure ([`8b2296b`](https://github.com/finos/open-resource-broker/commit/8b2296b1426f921064fcdf543d6d4b4a526978a4))

- **aws**: From_aws_format passes plain tag and strategy values ([`e8148b2`](https://github.com/finos/open-resource-broker/commit/e8148b2320751c26a053cc21693422deff0ed3ec))

- **aws**: Guard terminate against wrong-region and just-launched instances ([`71bf2f0`](https://github.com/finos/open-resource-broker/commit/71bf2f0a278b540434e163a1dccf9854931e2276))

- **aws**: JSON-encode user-supplied strings in the fleet, ASG and launch template specs ([`262ee7f`](https://github.com/finos/open-resource-broker/commit/262ee7f9e7fdc88caaaf3a87a926ae040b3c9abb))

- **aws**: JSON-encode user-supplied strings in the RunInstances spec ([`cdbb17c`](https://github.com/finos/open-resource-broker/commit/cdbb17ca91c32184ad75ff58e60d70eb158412a5))

- **aws**: Keep a maintain fleet when instances outside the returned set are still running ([`165bf83`](https://github.com/finos/open-resource-broker/commit/165bf831e05816cd1c8fa5a3472624cd05184fc1))

- **aws**: Keep RunInstances requests in progress until the machines are running ([`6b27008`](https://github.com/finos/open-resource-broker/commit/6b2700833c575e07323944799aa83675e258f70c))

- **aws**: Keep the launch template until the last instance of a request is gone ([`6acb5cf`](https://github.com/finos/open-resource-broker/commit/6acb5cff8bc19b63aa64a17ba4cff1350c6af649))

- **aws**: Keep unreturned instances when part of an instant fleet is returned ([`7f38823`](https://github.com/finos/open-resource-broker/commit/7f38823472895a61698ff1512c9ed2e5efaf2b21))

- **aws**: Log unexpected handler errors when describing resource instances ([`8d8a3a9`](https://github.com/finos/open-resource-broker/commit/8d8a3a9b778e2d4854689a000bd335013b25a100))

- **aws**: Make creating calls idempotent under retry and route launch template calls through the executor ([`d37328d`](https://github.com/finos/open-resource-broker/commit/d37328da7bf1255ee4e2f2902e237219a90c923b))

- **aws**: Never report cancel or delete success while resources may survive ([`747f3fd`](https://github.com/finos/open-resource-broker/commit/747f3fd68cca4c6ade8c0235be11fce09c20ec2c))

- **aws**: Only delete launch templates whose name matches the request ([`ee8cae6`](https://github.com/finos/open-resource-broker/commit/ee8cae6333eba87bca168e371c27380202b21f11))

- **aws**: Only sweep ORB-generated launch templates and validate exec parameters ([`4568b98`](https://github.com/finos/open-resource-broker/commit/4568b98e509be4f5c193ac537a6126eab1eda68b))

- **aws**: Raise StorageError from DynamoDB find_by_criteria on scan or filter failure ([`0a8fe88`](https://github.com/finos/open-resource-broker/commit/0a8fe88cd436193b914c976dfc8ec18fa28014f0))

- **aws**: Raise when the request adapter reports a failed termination ([`48660dc`](https://github.com/finos/open-resource-broker/commit/48660dc7591f63c9e09f255986823a6e8efc056d))

- **aws**: Remove the launch template version added for a RunInstances call that AWS rejected ([`deda0df`](https://github.com/finos/open-resource-broker/commit/deda0dfdbe6a650641a7ddecaa859d6eb9008765))

- **aws**: Render spot market options in the default RunInstances spec ([`576e2a3`](https://github.com/finos/open-resource-broker/commit/576e2a3fdb1ffa747b429d14c7a74a0ea197326e))

- **aws**: Require running instances before an ASG request is fulfilled ([`9080b2e`](https://github.com/finos/open-resource-broker/commit/9080b2eec7232d857b7fc5c4625ac094b6acdd00))

- **aws**: Retry transient failures of instance start, stop, status and terminate calls ([`6bcfed8`](https://github.com/finos/open-resource-broker/commit/6bcfed8fb291360f33ff4acf3dc7855f9b845da6))

- **aws**: Run instance termination off the event loop and drop the region guard ([`0ce10c4`](https://github.com/finos/open-resource-broker/commit/0ce10c47d98959f72873f5c1abd65515c3fec9c8))

- **aws**: Serialise fleet returns so concurrent capacity reductions are not lost ([`adfe9e6`](https://github.com/finos/open-resource-broker/commit/adfe9e66405cd521eaa0ef4c58f5bbca89cc3a57))

- **aws**: Stop maintain fleets terminating an extra instance when capacity is reduced on return ([`cd31529`](https://github.com/finos/open-resource-broker/commit/cd315290cd6f28d91f04be0599021ab64dd947dd))

- **aws**: Sweep launch templates by exact generated name when no resource prefix is set ([`5811ad4`](https://github.com/finos/open-resource-broker/commit/5811ad467226864dd8ccdb21a48edf699b176b83))

- **aws**: Terminate the instances a launch returned when its request is cancelled during creation ([`c04f302`](https://github.com/finos/open-resource-broker/commit/c04f302566593a500c7b04334e081373dc41b42d))

- **aws**: Treat purged instance IDs as absent in status queries ([`5e3089a`](https://github.com/finos/open-resource-broker/commit/5e3089abd69d36ab2b1898cfa780a9aa8d5c120d))

- **aws**: Treat terminate of an unknown instance id as already terminated ([`1dbe462`](https://github.com/finos/open-resource-broker/commit/1dbe46285e348caaabe11a0ee7b2662be66c2d0c))

- **aws**: Use the documented noTermination value when reducing a Spot Fleet ([`5b48b52`](https://github.com/finos/open-resource-broker/commit/5b48b5261236aef6b0cc62194bc1ff2a8305d036))

- **aws**: Wait for just-launched instances to be visible before aborting a RunInstances launch ([`f451be3`](https://github.com/finos/open-resource-broker/commit/f451be3318aea47c25fd7ba2a6b890b9ae65adee))

- **azure**: Name the azure extra when httpx is missing for spot scoring ([`89cd910`](https://github.com/finos/open-resource-broker/commit/89cd910de5e934373737708a2002ebe1c2a7d033))

- **azure**: Omit only missing VMs and scale sets from status results ([`5286cc8`](https://github.com/finos/open-resource-broker/commit/5286cc8c1659fcead076ce79e52d984c6d7afff6))

- **cancel**: Do not mark a request cancelled when its machines may still run ([`5681455`](https://github.com/finos/open-resource-broker/commit/56814554df54d64047dac67af65741647b573d8a))

- **cancel**: Report an unknown request as not found instead of a failed cancel ([`c5d8044`](https://github.com/finos/open-resource-broker/commit/c5d8044083e46e6dd20df81b968cbb21741b677a))

- **ci**: Keep manifests referenced by tagged container images ([`22b245c`](https://github.com/finos/open-resource-broker/commit/22b245cbc933186a14e5bc656f655e488ce7cfa5))

- **ci**: Parse folded allow-ghsas and look up exceptions by package ecosystem ([`e6917ea`](https://github.com/finos/open-resource-broker/commit/e6917eac84495f9182961c7d2fb84b87444bd7f6))

- **ci**: Publish main and dev container tags, keep pythonX.Y tags release-only ([`b3255ef`](https://github.com/finos/open-resource-broker/commit/b3255ef8013fee0315c5692d995cc6ae58dc6efc))

- **ci**: Recognise every lower-bound form in requires-python specifiers ([`26c66d0`](https://github.com/finos/open-resource-broker/commit/26c66d0c36a6637ab1bc78aaf1664c4baf9bdfff))

- **ci**: Refresh an expired registry token once and fail the run when a delete fails ([`25e0d33`](https://github.com/finos/open-resource-broker/commit/25e0d3348f83c0fbb9193890d9514fb38d4fb79d))

- **ci**: Use an HTTPS-only opener for registry reads in the keep-set script ([`f9c99e1`](https://github.com/finos/open-resource-broker/commit/f9c99e1dbef4c352b7d1a8dde00467a484df9561))

- **cli**: Exit non-zero when a requested request ended in a problem state ([`16108d3`](https://github.com/finos/open-resource-broker/commit/16108d3b6c49ecdbf2e83dcfcb904307a0cdc8f4))

- **cli**: Satisfy type checking for lazily loaded strategies ([`97a09a7`](https://github.com/finos/open-resource-broker/commit/97a09a7b6acb6280c70479be05416e6c8a48079f))

- **cli**: System health checks the loaded config file and configured providers only ([`d308d07`](https://github.com/finos/open-resource-broker/commit/d308d07e8ebf42aa1d8b396550b8271a7a45a12d))

- **config**: Reject unexpanded environment placeholders in secret settings ([`0932321`](https://github.com/finos/open-resource-broker/commit/09323214937debb0348b137426feaf8242220af5))

- **deploy**: Manage the release namespace by default and grant RBAC where the provider works ([`015342b`](https://github.com/finos/open-resource-broker/commit/015342bba3e3e91fe9b6046a3ec864a8dcb47539))

- **deploy**: Require an explicit image tag in the Helm chart ([`5bd51e7`](https://github.com/finos/open-resource-broker/commit/5bd51e79ce5a6d838f6b10b8435ddf66bff5cdf3))

- **deprovisioning**: Reconcile provider-reported instance IDs with the request ([`5838f63`](https://github.com/finos/open-resource-broker/commit/5838f636c05b17f6a81eff5aaa057adb3686dbd8))

- **deprovisioning**: Treat unreported instance IDs as failed on partial termination ([`86e0244`](https://github.com/finos/open-resource-broker/commit/86e02449430cef1860ea488896effef65729b97c))

- **deps**: Upgrade oauthlib to 4.0.1 for CVE-2026-49272 ([`438eb07`](https://github.com/finos/open-resource-broker/commit/438eb071677c2e6059636e0d198b0aefd56ae5c5))

- **dynamodb**: Commit machine, request and template writes in one transaction ([`dc02f9c`](https://github.com/finos/open-resource-broker/commit/dc02f9ce26356c37795261be4f7b337395099dfb))

- **error**: Fall back to str() for safe detail values JSON cannot encode ([`e74cf70`](https://github.com/finos/open-resource-broker/commit/e74cf708dc73046fdb5f04e9c3c63cfe407c7dd4))

- **error**: Normalise exception context in wrappers and keep safe details serialisable ([`a2dd07e`](https://github.com/finos/open-resource-broker/commit/a2dd07e22ea188a170420bc4881d3cf42e8a2839))

- **events**: Deliver published domain events to the live event bus ([`106dc2c`](https://github.com/finos/open-resource-broker/commit/106dc2c8af0f00fc66c88aa7cb71bf0462a87c30))

- **events**: Publish domain events only after the unit of work commits ([`03451a4`](https://github.com/finos/open-resource-broker/commit/03451a4f069d4640dbab78d26f641f7844381f51))

- **events**: Register event handlers against real event types ([`37e78e6`](https://github.com/finos/open-resource-broker/commit/37e78e69eaa2eb2bf8db702db14076aa64e8c0dc))

- **gcp**: Report failed instance terminations as a failed result ([`c591a73`](https://github.com/finos/open-resource-broker/commit/c591a732797b18ae5d2be37edd8cd319fbedfc06))

- **health**: Bound the time and threads a hanging provider can cost ([`1eb9925`](https://github.com/finos/open-resource-broker/commit/1eb9925805fbcc47ac6ce9dbe7a6a982473c0300))

- **health**: Keep provider internals out of health responses ([`55b3496`](https://github.com/finos/open-resource-broker/commit/55b349646594699f98df5d0b79e97f77891d5abb))

- **health**: Leave system-exiting exceptions out of the probe thread wrappers ([`757d7fd`](https://github.com/finos/open-resource-broker/commit/757d7fdcc028939ebd4700fa44bfa0dac215dbef))

- **health**: Log the verified AWS identity at debug ([`d887636`](https://github.com/finos/open-resource-broker/commit/d8876361a770795448964da1a5157c5fa0faed0f))

- **health**: Use a unique disk probe file per run ([`2d83b6f`](https://github.com/finos/open-resource-broker/commit/2d83b6f2372c611eb08510de60810a318ca2775f))

- **json**: Accept a save based on a reload of the same unit of work's staged write ([`30ca2b5`](https://github.com/finos/open-resource-broker/commit/30ca2b57a8748f3a4a09a4bf76a153d54fd092d3))

- **json**: Read, change and write a record section under the file lock ([`9d8a069`](https://github.com/finos/open-resource-broker/commit/9d8a0695461d5c2ba0f3248faf7f7730a8e3619d))

- **k8s**: Keep exception text out of the health status ([`485ffe2`](https://github.com/finos/open-resource-broker/commit/485ffe2632bdb58fdd1f04b03e7fe41928a30fe1))

- **k8s**: Reconciler requires an instance id; document ownership and retention ([`84a69f1`](https://github.com/finos/open-resource-broker/commit/84a69f148294fa1d48b59fad91e6a151ca14c94e))

- **k8s**: Report partially failed pod deletes as a recoverable failure ([`16a4c2b`](https://github.com/finos/open-resource-broker/commit/16a4c2b96a547702bac6053f4caf2ae1157c9b52))

- **k8s**: Wire known request ids into the orphan GC and reconciler ([`a7d7a61`](https://github.com/finos/open-resource-broker/commit/a7d7a61665febb49f7faf46fe5a4608b20cac4ca))

- **k8s-legacy**: Back up an empty event database and close the backup connection ([`91bc55d`](https://github.com/finos/open-resource-broker/commit/91bc55dd48f13c59eba9746293001e265273fc32))

- **machines**: Adopt the image id reported by the provider on sync ([`080ff92`](https://github.com/finos/open-resource-broker/commit/080ff92a0c5768b69df5b307483033f12b58d35c))

- **machines**: Keep provider detail out of cleanup error messages ([`85b37f5`](https://github.com/finos/open-resource-broker/commit/85b37f5d3bf09600ed73904a0bcdb006294269cb))

- **metrics**: Release tracked requests on every terminal outcome ([`ee45be7`](https://github.com/finos/open-resource-broker/commit/ee45be72880d3b23175314c0f7fd9bda176914c2))

- **oci**: Isolate not-found machines in status polling and report region mismatch distinctly ([`f663045`](https://github.com/finos/open-resource-broker/commit/f663045a77dc3536bbe2ba913713cb496e6110a5))

- **oci**: Preserve unconfirmed returns and private launch metadata ([`d09503a`](https://github.com/finos/open-resource-broker/commit/d09503a32be415c11ead318c022a9529ebebb69f))

- **oci**: Report partial termination outcomes to orchestration ([`21b3bd0`](https://github.com/finos/open-resource-broker/commit/21b3bd05878850c3ee2adca62d83ea56ddfd0748))

- **oci**: Restrict launch realm suffix to known realms and harden provider naming ([`af32b08`](https://github.com/finos/open-resource-broker/commit/af32b08561474b3bf57281bc2d4178f6b421c7ae))

- **oci**: Treat instances missing from the search as unverified and document confirm-terminated error responses ([`19591aa`](https://github.com/finos/open-resource-broker/commit/19591aa869694f6edb35c82142df785dc2aa6151))

- **orchestration**: Back off wait-loop polling after the first 30 seconds ([`b623356`](https://github.com/finos/open-resource-broker/commit/b6233562e115c750eb5f91ed00fa5ba803b73a19))

- **orchestration**: Report the stored request status when not waiting ([`545d0d3`](https://github.com/finos/open-resource-broker/commit/545d0d3b617ef49e5e37c9965b7c336cc5162163))

- **packaging**: Include YAML specs and the sample user-data script in the sdist ([`3bf4782`](https://github.com/finos/open-resource-broker/commit/3bf47825638ea52ca7fcea2e26443b60a348941d))

- **packaging**: Ship runtime data files in the wheel and keep editable installs ([`3903aa1`](https://github.com/finos/open-resource-broker/commit/3903aa131f7dd25aa63f12452ba045bddb7bc0b0))

- **providers**: Accept ProviderInstanceConfig and ignore the type discriminator in config factories ([`959048a`](https://github.com/finos/open-resource-broker/commit/959048a00fac52a088c81ff25d25c33c87a53b45))

- **providers**: Declare the operations each strategy routes ([`6c7036f`](https://github.com/finos/open-resource-broker/commit/6c7036f22e1181617bf2e8fa312d803e9eda5f22))

- **providers**: Do not block the event loop while waiting to retry ([`c889872`](https://github.com/finos/open-resource-broker/commit/c88987266bfa99f4947bfffb37c4fe5570c50f3b))

- **providers**: Fail startup when a configured provider cannot load ([`77b86cb`](https://github.com/finos/open-resource-broker/commit/77b86cb7859e44c3071ed8cd63111dc7358ac16d))

- **providers**: Fail startup when a configured provider plugin cannot load ([`742fdcc`](https://github.com/finos/open-resource-broker/commit/742fdccbe325e6a8261048a1972866d41f9fab70))

- **providers**: Report a broken plugin once and keep built-ins of the same name ([`103bec0`](https://github.com/finos/open-resource-broker/commit/103bec0d9206f193889c61c7f3aa616e3cf0e4e5))

- **providers**: Report a missing optional provider extra in one line ([`33cc5e7`](https://github.com/finos/open-resource-broker/commit/33cc5e701f9bc055d7679186f4bcf8e5b034db68))

- **providers**: Report invalid provider config as a configuration error ([`54ca3a1`](https://github.com/finos/open-resource-broker/commit/54ca3a1c21147fc340ea1074b6ac335ee30a295b))

- **providers**: Report measured provider health instead of a fixed value ([`6057361`](https://github.com/finos/open-resource-broker/commit/6057361a20f32f34969db2db5c2a04244c15bb29))

- **providers**: Report only statuses the domain accepts ([`a10c6bb`](https://github.com/finos/open-resource-broker/commit/a10c6bb97fd9a02a5cb9e5390d42f7cb03270469))

- **providers**: Tolerate a missing provider SDK when reading the strategy class ([`d59e269`](https://github.com/finos/open-resource-broker/commit/d59e26923a14ae5706a32d925e0ed20164fc4d39))

- **providers,deprovisioning**: Align Azure/GCP registration hooks and surface partial termination (#522, #524) ([`55a18b3`](https://github.com/finos/open-resource-broker/commit/55a18b3c73ad4c0947f32d1dd33b7f471057b51b))

- **provisioning**: Abort resources created for a request that was cancelled during creation ([`ee23a0c`](https://github.com/finos/open-resource-broker/commit/ee23a0c679147bb9707db0099ea318565b52d8da))

- **release**: Keep the build tooling lock across the historical checkout ([`4cbe91b`](https://github.com/finos/open-resource-broker/commit/4cbe91b831e6d36cb7849a81f8757620450c1eee))

- **requests**: Check provisioning writes against the revision just read ([`9ac43e9`](https://github.com/finos/open-resource-broker/commit/9ac43e9538339238901faed52d28501a066288d1))

- **requests**: Collect the cancelled reconcile task's result without an empty handler ([`80d9bd5`](https://github.com/finos/open-resource-broker/commit/80d9bd58c113e2559c76a34d323aa5fed6404c42))

- **requests**: Decide the deadline outcome from machines actually running and mark releases owed ([`4a92e6c`](https://github.com/finos/open-resource-broker/commit/4a92e6cffe953f42ae11da2d978059e2ce0008ea))

- **requests**: Fail requests abandoned in PENDING before provisioning started ([`4f5e29c`](https://github.com/finos/open-resource-broker/commit/4f5e29c5147ae480a179cbfdbaade08106c68ee6))

- **requests**: Keep a release pending while a machine's status is unknown ([`29ce497`](https://github.com/finos/open-resource-broker/commit/29ce4970bac23f93728f3ca7bf626e7310ed0d5c))

- **requests**: Keep provider error text out of failed return-request messages ([`4400c08`](https://github.com/finos/open-resource-broker/commit/4400c080667c5fec4f843eb9b7da89839e44648b))

- **requests**: Keep provisioning results when a status sync writes the request ([`e9375b0`](https://github.com/finos/open-resource-broker/commit/e9375b0cff46f50715f1f9e5c6d54af0207e4bc1))

- **requests**: Keep the stored state when the provider describe fails ([`e7c5c8a`](https://github.com/finos/open-resource-broker/commit/e7c5c8a366f0c1936825093bcd1eefb358b0a236))

- **requests**: Only open a provider's reconcile circuit when it answers nothing ([`aaf086a`](https://github.com/finos/open-resource-broker/commit/aaf086abef647d7651f2758f6433a722ad082520))

- **requests**: Return machines that never started when a request reaches its deadline ([`158ca3b`](https://github.com/finos/open-resource-broker/commit/158ca3bb40cedbfec75d016741cd1907c3859930))

- **requests**: Still apply the deadline to requests the create flow has not recorded ([`6374f34`](https://github.com/finos/open-resource-broker/commit/6374f34fb9b58c615cf0ca68d8186b41a817205e))

- **requests**: Sync with the provider while waiting on a request ([`0e58549`](https://github.com/finos/open-resource-broker/commit/0e58549952b3f3674d49841407d194276f558421))

- **requests**: Treat an empty provider read as unknown when releasing machines ([`ff8d104`](https://github.com/finos/open-resource-broker/commit/ff8d10400d452bda431f9911999f6d1e38cf9950))

- **resilience**: Close the circuit when the half-open probe succeeds after its slot timed out ([`4741a18`](https://github.com/finos/open-resource-broker/commit/4741a18f000a8e3738a1e93e7667a91829da688a))

- **resilience**: Gate every attempt on the circuit breaker and admit a single half-open probe ([`2adb287`](https://github.com/finos/open-resource-broker/commit/2adb287548fe91a3f08607aad2016defa6fb2456))

- **sdk**: Keep reporting the caller's provider value while it is deprecated ([`ee13fa9`](https://github.com/finos/open-resource-broker/commit/ee13fa9b7bd5d6b774dc4ffacf41d8b76cdceb82))

- **sdk**: Parse request status stream payloads with machines ([`5740330`](https://github.com/finos/open-resource-broker/commit/574033056bf1eb5f202d96d647debcab1a82b9a4))

- **sdk**: Reject empty and invalid template override values ([`f1ec8bd`](https://github.com/finos/open-resource-broker/commit/f1ec8bda82ef7221644297952bb185657db4e031))

- **sdk**: Reject non-string price_type template overrides ([`14e6ff3`](https://github.com/finos/open-resource-broker/commit/14e6ff3628ef478d0eeb655ebb530b70e19a4569))

- **sdk**: Report server timeout and error on the request status stream ([`2e5b4b8`](https://github.com/finos/open-resource-broker/commit/2e5b4b8c58db68237e9d1acacd0597fbd632581f))

- **sdk**: Validate on-demand and priority machine type overrides too ([`70cbb6b`](https://github.com/finos/open-resource-broker/commit/70cbb6b423389bfe37246b3a0874ad36ed8f23f2))

- **sdk**: Validate template override entry shapes and values ([`c3229a5`](https://github.com/finos/open-resource-broker/commit/c3229a5bb2f79ef99e3d5a5b5e7fc19b22c20ae6))

- **security**: Drop zlib CVE exceptions now fixed in Debian trixie ([`1e319cd`](https://github.com/finos/open-resource-broker/commit/1e319cdc40761d6fcca5d53c26462a4c2d4c0507))

- **server**: Print connectable URLs and announce only after a successful start ([`85cb112`](https://github.com/finos/open-resource-broker/commit/85cb112e111f62a7833db242a3182f5e376e4536))

- **slurm**: Register node addresses after the resume request is fulfilled ([`21a192b`](https://github.com/finos/open-resource-broker/commit/21a192b3d133e973d0436441ff4971c034fd6fb0))

- **sql**: Detect concurrent writes with the version an aggregate was loaded at ([`072fc81`](https://github.com/finos/open-resource-broker/commit/072fc818828e3982b95351f0f5c8a3243b834b9c))

- **sql**: Escape percent signs in the database URL given to the migration config ([`df6054b`](https://github.com/finos/open-resource-broker/commit/df6054bff08285d793bb642d3f0c139c82a0c342))

- **sql**: Give an explicit PostgreSQL URL the same TLS as a configured one and check the schema once per database ([`2da09fb`](https://github.com/finos/open-resource-broker/commit/2da09fb1b9c9f9439e1046b2287592db5da167d5))

- **sql**: Keep the SQL password secret and connect to PostgreSQL through pg8000 ([`4b9f51a`](https://github.com/finos/open-resource-broker/commit/4b9f51a3fa117bedc46e4309b8bb97fd9cf34ac7))

- **sql**: Stamp an unversioned PostgreSQL database through SQLAlchemy, not psycopg2 ([`120acd4`](https://github.com/finos/open-resource-broker/commit/120acd4645b92d2183a1b1ca43161b628afa709d))

- **sql**: Store machine launch times as text ([`163c492`](https://github.com/finos/open-resource-broker/commit/163c4921c62a97f9f094e1653c7ed782edc6643a))

- **sql**: Suppress engine disposal errors in a forked child without a bare pass ([`f6dcfd1`](https://github.com/finos/open-resource-broker/commit/f6dcfd1ec6b0afb6fb321758b74e03c8e3665dab))

- **sql**: Update an existing request, machine or template instead of inserting it again ([`f2e842d`](https://github.com/finos/open-resource-broker/commit/f2e842d79bb6043daa00008aab31e7c22d585acb))

- **sql**: Use one configured database for all SQL storage ([`711631d`](https://github.com/finos/open-resource-broker/commit/711631dcf8fb0246fb085d7ad1f23ec78ae5103e))

- **sql**: Use the typed request, machine and template tables from every repository ([`9042b47`](https://github.com/finos/open-resource-broker/commit/9042b472063b3dd07b0bd664f34478452568ddeb))

- **storage**: Carry the detail of a storage error in its message ([`72e22da`](https://github.com/finos/open-resource-broker/commit/72e22dae807677bf9fdac56d6f9516ec3f06e965))

- **storage**: Create the SQLite parent directory before running migrations ([`ba77241`](https://github.com/finos/open-resource-broker/commit/ba772419ae4bd25399cf69b82b060ddb5f94b453))

- **storage**: Hold a lock on MySQL migrations and unify the lock helper ([`1bd327d`](https://github.com/finos/open-resource-broker/commit/1bd327d75a65921c8e0e963a75ffa14b249ef61d))

- **storage**: Keep machine_types when reading a serialized template ([`ba0c3ba`](https://github.com/finos/open-resource-broker/commit/ba0c3baa1c5d0a6aeb7a873ea81a8597022846cf))

- **storage**: Migrate the database of the active SQL or Aurora strategy ([`ee345a3`](https://github.com/finos/open-resource-broker/commit/ee345a301e4f227799c8747526b057f0c0064a10))

- **storage**: Raise on a corrupt JSON storage file instead of reading it as empty ([`3d1f56b`](https://github.com/finos/open-resource-broker/commit/3d1f56bcc9c413a0075a769acc8265ec773101c7))

- **storage**: Reject unknown columns in SQL criteria instead of selecting all rows ([`a721f71`](https://github.com/finos/open-resource-broker/commit/a721f712c6dabd459cf858c426e1ece8ed1ac149))

- **storage**: Release the transaction flag when a unit of work commit fails ([`a49c739`](https://github.com/finos/open-resource-broker/commit/a49c7394e7bb0f8b7c62299782312aecb29a7796))

- **storage**: Serialise concurrent SQL migrations and never fall back to the default database ([`ff0e7d7`](https://github.com/finos/open-resource-broker/commit/ff0e7d7a6b33a784daca56335c62525f41777ce1))

- **template**: Register b64encode in the spec renderer ([`25ce772`](https://github.com/finos/open-resource-broker/commit/25ce77291c51e379d1091e13f661ffc836e2884e))

- **templates**: Apply provider and global defaults when loading stored templates ([`b937913`](https://github.com/finos/open-resource-broker/commit/b9379138e0e8717204252bef17fedaf5d8b06ef3))

- **templates**: Do not cache template loads made with a provider override ([`3893ee7`](https://github.com/finos/open-resource-broker/commit/3893ee77ac57da21f8f3dd6cdc43dbceec5241e1))

- **templates**: One AWS allocation-strategy default for every load path ([`7525d54`](https://github.com/finos/open-resource-broker/commit/7525d54be3c79f94996a9b36c53f57474af350b3))

- **templates**: Read back stored on-demand and priority machine type pools ([`be89383`](https://github.com/finos/open-resource-broker/commit/be8938335f2218824d7b3b4f01571fdd727df77f))

- **templates**: Refresh reloads templates and returns them ([`0778c2c`](https://github.com/finos/open-resource-broker/commit/0778c2c57613231d4892afa8c5d299bc933be35d))

- **templates**: Report unreadable or invalid template files instead of an empty list ([`b4e9e96`](https://github.com/finos/open-resource-broker/commit/b4e9e964286026592336c6758d3237cd59e6fe1a))

- **ui**: Keep column definitions out of persisted Reflex state ([`a741459`](https://github.com/finos/open-resource-broker/commit/a7414596d3437c31e28339089febfd3892deb653))

### Build System

- Drop filelock from the runtime dependencies ([`8da3387`](https://github.com/finos/open-resource-broker/commit/8da33875310d04739ce695499f929d9c66e6b5d2))

- Drop uv from the runtime image and split filelock by Python version ([`1b45756`](https://github.com/finos/open-resource-broker/commit/1b45756ac32401130ad27c2753058ee221b95cdd))

- Install a pinned, checksum-verified bun in the UI build ([`306fbe5`](https://github.com/finos/open-resource-broker/commit/306fbe5953c8ff6ac922f79447cc32b979032aaa))

- Install container image tooling from hash-locked requirements ([`cafa39a`](https://github.com/finos/open-resource-broker/commit/cafa39ad513c26eb4db4da929d3da9c8edcb9f93))

- Install packaging and changelog tooling from hash-locked requirements ([`c8c95a8`](https://github.com/finos/open-resource-broker/commit/c8c95a853d09ba64d6486bb3df0a4ab33a35be24))

- Install the moto server with the test dependencies ([`e1320af`](https://github.com/finos/open-resource-broker/commit/e1320af99a2d31905331ef709c4f7582464f8007))

- Record the release version in the SPA bundle and check it against the backend ([`c96fe11`](https://github.com/finos/open-resource-broker/commit/c96fe116895d2b21f8b3740522708e9f46acbeff))

- Warn when another orb on PATH can shadow the project's ([`f5f7119`](https://github.com/finos/open-resource-broker/commit/f5f7119126fa6180143cff0b34fa29f75ae2a488))

- **container**: Refresh OS packages on every build and scan the published image weekly ([`da78a56`](https://github.com/finos/open-resource-broker/commit/da78a56ae7555ac1863463e56ed9009905efba5d))

- **deps**: Upgrade pyasn1 and follow-redirects for security advisories ([`0242e8a`](https://github.com/finos/open-resource-broker/commit/0242e8a07de1ec50d8b3cab9409f7d89c0136498))

- **sdk**: Commit the Gradle wrapper jars for the Java and Kotlin SDKs ([`3ad6da0`](https://github.com/finos/open-resource-broker/commit/3ad6da098ffc0e4c53e2454fa5f340e61123d241))

- **sdk**: Lock C# package dependencies and restore in locked mode in CI ([`c4e5be2`](https://github.com/finos/open-resource-broker/commit/c4e5be211b1b716afe56c7bd413b7ec9fb913b00))

- **sdk**: Lock Java and Kotlin dependencies with strict Gradle dependency locking ([`20f4b41`](https://github.com/finos/open-resource-broker/commit/20f4b411927770a4a3a1a8f61318da5258c17d02))

- **sdk**: Override minimatch to the patched release in the TypeScript SDK ([`73fd28d`](https://github.com/finos/open-resource-broker/commit/73fd28d375b4bb024a416c2614492de6481e0671))

- **sdk**: Publish Maven artifacts under the org.finos.open-resource-broker group ([`e6baa38`](https://github.com/finos/open-resource-broker/commit/e6baa386ec3b662451966189c7c733c9c4f21ebc))

- **sdk**: Type-check the TypeScript SDK in the drift target ([`3e6bdfc`](https://github.com/finos/open-resource-broker/commit/3e6bdfcaac8bebb3e7d4c8c1d6af9984fae384a3))

- **tests**: Drop the removed provider services directory from the shared provider test paths ([`c8e0465`](https://github.com/finos/open-resource-broker/commit/c8e04650486ec006700d8d202241306982d448f5))

### Chores

- Bump the csharp-minor-patch group with 1 update ([`f0246f2`](https://github.com/finos/open-resource-broker/commit/f0246f2f0e775296b5910c88609191d489ff7491))

- Resolve Semgrep and Hadolint findings in container and CI scripts ([`9d52b70`](https://github.com/finos/open-resource-broker/commit/9d52b701c03093d02fb8ecaf1800ec049fdd185b))

- **codeowners**: Use the contributors team instead of an individual ([`7009568`](https://github.com/finos/open-resource-broker/commit/7009568b7feaff2826e7557b9b79e93a028b4cbf))

- **deps**: Bump @aws-sdk/credential-providers ([`c95d16e`](https://github.com/finos/open-resource-broker/commit/c95d16ee7df84a9a976e73bf27016d8bcd5209dc))

- **deps**: Bump @aws-sdk/credential-providers ([`31e73e8`](https://github.com/finos/open-resource-broker/commit/31e73e84d2be2809dafb16b28a0edf154c8847e9))

- **deps**: Bump AWS SDK for Java/Kotlin, undici and credential-providers in the TypeScript SDK ([`1fc6e29`](https://github.com/finos/open-resource-broker/commit/1fc6e298a2671f6cb7891d100dc7744ae903c1b4))

- **deps**: Bump AWS SDK, gson and AWSSDK.Core in the Java, Kotlin and C# SDKs ([`3f8f9e7`](https://github.com/finos/open-resource-broker/commit/3f8f9e772af6dc07b09c075a69fac7a20dd23e98))

- **deps**: Bump azure-mgmt-compute from 38.4.0 to 39.0.0 ([`abaef4a`](https://github.com/finos/open-resource-broker/commit/abaef4a159a468ce2d79a40677fecac61add9424))

- **deps**: Bump azure-mgmt-network from 31.0.1 to 33.1.0 ([`be7fd46`](https://github.com/finos/open-resource-broker/commit/be7fd46b5457b06b508ea7a96dc1cd6be10d5f62))

- **deps**: Bump msgpack ([`b2cf4ea`](https://github.com/finos/open-resource-broker/commit/b2cf4eab180ec3b7c1007fcbec8c6871dff4a1a3))

- **deps**: Bump org.openapitools:jackson-databind-nullable ([`ea14902`](https://github.com/finos/open-resource-broker/commit/ea149029a698f344b51a51e905b41c97014d6417))

- **deps**: Bump the java-minor-patch group across 1 directory with 2 updates ([`df8bbea`](https://github.com/finos/open-resource-broker/commit/df8bbea37841a65373edb62402d11ce99d765fca))

- **deps**: Bump the java-minor-patch group in /sdk/java with 2 updates ([`7e3c40b`](https://github.com/finos/open-resource-broker/commit/7e3c40bcef4aa275e0db7ccfc2e59f9cb18096ce))

- **deps**: Bump the kotlin-minor-patch group ([`8f8e943`](https://github.com/finos/open-resource-broker/commit/8f8e943b17edb15e3564c82835f95bd63a182f37))

- **deps**: Bump the kotlin-minor-patch group across 1 directory with 2 updates ([`f281fa8`](https://github.com/finos/open-resource-broker/commit/f281fa8048caf05f6f7820ae3c5030f51f64b671))

- **deps**: Bump the python-minor-patch group across 1 directory with 18 updates ([`0821009`](https://github.com/finos/open-resource-broker/commit/0821009faa8e9ba6ed1430dff1e57b2c0eff8ed8))

- **deps**: Bump the python-minor-patch group across 1 directory with 5 updates ([`e324810`](https://github.com/finos/open-resource-broker/commit/e3248100a14dba617d9bd1fa73dd86ab35c90e4e))

- **deps**: Bump the python-minor-patch group across 1 directory with 8 updates ([`6cf1be9`](https://github.com/finos/open-resource-broker/commit/6cf1be92c0d7a45efec34d0f4534278cdc7dc78c))

- **deps**: Bump the typescript-minor-patch group ([`a65c8c6`](https://github.com/finos/open-resource-broker/commit/a65c8c6a100ae6ceab24b1a0bf43fb22faa2c9c4))

- **deps-dev**: Bump opentelemetry-exporter-prometheus ([`95fa36b`](https://github.com/finos/open-resource-broker/commit/95fa36b6399c65c0ae2ce700df955b993acdf6ea))

- **deps-dev**: Bump pytest-asyncio from 1.4.1 to 1.4.1.post1 ([`d19346e`](https://github.com/finos/open-resource-broker/commit/d19346ea5325b98291c39dd503377e846183caac))

- **deps-dev**: Bump types-python-dateutil ([`b98272d`](https://github.com/finos/open-resource-broker/commit/b98272dbb1efbbb02f0b4a09e77cd1c2992b5314))

- **deps-dev**: Bump types-python-dateutil ([`6a8f360`](https://github.com/finos/open-resource-broker/commit/6a8f360f9fed6193c0cacab15bed7370fe562e09))

- **deps-dev**: Bump types-pyyaml ([`734e392`](https://github.com/finos/open-resource-broker/commit/734e392959f031f77005ca1582f9854049742328))

- **sdk**: Add confirm-terminated to the language SDKs ([`5d26b6e`](https://github.com/finos/open-resource-broker/commit/5d26b6eaa464550225214e19c0993589d23b1eb9))

### Continuous Integration

- Add a composite action that builds the release wheel ([`6b53532`](https://github.com/finos/open-resource-broker/commit/6b535326b9aca108b849009ab319bdefa2189123))

- Add make target to remove fixed security exceptions ([`df90eda`](https://github.com/finos/open-resource-broker/commit/df90edabaf29403d22a597d76c72a3a0bf7522ae))

- Add scheduled fuzz workflow ([`e92131a`](https://github.com/finos/open-resource-broker/commit/e92131a0b9b0f32710ffba504f1f4ed6475dcf75))

- Build container images on pull requests only when Trivy suppressions change ([`ab21a97`](https://github.com/finos/open-resource-broker/commit/ab21a979d86b6e2b8be96de7ed202faa89501c2a))

- Cover new hash-locked requirements in the lock script and Dependabot ([`6bcfa7a`](https://github.com/finos/open-resource-broker/commit/6bcfa7ac8b94c1117de1c0a7c10171071a88ad4a))

- Drop inherited secrets from the Python 3.10 unit job ([`db30644`](https://github.com/finos/open-resource-broker/commit/db306441f96018e063eced2c0c1f5b4141b8da5f))

- Exercise orb init end to end in package testing ([`65aa921`](https://github.com/finos/open-resource-broker/commit/65aa9217452ba2a22d75f6f8e88d295d51b8adae))

- Gate publishing on the release smoke ([`52e347c`](https://github.com/finos/open-resource-broker/commit/52e347c56a76aaea95ac35eb87b6a0ccddeea383))

- Gate the published image scan on main and release ignore entries ([`2d9ab85`](https://github.com/finos/open-resource-broker/commit/2d9ab85270108cf84b26859a56071d07b2b9d204))

- Install security and lint tools from hash-locked requirements ([`97a4505`](https://github.com/finos/open-resource-broker/commit/97a45057f9454d77f43e331008910e7801dedb95))

- Install workflow tooling from hash-locked requirements and exact versions ([`53e25a4`](https://github.com/finos/open-resource-broker/commit/53e25a4631bfd704b95cb0760722af8d774eff9e))

- Load every UI page in a browser nightly ([`60ac316`](https://github.com/finos/open-resource-broker/commit/60ac316b0de7efd7d6fe85c4ae53093e48a8cb0e))

- Lock semgrep 1.183.0 with patched mcp and opentelemetry releases ([`8825328`](https://github.com/finos/open-resource-broker/commit/8825328bbc2617da3601189d06ea5376e48137f4))

- Make Semgrep, Trivy and Hadolint scans blocking and run secret scanning on schedule ([`bc2b9b6`](https://github.com/finos/open-resource-broker/commit/bc2b9b62996ab342ecefd079223b990d6e555257))

- Make the container build Dockerfile lint blocking ([`ed2200e`](https://github.com/finos/open-resource-broker/commit/ed2200e9eb3a41208e4becdd1efa2fa70badaa59))

- Rebuild and scan container images when Trivy suppressions change ([`53c8f44`](https://github.com/finos/open-resource-broker/commit/53c8f44aaf9aa1c296a5ed99c879df23abcfa7c1))

- Run CodeQL analysis on merge_group ([`20241ca`](https://github.com/finos/open-resource-broker/commit/20241ca69d171a1b6ba1d4ac4a40c64b02624ac8))

- Run dependency scans when SDK lock files change ([`ee06dc5`](https://github.com/finos/open-resource-broker/commit/ee06dc522e11d571a9bb093ab82dc8a4725c696b))

- Run required workflows on the merge_group event ([`0682dff`](https://github.com/finos/open-resource-broker/commit/0682dff544799383cb4d0792a60f5f43a0d7c57e))

- Run the contract tests in the test-groups matrix ([`6b03d56`](https://github.com/finos/open-resource-broker/commit/6b03d56f8c42645ab25ea19d97b1b389302309e3))

- Run the cross-provider suites under tests/providers in the unit leg ([`45ad7b8`](https://github.com/finos/open-resource-broker/commit/45ad7b89d7e526132ebe6ddbd7fff169b9402841))

- Run the lifecycle invariant suite as an informational step ([`f24ba83`](https://github.com/finos/open-resource-broker/commit/f24ba83a6f202af84319b4fc34cdd2b4dc03e644))

- Run the unit suite on Python 3.10 for every pull request ([`46403dc`](https://github.com/finos/open-resource-broker/commit/46403dcc8bd58afef3d175fec017b87e1208ef5a))

- Run unit tests on push when Trivy suppressions change ([`d4bd175`](https://github.com/finos/open-resource-broker/commit/d4bd17548bcd1783f7fb0cced79422ee48c5f65d))

- Scope Trivy ignores per package and limit SARIF severities ([`84daf9a`](https://github.com/finos/open-resource-broker/commit/84daf9a920df490a07ecc07a51c6cb7a08b5ad0e))

- Validate package data in security exception audit issues ([`0308337`](https://github.com/finos/open-resource-broker/commit/0308337bba35469d55560566afff1bf79f70088f))

- **containers**: Document that a main dispatch publishes only after tests ran on that commit ([`fd666f3`](https://github.com/finos/open-resource-broker/commit/fd666f37baf7454c6441ec75d3e3b3e1ea9dac1b))

- **containers**: Gate image publishing on a green Unit Tests run without workflow_run ([`b5985f9`](https://github.com/finos/open-resource-broker/commit/b5985f94d9cbf67a317f15e93b326122210bce84))

- **deploy**: Install the Helm chart on kind ([`b4ea827`](https://github.com/finos/open-resource-broker/commit/b4ea82701513502312d2d85af17ee885b8dcdf6e))

- **deploy**: Name the worker image smoke step for what it checks ([`ce2d50c`](https://github.com/finos/open-resource-broker/commit/ce2d50cd450e5553b155a9ec0a9ae381f6f21917))

- **deploy**: Publish the Helm chart to GHCR on release and exercise packaging in CI ([`689ffe3`](https://github.com/finos/open-resource-broker/commit/689ffe386c33da267aea7400403bb6f822e598f8))

- **deps**: Bump the github-actions-minor-patch group across 1 directory with 3 updates ([`bd7beb1`](https://github.com/finos/open-resource-broker/commit/bd7beb14232800c27025071227960545fec81af6))

- **deps**: Bump the github-actions-minor-patch group with 3 updates ([`da66417`](https://github.com/finos/open-resource-broker/commit/da66417c1873f0dccc8e1fce1aa92611aa260348))

- **deps**: Bump the github-actions-minor-patch group with 5 updates ([`6ffc4ca`](https://github.com/finos/open-resource-broker/commit/6ffc4cafdfb34fa0f4729d5af00d4234a3abe981))

- **deps**: Open major updates as individual Dependabot PRs ([`a7d3e48`](https://github.com/finos/open-resource-broker/commit/a7d3e486a4b4fc05ba38192724c96d5b6ed90b5e))

- **deps**: Report and close Dependabot PRs that add vulnerable versions ([`4ec1dca`](https://github.com/finos/open-resource-broker/commit/4ec1dca6086575db6b3fc27ad6d8c3f93dd70661))

- **sdk**: Cache the OpenAPI generator jar and retry its download ([`a311dd3`](https://github.com/finos/open-resource-broker/commit/a311dd39dc7fd640ee13e429eff33da5fed1da3d))

- **sdk**: Publish Maven Central deployments automatically ([`1efd0df`](https://github.com/finos/open-resource-broker/commit/1efd0dfaa9e903acbafb0c2dc20d0b49db592116))

- **sdk**: Publish with the committed, validated Gradle wrapper ([`9bb4ee1`](https://github.com/finos/open-resource-broker/commit/9bb4ee19bbf32feb56b4ab2cf460513ac3c6c7f6))

- **security**: Accept filelock advisories without a Python 3.10 fix in Dependency Review ([`e4fe6bd`](https://github.com/finos/open-resource-broker/commit/e4fe6bdb207c258f29fd845a64fd699b34baaa5a))

- **security**: Accept typing-extensions licence metadata in Dependency Review ([`c3fc961`](https://github.com/finos/open-resource-broker/commit/c3fc96105e5397b95f6f13b09c9407941bcfa7d7))

- **security**: Drop in-source-suppressed Semgrep results before SARIF upload ([`a9f8400`](https://github.com/finos/open-resource-broker/commit/a9f840074b94d71dde5b779a268fffe0dd7cd018))

- **security**: Record no-fix Debian 13 CVEs in the Trivy ignore file ([`c2d8d35`](https://github.com/finos/open-resource-broker/commit/c2d8d35f2a0795377091ecdb94f7b6e7a0a3f6c6))

### Documentation

- Add contribution process to CONTRIBUTING and PR template ([`1338c70`](https://github.com/finos/open-resource-broker/commit/1338c70a56ecf2ceab91e3bb0ec07a6537a282ad))

- Add daemon mode design ([`c38ff56`](https://github.com/finos/open-resource-broker/commit/c38ff5602f69ab4c562b9b432babb91440257da7))

- Describe dependency pinning and the unpinned installs left by design ([`e6a2b87`](https://github.com/finos/open-resource-broker/commit/e6a2b8738e0b2875a749b1b15f0736516c997779))

- Document oci setup and live validation ([`c284c99`](https://github.com/finos/open-resource-broker/commit/c284c9936f076dd18e6069b0ee0c2ce73a9ae7f5))

- **api**: Describe how the providers health endpoint probes providers ([`6184b3b`](https://github.com/finos/open-resource-broker/commit/6184b3b96ad2880d7ddabb5b99012c7760d24748))

- **api**: Refresh the published spec for the providers health description ([`8d767ad`](https://github.com/finos/open-resource-broker/commit/8d767ad21484cb5b23d4de927512981d8e28eed0))

- **aws**: Describe the allocation-strategy default by price type ([`017ecdd`](https://github.com/finos/open-resource-broker/commit/017ecdd1ba0c81c9bbb36cabcd7ece1c857fada5))

- **aws**: Use the singular SSM parameter action and scope it to public AMI parameters ([`71b36a5`](https://github.com/finos/open-resource-broker/commit/71b36a56c85d82f73ed343cc678644cae109285b))

- **deploy**: Document building and wiring the Symphony worker image ([`a183475`](https://github.com/finos/open-resource-broker/commit/a183475ff2003f9edda5896535c93b72dc9f606e))

- **deploy**: Document the Helm chart's storage, probes and ingress ([`e868ea9`](https://github.com/finos/open-resource-broker/commit/e868ea992f33f71ab61217e361bda909bf7e89cb))

- **deploy**: Set the worker downward-API env through the native spec ([`d7d7902`](https://github.com/finos/open-resource-broker/commit/d7d7902c61dc19b1885077ab2465ea9b8de9f5c6))

- **helm**: Document ingress routing and WebSocket timeouts for the embedded UI ([`885368f`](https://github.com/finos/open-resource-broker/commit/885368fe119e05b5b55846e1c5581552ede72da7))

- **oci**: Describe signed RDMA launch requests ([`15a1706`](https://github.com/finos/open-resource-broker/commit/15a17064e5bb2fefa4aba2d375b9ea33a8d34a2f))

- **oci**: Spell out the steps for a return that stays in progress after a 404 ([`34814fd`](https://github.com/finos/open-resource-broker/commit/34814fdccd1f5ed52e8356a3760a21288660919b))

- **readme**: Bold the project name in the introduction ([`33b0c00`](https://github.com/finos/open-resource-broker/commit/33b0c0038074b24c242ac09b299b0ad1dba4fc17))

- **readme**: Serve the DeepWiki badge from shields.io ([`033c019`](https://github.com/finos/open-resource-broker/commit/033c0193614368e3e7a4591c780533085e57631e))

- **sdk**: Drop the deprecated provider setting from SDK examples ([`c0cd257`](https://github.com/finos/open-resource-broker/commit/c0cd257ac474b61a79ccaeb66c2356c83bd780ae))

- **sdk**: Publish package READMEs and metadata for every registry ([`750bb3d`](https://github.com/finos/open-resource-broker/commit/750bb3da3f9c5b5371870a6a609a2c660b7877b5))

- **sdk**: Run Kotlin quick start inside a coroutine scope ([`9914479`](https://github.com/finos/open-resource-broker/commit/9914479d0d39e97c36d20a0166adbf35ec499747))

- **storage**: Document version conflicts and the retry on ConcurrencyError ([`d3f7cdc`](https://github.com/finos/open-resource-broker/commit/d3f7cdc3a44c0890537af42855006c6784fb64a1))

- **storage**: Use ConcurrencyError and save_versioned in locking examples ([`5a01ab7`](https://github.com/finos/open-resource-broker/commit/5a01ab7a33149f3806e95e89999c67b1f1a9cc41))

- **templates**: Document neutral template fields ([`3663d0f`](https://github.com/finos/open-resource-broker/commit/3663d0f3fe1419be8193ecb358ea14461db4be9e))

- **testing**: Moto/live pairing matrix ([`671b850`](https://github.com/finos/open-resource-broker/commit/671b8502c0e2ed0f66476e2d28c5df258d792ca5))

### Features

- Add oci compute provider ([`47211c6`](https://github.com/finos/open-resource-broker/commit/47211c64cbf514522d323da78d9c6dc3b4201ed9))

- **aws**: Abort in-flight fleets and groups when a request is cancelled ([`7fc2620`](https://github.com/finos/open-resource-broker/commit/7fc2620f1ba989aa3ec27def05ba44bf9d6bd9a6))

- **aws**: Remove ORB launch template versions and sweep unused ORB launch templates ([`890f734`](https://github.com/finos/open-resource-broker/commit/890f7346e2b4eb6e324f3a28251c9eb3e796f150))

- **aws**: Retry only transient errors through one executor with per-operation circuit breakers ([`845a871`](https://github.com/finos/open-resource-broker/commit/845a871e6299ca7061b917bea8411a661d8869bb))

- **cli**: Run provider maintenance operations with providers exec ([`b905226`](https://github.com/finos/open-resource-broker/commit/b9052265bb452181a00433a6f93eab5c74eba2ae))

- **config**: Warn about unknown AWS and OCI provider config keys ([`27c03f5`](https://github.com/finos/open-resource-broker/commit/27c03f5c1cfb61617280afd50bbe22cdfb38d530))

- **deploy**: Add a Symphony worker Dockerfile and build check ([`5a52fc7`](https://github.com/finos/open-resource-broker/commit/5a52fc79478ed0db129dc124676ad7577c67cdfc))

- **deploy**: Add DynamoDB storage and guard storage, replicas and trusted hosts in the Helm chart ([`0c656a4`](https://github.com/finos/open-resource-broker/commit/0c656a46ec9890795dd73d0e7a63591a24048746))

- **deploy**: Add Helm chart for the ORB REST server ([`f618bc5`](https://github.com/finos/open-resource-broker/commit/f618bc510ce4665ebe2fb310488c1ef9a0cca665))

- **deploy**: Add optional Ingress with TLS to the Helm chart ([`0c9ce4a`](https://github.com/finos/open-resource-broker/commit/0c9ce4ab77ef5939ab2f091ff238d910741412ae))

- **deploy**: Correct probes, persist state and validate chart values ([`8848266`](https://github.com/finos/open-resource-broker/commit/8848266fb9402eafcf1a8680d44aef45050583df))

- **list**: Page machine and request lists by keyset and push paging into SQL ([`5b720d6`](https://github.com/finos/open-resource-broker/commit/5b720d6de116ce8d334a978041b4cb97d22126f3))

- **oci**: Honour operator-confirmed termination for unreadable return machines ([`868fcce`](https://github.com/finos/open-resource-broker/commit/868fcce5493403b3f7d296039e6b9bd1d25f54e2))

- **oci**: Validate templates at registration ([`c3e058b`](https://github.com/finos/open-resource-broker/commit/c3e058be3bdf8814c07f9ce7b58618af51a85ad9))

- **providers**: Reject operations a provider is not ready for or does not support ([`81b4883`](https://github.com/finos/open-resource-broker/commit/81b4883996d11a1a05ead982a1e8084c0982e571))

- **requests**: Add confirm-terminated for OCI return requests ([`dd20c7a`](https://github.com/finos/open-resource-broker/commit/dd20c7a03a6d0a9133953cd1325fd9241f2d88e8))

- **requests**: Make confirm-terminated provider-neutral with verified and operator-attested records ([`8e46fcd`](https://github.com/finos/open-resource-broker/commit/8e46fcdf4dee67e5d9356361984fdabc04aabf5a))

- **requests**: Reconcile in-flight requests in the background ([`4124a4d`](https://github.com/finos/open-resource-broker/commit/4124a4d5fe5398cdf221babbb76a5cd254ea7343))

- **sdk**: Deprecate the provider setting ([`e35a7b0`](https://github.com/finos/open-resource-broker/commit/e35a7b0d919ea33fe7f2f1fdbb33607d6f0d25a1))

- **sdk**: Per-request template overrides and a provisioned-template snapshot ([`4b1b24f`](https://github.com/finos/open-resource-broker/commit/4b1b24f57ff1c5356f552e1a5406a4937890e108))

- **server**: Report the URLs the server listens on ([`93527b2`](https://github.com/finos/open-resource-broker/commit/93527b2f0fa5019f6760816fc234eecdab669fad))

- **sql**: Share one engine and connection pool per database in a process ([`7ab528a`](https://github.com/finos/open-resource-broker/commit/7ab528a0fc276c6d98f30384383e659ae4be2b77))

- **storage**: Detect concurrent writes and roll back for real on JSON and DynamoDB ([`e6fdbc6`](https://github.com/finos/open-resource-broker/commit/e6fdbc6f9ba4d5c02f385a869b7bbf657eba3efa))

### Performance Improvements

- **cli**: Defer SDK, provider strategy and FastAPI imports at startup ([`0788df6`](https://github.com/finos/open-resource-broker/commit/0788df626936218da202edb9e685e9ef9174861f))

- **cli**: Load auth, MCP, SQL storage and API routers on demand ([`d5d3fe3`](https://github.com/finos/open-resource-broker/commit/d5d3fe3a0861c8670c2f6d93f0c4bb5b89a536be))

- **providers**: Defer strategy imports until a provider is used ([`cbe8883`](https://github.com/finos/open-resource-broker/commit/cbe8883c8beb5dd9d4547beef4816099efa30a7b))

### Refactoring

- Inject a clock into deadline stamping, status sync and wait loops ([`524309b`](https://github.com/finos/open-resource-broker/commit/524309b808d0115b64bfa93b10f05366fa7241ab))

- Move environment setup out of the entrypoint module to break an import cycle ([`c390326`](https://github.com/finos/open-resource-broker/commit/c39032639b39642da1497835ebaf10dd5b431b16))

- Remove unused file permission helper ([`bb493fb`](https://github.com/finos/open-resource-broker/commit/bb493fbff4604b0bc076bccc2cacdc11d89efcf9))

- **application**: Receive collaborators through constructors ([`79eda61`](https://github.com/finos/open-resource-broker/commit/79eda614366a4ce5d15a4eaae75e9670de5a3825))

- **aws**: Break domain and configuration import cycle ([`0b185ab`](https://github.com/finos/open-resource-broker/commit/0b185ab5c326785e2030bae140358c16358df4b6))

- **config**: Type the loader's config manager argument as a protocol ([`9fbbc56`](https://github.com/finos/open-resource-broker/commit/9fbbc560847a3a2d674a2b41cd23cdf1c4779884))

- **deploy**: Move Symphony compute-worker scripts to deploy/symphony-worker ([`01c5e6a`](https://github.com/finos/open-resource-broker/commit/01c5e6a83c400100cc6726b7b4b793ef6539f2a0))

- **k8s**: Type status resolvers against handler protocols instead of handler classes ([`0cd1abb`](https://github.com/finos/open-resource-broker/commit/0cd1abbc90a18e86da2282ad53ce25d4ab27a44b))

- **providers**: Drop the dead scheduler lookup and sample template catalog ([`c4f6a87`](https://github.com/finos/open-resource-broker/commit/c4f6a87e5b9f1eb4db63fe5047c77574e8e4ffb7))

- **providers**: Move SelectionCriteria to its own module ([`66049dc`](https://github.com/finos/open-resource-broker/commit/66049dcfeb79ab8e9bc7466e0d4037bcff45b215))

- **slurm**: Remove unused resume/suspend handlers and node mapper state ([`4313c6f`](https://github.com/finos/open-resource-broker/commit/4313c6f20c6ad029a5ca826b6bee482a4e5f852f))

### Testing

- Add atheris fuzz harnesses for configuration and validators ([`9bdedd5`](https://github.com/finos/open-resource-broker/commit/9bdedd5bde216bfd14d2670fd34a010c877b0d09))

- Add k8s control loop through the command and query buses ([`c2f9a83`](https://github.com/finos/open-resource-broker/commit/c2f9a835cba41a50da1aa9923dd757a50daa6588))

- Add orb CLI process tests against a temporary config directory ([`6b9ecc8`](https://github.com/finos/open-resource-broker/commit/6b9ecc8b569a30cfa87828694e9e79b2ebb84f78))

- Add provider config and init parity suite ([`6e6ac3f`](https://github.com/finos/open-resource-broker/commit/6e6ac3fa5ff7249a104ac74f00031bcdac2053f3))

- Add provider conformance suite over the live registry ([`7e7a10e`](https://github.com/finos/open-resource-broker/commit/7e7a10e94d1f4d0c2dda04feeee70cc7ac2c2b23))

- Add the lifecycle invariant oracle, driver and cell registry ([`2a1eb38`](https://github.com/finos/open-resource-broker/commit/2a1eb38c726832fa46db02163004e91b463d4bdc))

- Assert instead of returning booleans ([`131c28a`](https://github.com/finos/open-resource-broker/commit/131c28aad3e02359789a2e9339b769cc9f77d553))

- Assert the supported-Python guard scans real source and test trees ([`7661c11`](https://github.com/finos/open-resource-broker/commit/7661c1143bfeabf77f11fa704d66dcfe57dbf447))

- Build contract-test REST app with a real server configuration ([`a101af7`](https://github.com/finos/open-resource-broker/commit/a101af768b0e059024142cc357c1fbdafefc7bbf))

- Cover oci lifecycle and scheduler integration ([`4cfa311`](https://github.com/finos/open-resource-broker/commit/4cfa3111b4a60765b2fea57517520387fde35875))

- Cover Pod and Deployment in the lifecycle suite ([`7a011a7`](https://github.com/finos/open-resource-broker/commit/7a011a785f70949a7ae8218e9e4e3789c8c6bd46))

- Cover REST cancel, return listing and restart against a real container ([`81fda6b`](https://github.com/finos/open-resource-broker/commit/81fda6ba85dbdfd31e14ac272d7951cf77600795))

- Cover REST delivery for each Kubernetes workload kind ([`6a0369a`](https://github.com/finos/open-resource-broker/commit/6a0369a9175da6f85094929577335d9453f74a44))

- Cover return-request ownership and provider registration idempotence ([`78fb56b`](https://github.com/finos/open-resource-broker/commit/78fb56bd2cba98bf69d0e98b219f2e3b424c5984))

- Cover RunInstances and EC2 Fleet instant in the lifecycle suite ([`8dee64d`](https://github.com/finos/open-resource-broker/commit/8dee64d0d0cfd9ae6b66c22de49613b861e0b47c))

- Cover template overrides, the template snapshot and the provider deprecation ([`cc10137`](https://github.com/finos/open-resource-broker/commit/cc10137791ebf585d3e2a200f7e5733b564d4bd6))

- Extend the supported-Python API guard to tests and more APIs ([`f752794`](https://github.com/finos/open-resource-broker/commit/f75279495d60add4c1f96ca5bbbe3e52eb1fdc21))

- Fail any test that returns a value ([`a550eed`](https://github.com/finos/open-resource-broker/commit/a550eed435eee91a5ff90dca7922b6499a33a133))

- Fuzz the Go SDK SSE reader ([`c0ff327`](https://github.com/finos/open-resource-broker/commit/c0ff3277e902e0afc2721c74a45808f73f6db523))

- Let the wheel contents suite check a prebuilt wheel ([`580a968`](https://github.com/finos/open-resource-broker/commit/580a968b3d966f7de753c8fc74f2823aab1709c9))

- Make help and AWS plugin tests independent of import order ([`352fde0`](https://github.com/finos/open-resource-broker/commit/352fde00b17a7ac993fa0e112c152c57fd9a9f10))

- Make test runs independent of working directory and local config ([`f7e0901`](https://github.com/finos/open-resource-broker/commit/f7e09011ee4a4278185cd6e93552f30b3aeea62b))

- Pin the exception each strict xfail in the parity suite expects ([`c5a8401`](https://github.com/finos/open-resource-broker/commit/c5a84015ebdf828d124a7e4e1074a1873b759047))

- Raise explicitly when the unit leg runs no pytest ([`64211dd`](https://github.com/finos/open-resource-broker/commit/64211dd4ea91148739dedb7fc3f205563b8c061e))

- Remove advanced edge case suite that asserts nothing about ORB ([`4048d3f`](https://github.com/finos/open-resource-broker/commit/4048d3fde315c066741fe3419327df986fb4f19d))

- Require cancelled machines to report a terminal state ([`17cada9`](https://github.com/finos/open-resource-broker/commit/17cada9819166f9c3ecfecf17dab59d50e9dc6aa))

- Require every package in a tool lock source to be locked ([`50a2415`](https://github.com/finos/open-resource-broker/commit/50a24151c86c1b618df1a6e757082c8ba7aaa9a5))

- Reset the scheduler registry between tests ([`efbe0ec`](https://github.com/finos/open-resource-broker/commit/efbe0ec250f56a1d2550fe038d0d60f4d4314087))

- Run the unit suite on Python 3.10 ([`3671a19`](https://github.com/finos/open-resource-broker/commit/3671a193a396f4faf72be20406faf0c91ec5593e))

- Scan python -m pip installs for unlocked CI tool installs ([`e238223`](https://github.com/finos/open-resource-broker/commit/e238223737403ea38714707738b32ecb99a31e18))

- Smoke the built wheel as an installed package ([`cfc2be0`](https://github.com/finos/open-resource-broker/commit/cfc2be0341b24f8eea42bc7a6ae019d94fe75854))

- Start the contract registry fixture from an empty registry ([`0c68040`](https://github.com/finos/open-resource-broker/commit/0c68040d4c9fc75bb70af62e4db885398f0760d0))

- **api**: Run the fail-closed auth tests in the contract suite and tighten its assertions ([`5e7dd07`](https://github.com/finos/open-resource-broker/commit/5e7dd07e11277fa7bf0c5b9a6067e4483c5c35e0))

- **application**: Construct handlers with their injected collaborators ([`0b86c16`](https://github.com/finos/open-resource-broker/commit/0b86c16345228156ae9b50c5e52d41da000ff19b))

- **application**: Construct the deprovisioning orchestrator with its injected collaborators ([`3a09ecd`](https://github.com/finos/open-resource-broker/commit/3a09ecd2bae0f22e03a51639aa810eaf229c3efd))

- **application**: Expect the provider-fetch-failed marker from a gated machine sync ([`232902c`](https://github.com/finos/open-resource-broker/commit/232902c148d2a79516817b49f4177fdbcab7b786))

- **aws**: Assert a subnet override reaches the launch template ([`708c9f7`](https://github.com/finos/open-resource-broker/commit/708c9f7f73ebe7fe3528a260add7d46aa3335644))

- **aws**: Cover non-blocking termination and the recent-launch wait on release paths ([`eb37668`](https://github.com/finos/open-resource-broker/commit/eb3766837bfc3694e863b316b51cc0f86c43c372))

- **aws**: Cover region guard, recent-launch wait and exact id matching on terminate ([`7a08068`](https://github.com/finos/open-resource-broker/commit/7a080683092e6c75ed46ecf030b99e6d8183d2d2))

- **aws**: Cover returning machines whose instance no longer exists ([`7f717fd`](https://github.com/finos/open-resource-broker/commit/7f717fd82bc97be63961547345b9532d6a57fad3))

- **aws**: Fail fast when the override request returns no request id ([`190d37a`](https://github.com/finos/open-resource-broker/commit/190d37a707c595ae281b3d700a290cf029818024))

- **aws**: Pin AWS identifier patterns and limits with golden values ([`7f22aef`](https://github.com/finos/open-resource-broker/commit/7f22aef27f74af0983e6a442b1de81175d1ca3a3))

- **ci**: Assert the dependency-review and runtime license allowlists match ([`251b52a`](https://github.com/finos/open-resource-broker/commit/251b52a18e7e9b30ca7707c6a4cc534dbce419d5))

- **cli**: Drop the stub assertion for providers exec ([`acbde39`](https://github.com/finos/open-resource-broker/commit/acbde391ee6edfc52c6c553b676323047b7eaf6a))

- **cli**: Guard startup against eager heavy imports ([`3e9e1de`](https://github.com/finos/open-resource-broker/commit/3e9e1de67a7fa85cd4549238c7dbcf224cc6b519))

- **cli**: Narrow the provider show response type ([`b3daab8`](https://github.com/finos/open-resource-broker/commit/b3daab899efca1ceef8192f622fc264a3a7a6ed0))

- **deprovisioning**: Cover aggregation and exception paths ([`dca5645`](https://github.com/finos/open-resource-broker/commit/dca56459b4d8135dacd2f0343dabe7f4702c6f1d))

- **k8s**: Expect the deferred strategy class loader at registration ([`ea36a33`](https://github.com/finos/open-resource-broker/commit/ea36a33d5323a31ff53c18e92a646a343e28d824))

- **k8s-legacy**: Always close the backend in the backup connection test ([`9d9deb9`](https://github.com/finos/open-resource-broker/commit/9d9deb933dc884e1a4302bc731ab411be566e402))

- **metrics**: Patch the tracking cap by dotted path ([`d69633c`](https://github.com/finos/open-resource-broker/commit/d69633c11f789bd15421362265faee6a5c6ff72e))

- **packaging**: Build the wheel command without a conditionally bound variable ([`b49a1f5`](https://github.com/finos/open-resource-broker/commit/b49a1f517abe22217ad30e30355123dd41942cad))

- **packaging**: Load the k8s defaults from the built wheel ([`58f002c`](https://github.com/finos/open-resource-broker/commit/58f002ca492000e34bfb42a93059bd75b1a8a4ce))

- **packaging**: Run the wheel contents test in the unit leg and guard build_lib removal ([`bbabec0`](https://github.com/finos/open-resource-broker/commit/bbabec0c6718dd766ac9c3a5be2f504173c657e0))

- **providers**: Composite routes an operation only to members that support it ([`a23040e`](https://github.com/finos/open-resource-broker/commit/a23040ebe63262d9ddfe41baff3661ef4533f64b))

- **requests**: Collect the cancelled caller's outcome instead of awaiting it bare ([`01233af`](https://github.com/finos/open-resource-broker/commit/01233aff6a32ca45ef6cde47d3f1227062055182))

- **requests**: Cover provider-neutral confirm-terminated on REST and CLI ([`eb8e907`](https://github.com/finos/open-resource-broker/commit/eb8e907978f76231c33ab865f5ca4aa0abbfb356))

- **requests**: Cover syncing a launched RunInstances request that still has pending machines ([`ba3c97f`](https://github.com/finos/open-resource-broker/commit/ba3c97f372bb70b4c125fe690b42542c4ed3e69e))

- **requests**: Cover waiting on a machine request end to end ([`0f7b355`](https://github.com/finos/open-resource-broker/commit/0f7b355418195fb5915e6387881a8f418ad8a325))

- **requests**: Forbid non-syncing reads inside request wait loops ([`979d537`](https://github.com/finos/open-resource-broker/commit/979d537ae43e4b2c61b1673e733e8753ba0ef5b3))

- **requests**: Let fake request stores serve reads and expose provisioning ownership ([`6d3e641`](https://github.com/finos/open-resource-broker/commit/6d3e64105461593bc4f03a1292d6ac99a3aa2f8c))

- **requests**: Run the cross-writer reconcile tests against JSON storage too ([`0804846`](https://github.com/finos/open-resource-broker/commit/0804846ec137300347499b2460deef11ddeae819))

- **requests**: Type the patched sync service in the reconciler test as Any ([`b70e7d6`](https://github.com/finos/open-resource-broker/commit/b70e7d6ef953ff632af219d59e8dec708a36c832))

- **server**: Cover URL output for every server start mode ([`406deaf`](https://github.com/finos/open-resource-broker/commit/406deaff6f009f886ca1748a1a6bcfce012d60e0))

- **sql**: Compare the auto-stamped revision with the current migration head ([`a752eaf`](https://github.com/finos/open-resource-broker/commit/a752eafb15b9a0a998b333b5ebbf3142a1b18151))

- **storage**: Construct handlers with their injected collaborators ([`512729a`](https://github.com/finos/open-resource-broker/commit/512729aa87d92fe42dcd363cb16cc29f0a78f83f))

- **storage**: Expect events to be published once after a conflict on every backend ([`e064406`](https://github.com/finos/open-resource-broker/commit/e064406fdcd769b6f2087f5584110860602b3624))

- **storage**: Measure the pagination peak-memory check from a collected baseline ([`c436707`](https://github.com/finos/open-resource-broker/commit/c4367073ddea260da9af937a8d33a790d2751c82))

- **storage**: Run the DynamoDB capability test without an AWS profile and clear static-analysis findings ([`b192957`](https://github.com/finos/open-resource-broker/commit/b192957bf36b81c87462213a48e60ddc85838c56))

- **templates**: Cover template shape snapshots and storage round trips ([`bc9d784`](https://github.com/finos/open-resource-broker/commit/bc9d784be25ed4a213fc9506fe9613a00910d1ad))

- **templates**: Pin allocation strategy outcomes per entry path ([`2ed1f4b`](https://github.com/finos/open-resource-broker/commit/2ed1f4b8cceb3ac02e81083e3289a694afe445ff))

- **templates**: Prove a delegate's load error reaches the caller ([`807c435`](https://github.com/finos/open-resource-broker/commit/807c435a71e21bfaa98f87542d3c4d0f2793059b))

---

**Detailed Changes**: [v1.9.2...v1.10.0](https://github.com/finos/open-resource-broker/compare/v1.9.2...v1.10.0)

## v1.9.2 (2026-10-28)

### Chores

- **deps-dev**: Bump the python-minor-patch group across 1 directory with 3 updates ([`ed5f03b`](https://github.com/finos/open-resource-broker/commit/ed5f03b9749ba415f59094f1334066068924de93))

### Continuous Integration

- **release**: Limit Trivy gate to critical and high findings ([`20173de`](https://github.com/finos/open-resource-broker/commit/20173de6f4f9e4b0e0f3427293fdd02f74b9e3d5))

---

**Detailed Changes**: [v1.9.1...v1.9.2](https://github.com/finos/open-resource-broker/compare/v1.9.1...v1.9.2)

## v1.9.1 (2026-10-27)

### Build System

- **deps**: Update kubernetes to 37 and refresh Python dependencies ([`45c1801`](https://github.com/finos/open-resource-broker/commit/45c1801399f4c391458ea22a42e1e5f35f6c0ad8))

- **docker**: Update pinned uv to 0.13.6 ([`505691f`](https://github.com/finos/open-resource-broker/commit/505691f20f7862c7b12e9d097a39cb134284769d))

- **kotlin**: Migrate SDK to Kotlin 2.2 and refresh dependencies ([`e722330`](https://github.com/finos/open-resource-broker/commit/e722330f1ea36d647a3a613f76bd73ec69b48ef8))

### Chores

- **codeowners**: Add canonicalname as code owner ([`0048592`](https://github.com/finos/open-resource-broker/commit/0048592ce2a9fecb21a20bacc0bccf5c5ae1e888))

- **deps**: Bump the java-minor-patch group in /sdk/java with 2 updates ([`d45fab6`](https://github.com/finos/open-resource-broker/commit/d45fab6eb1c13488a8dd3f1a11eaee3a1d4e6d35))

- **deps**: Bump the kotlin-minor-patch group across 1 directory with 3 updates ([`503d936`](https://github.com/finos/open-resource-broker/commit/503d936874d1f82e7684a60d87d2baf5af741268))

### Continuous Integration

- **dependabot**: Drop labels that do not exist in the repository ([`392f43b`](https://github.com/finos/open-resource-broker/commit/392f43b7d524fca47028d0cbe91d93e4b9d5172d))

- **sdk**: Hand Maven Central uploads to the Portal and validate SDK version input ([`f772c23`](https://github.com/finos/open-resource-broker/commit/f772c23fab021f176b205cb2ec780973054ca9ba))

- **security**: Ignore filelock advisories without a Python 3.10 fix ([`2fd1a96`](https://github.com/finos/open-resource-broker/commit/2fd1a96223fc103ba85e8d8892b0d8d07fcb7b51))

---

**Detailed Changes**: [v1.9.0...v1.9.1](https://github.com/finos/open-resource-broker/compare/v1.9.0...v1.9.1)

## v1.9.0 (2026-10-27)

### Bug Fixes

- Address review comments ([`6e5bce4`](https://github.com/finos/open-resource-broker/commit/6e5bce4f2b411f531b487d1ec0e1e31076881be6))

- Construct NativeSpecService with its logger ([`8106c1d`](https://github.com/finos/open-resource-broker/commit/8106c1d4151b79dd62f7d80ebbae9d111e1d8c90))

- Exception classification ([#257](https://github.com/finos/open-resource-broker/pull/257), [`616ae6b`](https://github.com/finos/open-resource-broker/commit/616ae6bbad0240389071b6f57c8a7867bf15d2a1))

- GCP circular imports ([#257](https://github.com/finos/open-resource-broker/pull/257), [`616ae6b`](https://github.com/finos/open-resource-broker/commit/616ae6bbad0240389071b6f57c8a7867bf15d2a1))

- GCP codeql fixes ([#257](https://github.com/finos/open-resource-broker/pull/257), [`616ae6b`](https://github.com/finos/open-resource-broker/commit/616ae6bbad0240389071b6f57c8a7867bf15d2a1))

- GCP comment an unintuitive try/catch ([#257](https://github.com/finos/open-resource-broker/pull/257), [`616ae6b`](https://github.com/finos/open-resource-broker/commit/616ae6bbad0240389071b6f57c8a7867bf15d2a1))

- GCP fix MIG tracking with timed out, failed or canceled creates ([#257](https://github.com/finos/open-resource-broker/pull/257), [`616ae6b`](https://github.com/finos/open-resource-broker/commit/616ae6bbad0240389071b6f57c8a7867bf15d2a1))

- GCP machine cleanup ([#257](https://github.com/finos/open-resource-broker/pull/257), [`616ae6b`](https://github.com/finos/open-resource-broker/commit/616ae6bbad0240389071b6f57c8a7867bf15d2a1))

- GCP package cannot import without the optional extra ([#257](https://github.com/finos/open-resource-broker/pull/257), [`616ae6b`](https://github.com/finos/open-resource-broker/commit/616ae6bbad0240389071b6f57c8a7867bf15d2a1))

- GCP template create ([#257](https://github.com/finos/open-resource-broker/pull/257), [`616ae6b`](https://github.com/finos/open-resource-broker/commit/616ae6bbad0240389071b6f57c8a7867bf15d2a1))

- GCP testing in CI ([#257](https://github.com/finos/open-resource-broker/pull/257), [`616ae6b`](https://github.com/finos/open-resource-broker/commit/616ae6bbad0240389071b6f57c8a7867bf15d2a1))

- GCP validation for unsupported auth methods ([#257](https://github.com/finos/open-resource-broker/pull/257), [`616ae6b`](https://github.com/finos/open-resource-broker/commit/616ae6bbad0240389071b6f57c8a7867bf15d2a1))

- Handle or document intentionally swallowed exceptions ([`bb57862`](https://github.com/finos/open-resource-broker/commit/bb578620df8782e2aeca28ac2ef61b8c344202e9))

- Import new azure deps to CI as well as the Azure extra ([`fa53a23`](https://github.com/finos/open-resource-broker/commit/fa53a23175b3f3eb4821235c48f2352f6a5b0d71))

- Increase test coverage ([`6d9a8dc`](https://github.com/finos/open-resource-broker/commit/6d9a8dc9185b8c0bd5657f488cd431de6483dc35))

- Legacy alias produces extra_forbidden ([#257](https://github.com/finos/open-resource-broker/pull/257), [`616ae6b`](https://github.com/finos/open-resource-broker/commit/616ae6bbad0240389071b6f57c8a7867bf15d2a1))

- Main rebase cleanup ([#257](https://github.com/finos/open-resource-broker/pull/257), [`616ae6b`](https://github.com/finos/open-resource-broker/commit/616ae6bbad0240389071b6f57c8a7867bf15d2a1))

- Main rebase fixes ([#257](https://github.com/finos/open-resource-broker/pull/257), [`616ae6b`](https://github.com/finos/open-resource-broker/commit/616ae6bbad0240389071b6f57c8a7867bf15d2a1))

- Map_output_fields accepts copy_unmapped in the default field mapper ([`0cb47ad`](https://github.com/finos/open-resource-broker/commit/0cb47ad52c11305282c1677e0549a7986afaf50b))

- MIG handler rollback ([#257](https://github.com/finos/open-resource-broker/pull/257), [`616ae6b`](https://github.com/finos/open-resource-broker/commit/616ae6bbad0240389071b6f57c8a7867bf15d2a1))

- Orphaned GCP instance template on the timeout path ([#257](https://github.com/finos/open-resource-broker/pull/257), [`616ae6b`](https://github.com/finos/open-resource-broker/commit/616ae6bbad0240389071b6f57c8a7867bf15d2a1))

- Rebase on latest main and adjust contracts ([#257](https://github.com/finos/open-resource-broker/pull/257), [`616ae6b`](https://github.com/finos/open-resource-broker/commit/616ae6bbad0240389071b6f57c8a7867bf15d2a1))

- Reject world-writable modes in set_file_permissions ([`e407b06`](https://github.com/finos/open-resource-broker/commit/e407b06e78a3de940007c4ab551dda0ef82dc75e))

- Remove shared code changes ([#257](https://github.com/finos/open-resource-broker/pull/257), [`616ae6b`](https://github.com/finos/open-resource-broker/commit/616ae6bbad0240389071b6f57c8a7867bf15d2a1))

- Resolve provider credentials once per init run ([`8c17233`](https://github.com/finos/open-resource-broker/commit/8c17233d6cada25cfe621b7b888cf8db84e308a1))

- Split GCP tests into unit/mocked/contract sections ([#257](https://github.com/finos/open-resource-broker/pull/257), [`616ae6b`](https://github.com/finos/open-resource-broker/commit/616ae6bbad0240389071b6f57c8a7867bf15d2a1))

- Strip line breaks from user-controlled values before logging ([`4568963`](https://github.com/finos/open-resource-broker/commit/4568963e229c404af8c72c9b26ee63d687b3b2dc))

- Support for mixed provider use ([#257](https://github.com/finos/open-resource-broker/pull/257), [`616ae6b`](https://github.com/finos/open-resource-broker/commit/616ae6bbad0240389071b6f57c8a7867bf15d2a1))

- Unbounded uncancellable blocking in the GCP worker thread ([#257](https://github.com/finos/open-resource-broker/pull/257), [`616ae6b`](https://github.com/finos/open-resource-broker/commit/616ae6bbad0240389071b6f57c8a7867bf15d2a1))

- **api**: Accept the loopback admin token only from loopback addresses ([`3a014ce`](https://github.com/finos/open-resource-broker/commit/3a014ce63f0cffce14c0271a29adbb05fd72a25d))

- **api**: Bound limit and offset on machine, request, and template list endpoints ([`4244bb3`](https://github.com/finos/open-resource-broker/commit/4244bb394512983dec9664fc58daf06949713e75))

- **api**: Prevent HTTPS redirect loop behind TLS-terminating proxy ([`c24e42b`](https://github.com/finos/open-resource-broker/commit/c24e42be669118ab3f15d5ba370963ea3eee74cd))

- **api**: Return 404 only for genuinely-missing requests on single-ID GETs ([`a0d1262`](https://github.com/finos/open-resource-broker/commit/a0d126233c2216bbe1233e20e359e292f81d6b1d))

- **api**: Run CORS before authentication and rate limiting after it ([`8f2265e`](https://github.com/finos/open-resource-broker/commit/8f2265ea993fa4c06acdbe1f7c9f22346b59c6dc))

- **api**: Serve the favicon from package resources ([`f392122`](https://github.com/finos/open-resource-broker/commit/f392122eaedde8ae44075b78927a1978febb6496))

- **api**: Stop caching swallowed AWS errors as empty discovery results ([`67914e8`](https://github.com/finos/open-resource-broker/commit/67914e8e41b10468b53ae3401fb818d9c7fb00c5))

- **api**: Stop discovery errors masquerading as 404 and bound the cache ([`5e38bd8`](https://github.com/finos/open-resource-broker/commit/5e38bd85b604d8298d503cf75c13e6a5652ed240))

- **api,cli**: Apply --log-level, resolve the real client IP in audit logs, and correct a stale comment ([`adace1f`](https://github.com/finos/open-resource-broker/commit/adace1f1e3c891acbb20bcecd890b800fd91a4e5))

- **application**: Check provider TAG_INSTANCES capability instead of instance-ID format ([`9af9bb4`](https://github.com/finos/open-resource-broker/commit/9af9bb44b5b5c3f17e5c16cea91b556e64bff05b))

- **auth**: Stop keeping the raw bearer token on the authentication result ([`af7f583`](https://github.com/finos/open-resource-broker/commit/af7f583db0fbcf8ca9b53c012266efa0318abb92))

- **aws**: Give the AMI resolver an explicit close() for cache persistence ([`6a7fac7`](https://github.com/finos/open-resource-broker/commit/6a7fac7ade8693ff05fea24b912ae213aa850b77))

- **aws**: Log swallowed errors in AWS provider best-effort paths ([`e3ed71f`](https://github.com/finos/open-resource-broker/commit/e3ed71feed0fdb68cf3a5bc8167a2779a2a1aa1c))

- **aws**: Resolve template adapter dependencies from the container ([`a0f3721`](https://github.com/finos/open-resource-broker/commit/a0f3721648aef66cb909aa810c60713367a3de20))

- **aws**: Retry instance lookups and avoid blocking image resolution ([`dd380f2`](https://github.com/finos/open-resource-broker/commit/dd380f2771256492329d838125889d91cf6554a8))

- **aws**: Retry instance lookups and launch template calls, avoid blocking image resolution ([`8a38e1f`](https://github.com/finos/open-resource-broker/commit/8a38e1f67400a13245009180473c07d9d29a626f))

- **azure**: Make VMSS release idempotent and harden input validation ([`e939edd`](https://github.com/finos/open-resource-broker/commit/e939edd1f7a38b89c570c0f37c0ddddc3cfa1d52))

- **azure**: Reject CycleCloud basic auth over plain http ([`14f83a0`](https://github.com/finos/open-resource-broker/commit/14f83a06cfae5a39e5c076ca43bcf7951f52a354))

- **azure**: Stop collapsing stopped/deallocated power states into fulfilment failures ([`4997a08`](https://github.com/finos/open-resource-broker/commit/4997a08dec3841308d63ee08f6685ea9fd098f3d))

- **azure,aws**: Run credential tests off the event loop ([`816c2b3`](https://github.com/finos/open-resource-broker/commit/816c2b333c79b97b30bc7e0d08488fdc4b6e24f3))

- **build**: Make the SPA bundle build deterministic and pin a working bun version ([`d8bdc26`](https://github.com/finos/open-resource-broker/commit/d8bdc26a59f1b3bfe09564deeb60d2bcd9575e30))

- **ci**: Handle abandoned jobs in the CI gate ([`e591b40`](https://github.com/finos/open-resource-broker/commit/e591b40b8496d2fe1a5889bea0951039d93865b5))

- **ci**: Load the CodeQL configuration and scan pushes to main ([`4fe5388`](https://github.com/finos/open-resource-broker/commit/4fe5388e66c45522d76f00f0fffd84c101eb7737))

- **ci**: Require Quality Checks success before publishing dev SDKs ([`282298b`](https://github.com/finos/open-resource-broker/commit/282298bb73b55e440c363af49494023ad1f2197e))

- **cli**: Keep help examples formatted and tidy the command listing ([`b2384ab`](https://github.com/finos/open-resource-broker/commit/b2384ab730fe456ca8eb8e4db5529dc3473e2ed9))

- **config**: Emit deprecation signals for silent legacy config-key remaps ([`a629179`](https://github.com/finos/open-resource-broker/commit/a6291793e1ce11c4b344b98559fa8011eb3f4a4a))

- **config**: Keep per-type resource prefixes empty when unset ([`a2b99ea`](https://github.com/finos/open-resource-broker/commit/a2b99eac3659919f7877915a0c50cef633dfa5d2))

- **config**: Persist set() dict edits as replace, not deep-merge ([`61f43ea`](https://github.com/finos/open-resource-broker/commit/61f43ea710d3f2ec3ab69742562b86f7682dc1df))

- **config**: Resolve provider type without assuming AWS ([`fbb7abd`](https://github.com/finos/open-resource-broker/commit/fbb7abd7bf3912272491e7198d7f40a7b78c0012))

- **container**: Pin fixed-tag base images by digest and bump the uv installer ([`d86c2ab`](https://github.com/finos/open-resource-broker/commit/d86c2aba7aef5e4a794b725ff44326ffe86f838b))

- **deps**: Bump gitpython, urllib3 and virtualenv ([`5c92871`](https://github.com/finos/open-resource-broker/commit/5c9287113e8e165b942ce93a2b3fc0a3e1bbff47))

- **deps**: Bump pyjwt to 2.15.1 ([`fb8fc2e`](https://github.com/finos/open-resource-broker/commit/fb8fc2e52d306e90b6b8a78d7932d3ef4c74a73e))

- **dev-tools**: Exit successfully when scripts succeed ([`ff4e744`](https://github.com/finos/open-resource-broker/commit/ff4e74476e50897409980e2d2c1087bb8ef8e860))

- **di**: Register container instances with the correct signature ([`3b15106`](https://github.com/finos/open-resource-broker/commit/3b15106668bd52a8669064715f430970ea6606b2))

- **domain**: Store machine IP addresses as plain strings ([`9562d5f`](https://github.com/finos/open-resource-broker/commit/9562d5fd8717126fd0c2e623a42766ade6303c3b))

- **gcp**: Default service account scopes to minimal access, not full compute ([`3715e65`](https://github.com/finos/open-resource-broker/commit/3715e653d2cec822801a1ffd18679dab7479dda3))

- **gcp**: Guard import-time auto-registration with try/except ([`fdc1e0f`](https://github.com/finos/open-resource-broker/commit/fdc1e0f576c81b42a39e43e430d89054f0fc9a3c))

- **gcp**: Justify getattr calls in return-scope resolution ([`a2dfeae`](https://github.com/finos/open-resource-broker/commit/a2dfeaeeef9f72f6bdf2932d7eb00c1c3c0b8560))

- **gcp**: Map stopped Compute Engine instances to stopped, not terminated ([`9f10ef6`](https://github.com/finos/open-resource-broker/commit/9f10ef628f221c5bf79a8479b4fe5709ca62ba6c))

- **gcp**: Resolve MIG scope from persisted machine data and close compute clients ([`61fb9fb`](https://github.com/finos/open-resource-broker/commit/61fb9fb251e75bf2220be62eab70b89f1b8eb0de))

- **gcp**: Surface MIG rollback failures with resource identifiers ([`6078d63`](https://github.com/finos/open-resource-broker/commit/6078d6388bfd1977284fc9ebf6aef74584071ad1))

- **gcp**: Validate template_id against GCP naming rules before use ([`36803b5`](https://github.com/finos/open-resource-broker/commit/36803b54e7b7f9740a78ae3b1c60457a1aed6b43))

- **gcp**: Validate, escape, and anchor names in the MIG instance filter ([`3d80c0e`](https://github.com/finos/open-resource-broker/commit/3d80c0e773ba3bd4fc9c27195cc008a2cf19be09))

- **health**: Report provider connectivity failures as degraded ([`3545310`](https://github.com/finos/open-resource-broker/commit/35453103c104f7f7982daace6d85b903d4144606))

- **health**: Scope provider connectivity checks to the default instance ([`e143e46`](https://github.com/finos/open-resource-broker/commit/e143e46791d2e96996878590fa99417288d5532b))

- **health**: Treat EC2 connectivity failures as degraded, gate a sole provider's readiness ([`863d81f`](https://github.com/finos/open-resource-broker/commit/863d81f0fea8100f42e4a7e3dc5500a44b1a5bef))

- **infrastructure**: Deliver storage events published from sync repository code ([`a583980`](https://github.com/finos/open-resource-broker/commit/a583980666c0691434577f9ddda4c71ba23765fb))

- **infrastructure**: Restrict file permission changes to owner only ([`c46ead5`](https://github.com/finos/open-resource-broker/commit/c46ead5a94f15fd7c169b80717eb1125e8712147))

- **k8s**: Audit pod templates of workloads, check pod-level security context, validate request IDs and machine names ([`85ba9ac`](https://github.com/finos/open-resource-broker/commit/85ba9ac3b95f4a0d1fa48f6ed9a8327e755eb8d0))

- **k8s**: Use the injected logger in capability service ([`7755fe3`](https://github.com/finos/open-resource-broker/commit/7755fe392e47d16a6099b0b33a5a154771826b35))

- **k8s-legacy**: Let KeyboardInterrupt and SystemExit propagate from event backends ([`fb737bf`](https://github.com/finos/open-resource-broker/commit/fb737bfabcaeeace0e90ef6fd23eaaa87685e560))

- **logging**: Make security audit trail attributable and level-independent ([`b4df6b5`](https://github.com/finos/open-resource-broker/commit/b4df6b51a94e95bb46935b8ed90d0882bf2d549a))

- **machine**: Persist status change from immutable aggregate ([`a295e51`](https://github.com/finos/open-resource-broker/commit/a295e511c58be78a81b89597e2d6cd6dd67187cb))

- **mcp**: Accept null for optional tool args, harden validate output, tidy docs ([`fb4622e`](https://github.com/finos/open-resource-broker/commit/fb4622e480903a5c09bfb21e5880e896ca7423e8))

- **mcp**: Make the mcp extra a true optional dependency ([`3c10ee7`](https://github.com/finos/open-resource-broker/commit/3c10ee7828391d3df9f5c84e488f4100cfc49115))

- **mcp**: Require authentication on the Streamable HTTP transport ([`9695c2b`](https://github.com/finos/open-resource-broker/commit/9695c2bd1f9d554c872495d455dc86d2e1fd3ad6))

- **orchestration**: Bound --wait polling by true wall-clock time ([`a60f0a3`](https://github.com/finos/open-resource-broker/commit/a60f0a3332179ad22e76df295807dafdc158bf8e))

- **orchestration**: Tolerate transient sync errors in --wait polling ([`58d546c`](https://github.com/finos/open-resource-broker/commit/58d546c9c87a88ded0d5d1ff36fb83230bced5e6))

- **providers**: Consolidate ProviderOperationType onto the domain OperationType enum ([`884a9b6`](https://github.com/finos/open-resource-broker/commit/884a9b6c5dfd707a1304aa82e4cfba03a18eb79a))

- **queries**: Repair bulk template and machine retrieval ([`af79d5b`](https://github.com/finos/open-resource-broker/commit/af79d5bd2ed58451beb1a8ed504a743561bbfc8a))

- **scheduler**: Align Windows host factory and Slurm scripts with their shell siblings ([`ef386a6`](https://github.com/finos/open-resource-broker/commit/ef386a69bd9c220f93481662c318f6c5bae1747b))

- **sdk**: Align TypeScript with ts-jest's supported range ([`bdfc474`](https://github.com/finos/open-resource-broker/commit/bdfc474e0f447bb3e4946e916636ffa885b42c51))

- **slurm**: Allow plain HTTP to slurmrestd on loopback addresses ([`7477f3a`](https://github.com/finos/open-resource-broker/commit/7477f3ad6bc3661bb8bfaa3f79a5d4d0e564fd09))

- **slurm**: Avoid CodeQL non-iterable false positive in enum consolidation test ([`5a2c54e`](https://github.com/finos/open-resource-broker/commit/5a2c54e56446d085b135626acabba6e375ed7180))

- **slurm**: Document trusted-host expectation and reject plain http for slurmrestd ([`b79869d`](https://github.com/finos/open-resource-broker/commit/b79869d1eefb1821a720571e4c5d502349a00f7c))

- **slurm**: Expand SLURM bracket hostlists in resumeProgram.sh API mode ([`26a3578`](https://github.com/finos/open-resource-broker/commit/26a35783aa61d5fb5ccdb3ff1dc93b8c48c69fa5))

- **slurm**: Expose expand_node_range via SchedulerPort instead of a direct infra import ([`79f1ad7`](https://github.com/finos/open-resource-broker/commit/79f1ad7fb70d58675f56bb0fad77fd52a29ee0c7))

- **slurm**: Resolve resume templates from the node's SLURM partition ([`d6957b1`](https://github.com/finos/open-resource-broker/commit/d6957b1ff32872e0e4de5f85419f426d59e2137e))

- **slurm**: Use injected LoggingPort instead of logging.getLogger ([`4f977f6`](https://github.com/finos/open-resource-broker/commit/4f977f698e257cb7ecbbafe25274d652dcdc1b50))

- **slurm**: Validate and quote slurm_conf_path before cloud-init interpolation ([`3d06333`](https://github.com/finos/open-resource-broker/commit/3d06333ddbc78a88bb94422768cc6f05693e4ace))

- **sse**: Resync reconnects whose cursor predates a server restart ([`552df21`](https://github.com/finos/open-resource-broker/commit/552df213c2842fd4dd268643b33609cc576f3001))

- **sse**: Stop emitting the history/live overlap event twice ([`26dded7`](https://github.com/finos/open-resource-broker/commit/26dded7a05e36247bf3fd806e716b330535c1a13))

- **sse**: Transmit event seq id so reconnects replay missed events ([`d5ce3cf`](https://github.com/finos/open-resource-broker/commit/d5ce3cf092bf3db83a546928479e74dfec0c8120))

- **test**: Make concurrent workflow tests thread-safe ([`cda12e1`](https://github.com/finos/open-resource-broker/commit/cda12e15a9aced72b1d92166946983b793a5b80a))

- **ui**: Refresh row counts and progress on live status events ([`6d68089`](https://github.com/finos/open-resource-broker/commit/6d680895c6307d89378b134af2a45c7a9b00bb9d))

- **ui**: Stop the dashboard escalating every browser session to admin ([`3db69a3`](https://github.com/finos/open-resource-broker/commit/3db69a33736cd348c0205ca645bf2b3363e74f97))

### Build System

- Build the SPA explicitly in the versioned build too ([`7a6c9c7`](https://github.com/finos/open-resource-broker/commit/7a6c9c7f0bb5c79cc40b76fd10ce48812e27accb))

- Build the SPA explicitly instead of inside the editable install during make build ([`7a9ad8a`](https://github.com/finos/open-resource-broker/commit/7a9ad8aa0d9b467a420dd6787ef98dc14eea6c8e))

- Install only build dependencies for the wheel build ([`28879c3`](https://github.com/finos/open-resource-broker/commit/28879c361a899d341ee7219a59abad80f47c042f))

- Log per-phase timings for the wheel and SPA build ([`f13c4bd`](https://github.com/finos/open-resource-broker/commit/f13c4bd6251b61c34c92b57c3011b60778eb882b))

- Mirror setuptools into the dev pip-compat shim ([`7b3290c`](https://github.com/finos/open-resource-broker/commit/7b3290c6f8f06a66304b962d69738ef82cc25960))

- Rebuild the UI workspace when the Reflex version changes ([`eb500d9`](https://github.com/finos/open-resource-broker/commit/eb500d9bd072d34713ce2c1030fc913e7393ff4f))

- Switch Python dependency updates to the uv ecosystem and add the TypeScript SDK ([`ea7267b`](https://github.com/finos/open-resource-broker/commit/ea7267b79a59ed65c00fdafea4d0dfa5ba232530))

- Use reflex's own export output instead of rebuilding the SPA ([`d9279e7`](https://github.com/finos/open-resource-broker/commit/d9279e79b808ec686c680a4c9ca9167fa48b0cbd))

- **container**: Remove pip/setuptools/wheel from the runtime image, record no-fix Debian CVEs ([`919a586`](https://github.com/finos/open-resource-broker/commit/919a5866e213e8f256d932f079c5121123be455c))

- **deps**: Bump the MCP SDK to the 2.x line ([`4361fd0`](https://github.com/finos/open-resource-broker/commit/4361fd0f0ab2b989c063e70ba0edf015d681f5b3))

- **deps**: Drop stray SBOM artifact, bump esbuild, add SDK dependabot coverage ([`f081b5a`](https://github.com/finos/open-resource-broker/commit/f081b5af7eb6a114294cbe5be50d45fe367060c4))

- **deps**: Make the JVM SDK builds and Dependabot grouping survive version bumps ([`21113b1`](https://github.com/finos/open-resource-broker/commit/21113b1806dbbf95ec5e9615090f766a52ed6b49))

- **deps**: Replace safety with pip-audit for dependency auditing ([`a4b53ca`](https://github.com/finos/open-resource-broker/commit/a4b53ca31eddbeaa9c44a522cbd1421226f6dcb9))

- **mcp**: Add the official Model Context Protocol SDK as an optional dependency ([`08143ea`](https://github.com/finos/open-resource-broker/commit/08143eaede5b58a7ccd7532c760010d639152707))

- **sdk**: Stop committing Gradle wrapper binaries ([`440d5f0`](https://github.com/finos/open-resource-broker/commit/440d5f08dd06e014f738b184a6fb2c9a85d7f6d3))

- **security**: Remove Bandit now that ruff covers its findings ([`5e9e6a4`](https://github.com/finos/open-resource-broker/commit/5e9e6a46221304ccbe819aa2aecbc7cca5cff232))

### Chores

- Add a research label for design spikes ([`8e8b5a4`](https://github.com/finos/open-resource-broker/commit/8e8b5a47d8c095dd90eb1a92352f4ab404c62c82))

- Add a Security Insights file ([`acbf44e`](https://github.com/finos/open-resource-broker/commit/acbf44e5287f74a93ed14a3b5e24465136c81aec))

- Bump AWSSDK.Core and 4 others ([`268d0a4`](https://github.com/finos/open-resource-broker/commit/268d0a462c294f339e8200b67a237867020bb4e0))

- Bump AWSSDK.Core and xunit.runner.visualstudio ([`368dfc4`](https://github.com/finos/open-resource-broker/commit/368dfc4942707d24128778338e6ce8812e9856e0))

- Bump the csharp-all group with 3 updates ([`409b885`](https://github.com/finos/open-resource-broker/commit/409b885e85180e226de3d7a1a38126bd3f451e4d))

- Bump the csharp-minor-patch group with 1 update ([`8bcbc5c`](https://github.com/finos/open-resource-broker/commit/8bcbc5cb9526e0dd7dd19381c0e9f128bf4adca6))

- Bump the csharp-minor-patch group with 1 update ([`8ba8722`](https://github.com/finos/open-resource-broker/commit/8ba872251c4784c4f92b0d1739f17f56162a7150))

- Expand the label taxonomy and sync it to the repository ([`e471348`](https://github.com/finos/open-resource-broker/commit/e47134863fbae0c023a545f5c1e21563d06595cd))

- Ignore local CycleCloud credential file ([`bd39a3c`](https://github.com/finos/open-resource-broker/commit/bd39a3c6187c7917efec23a856d7cae5b0510ec3))

- Move azure-mgmt-resource-subscriptions off the beta pin ([`41cb53d`](https://github.com/finos/open-resource-broker/commit/41cb53d87eb51df3cba44b0096335920102d7d47))

- Move the AWS history report tool under dev-tools ([`750bc9f`](https://github.com/finos/open-resource-broker/commit/750bc9f20284197f3b49070f3c0fe189dc1044b4))

- Relocate HostFactory reference docs and drop dead dev env script ([`72b93d9`](https://github.com/finos/open-resource-broker/commit/72b93d90823a059ad6a229e735008d8e08f1d79f))

- Remove dead code, clear bootstrap lint, fix inaccurate docstrings ([`d8190c9`](https://github.com/finos/open-resource-broker/commit/d8190c94a7b6b8877655d98d2857da207aab82a8))

- Remove dead pragma/noqa comments from Kubernetes provider code ([`be90ca4`](https://github.com/finos/open-resource-broker/commit/be90ca4824e82f83e2afcadd098e98c43fd4d1f8))

- Remove the k8s-legacy license scan and the standalone requirements checker ([`aa0ea2c`](https://github.com/finos/open-resource-broker/commit/aa0ea2ce1f3e472e92708a27e79c0f2fb20df105))

- Remove the unused awscpinst directory ([`79092b4`](https://github.com/finos/open-resource-broker/commit/79092b4060ed31094f7c1bf0ff536143045c58dd))

- Remove unused k8s-legacy constraints.txt ([`20301fa`](https://github.com/finos/open-resource-broker/commit/20301fa97cf1a4b790dfd05ada681c7098754c78))

- **azure**: Remove empty resilience placeholder package ([`ab8d859`](https://github.com/finos/open-resource-broker/commit/ab8d859aba1a11cf98b3a78e4cb2422dd5f6602c))

- **ci**: Run TypeScript SDK CI on current Node releases ([`be414c5`](https://github.com/finos/open-resource-broker/commit/be414c5e0ee0bfaa6109d30e4e39a3ee1ba27d8a))

- **codeql**: Exclude generated migrations and drop ineffective suppression comments ([`2190aa6`](https://github.com/finos/open-resource-broker/commit/2190aa671eb9d4af79123202f749c94b08691f71))

- **deps**: Bump @aws-sdk/credential-providers ([`d1cccf8`](https://github.com/finos/open-resource-broker/commit/d1cccf88915b12511afc8605e2176f7265cc832c))

- **deps**: Bump @aws-sdk/credential-providers ([`17e14ec`](https://github.com/finos/open-resource-broker/commit/17e14ec8504bfe933c332fbc2b1b578ecb9d5575))

- **deps**: Bump @aws-sdk/credential-providers ([`e5812de`](https://github.com/finos/open-resource-broker/commit/e5812dec620c0b9229c5f4196a223873c46ba1c5))

- **deps**: Bump aiohttp from 3.14.3 to 3.14.4 ([`56741eb`](https://github.com/finos/open-resource-broker/commit/56741eb7b39d351b54a8c2b4e3a6e4ad93c64357))

- **deps**: Bump axios from 1.18.1 to 1.20.0 in /sdk/typescript ([`8110d0c`](https://github.com/finos/open-resource-broker/commit/8110d0c5e42cf7d53c09b9a1fa5ba1d39d85ec19))

- **deps**: Bump boto3 ([`9e49408`](https://github.com/finos/open-resource-broker/commit/9e49408c9935ec103a05cf3ac33f55a5768c7d82))

- **deps**: Bump boto3 ([`8858329`](https://github.com/finos/open-resource-broker/commit/8858329d79eef07b4597b999342bfe4c2d9d0274))

- **deps**: Bump brace-expansion in /sdk/typescript ([`52ff8aa`](https://github.com/finos/open-resource-broker/commit/52ff8aaa9cce29b7352059c128e5cd06d2aa2789))

- **deps**: Bump certifi from 2026.7.22 to 2026.10.19 ([`32caf77`](https://github.com/finos/open-resource-broker/commit/32caf77d4289e1be35e5fc99939d543bbfd3d037))

- **deps**: Bump com.fasterxml.jackson:jackson-bom ([`8fe1663`](https://github.com/finos/open-resource-broker/commit/8fe16630a2e0312139342135f50b72e4b6e83810))

- **deps**: Bump cryptography from 50.0.0 to 50.0.2 ([`89c90d0`](https://github.com/finos/open-resource-broker/commit/89c90d02453da2fcdeae3e3eb3fa32c797e6975e))

- **deps**: Bump follow-redirects in /sdk/typescript ([`7611c5a`](https://github.com/finos/open-resource-broker/commit/7611c5a000f0e1bc1ee7bf1c9d7de49178be1d96))

- **deps**: Bump mako from 1.3.12 to 1.4.2 ([`3c530b6`](https://github.com/finos/open-resource-broker/commit/3c530b6718d6b84bb6cb5e4ab811713c6175300b))

- **deps**: Bump multidict from 6.7.1 to 6.9.1 ([`aec6a9b`](https://github.com/finos/open-resource-broker/commit/aec6a9b09c0d56c2f7516cc326cc6a7063f7fcfc))

- **deps**: Bump oauthlib from 3.3.1 to 4.0.0 ([`96ec312`](https://github.com/finos/open-resource-broker/commit/96ec312ccaecbc18eb214909eaf1cbeaf9f56270))

- **deps**: Bump reflex from 0.9.7 to 0.9.12 ([`003f0d7`](https://github.com/finos/open-resource-broker/commit/003f0d726a9187a4917e3c0b67a36675ef5a2ddf))

- **deps**: Bump rich from 14.3.4 to 15.0.0 ([`fd1a471`](https://github.com/finos/open-resource-broker/commit/fd1a471362d0bfe410a625faf91322aa73bcd8c5))

- **deps**: Bump starlette from 1.3.1 to 1.7.0 ([`5487cce`](https://github.com/finos/open-resource-broker/commit/5487cced1404b95caa38d3069f0caefc788783fd))

- **deps**: Bump the aws-dependencies group with 2 updates ([`746f5a4`](https://github.com/finos/open-resource-broker/commit/746f5a4d1bf00192c700c484758a6f545be0427d))

- **deps**: Bump the aws-dependencies group with 2 updates ([`abc7cc6`](https://github.com/finos/open-resource-broker/commit/abc7cc6df38b6cc4f796424cbe248574233a45c8))

- **deps**: Bump the java-major group in /sdk/java with 5 updates ([`5ab2f17`](https://github.com/finos/open-resource-broker/commit/5ab2f17fa8fdfa7a920db2136a8f370ef69ac796))

- **deps**: Bump the java-minor-patch group across 1 directory with 5 updates ([`9476455`](https://github.com/finos/open-resource-broker/commit/94764555356dad79aca142d843072974e4a34789))

- **deps**: Bump the java-minor-patch group in /sdk/java with 4 updates ([`29322ad`](https://github.com/finos/open-resource-broker/commit/29322ad380b1e04b2b7279e6b2e0dfdb0334e8f6))

- **deps**: Bump the python-security group across 1 directory with 3 updates ([`b26539a`](https://github.com/finos/open-resource-broker/commit/b26539aa090ea09dd8830300eafabbb9e96f166f))

- **deps**: Bump the security-updates group across 1 directory with 12 updates ([`04d7cc6`](https://github.com/finos/open-resource-broker/commit/04d7cc696c8d73792e9d1f6fc3376f68a082f37a))

- **deps**: Bump the typescript-minor-patch group ([`f54465b`](https://github.com/finos/open-resource-broker/commit/f54465b7f34216b6b78bb466d0ac2f66fa13fdac))

- **deps**: Bump the typescript-minor-patch group across 1 directory with 4 updates ([`5e7849e`](https://github.com/finos/open-resource-broker/commit/5e7849e7d7c4c0c02617cd388c0091891bb4c395))

- **deps**: Bump undici ([`833a019`](https://github.com/finos/open-resource-broker/commit/833a019ea954394094d83f690cd7d24f11d4433b))

- **deps**: Bump undici ([`4a0b161`](https://github.com/finos/open-resource-broker/commit/4a0b1613f52aa6578d2d1aeaae5b3181b1aedbe4))

- **deps**: Bump undici ([`8f03cd4`](https://github.com/finos/open-resource-broker/commit/8f03cd4dafea8fc4e53fa980635212e7679fb822))

- **deps**: Group Dependabot updates and unpin apt packages ([`5c988d5`](https://github.com/finos/open-resource-broker/commit/5c988d5711ef33cf5a8dabbd412bf24903fc56eb))

- **deps**: Monthly dependency maintenance ([`c40e058`](https://github.com/finos/open-resource-broker/commit/c40e058102386fb6ead30ba6483a0bc2971598eb))

- **deps**: Monthly dependency maintenance ([`27964a5`](https://github.com/finos/open-resource-broker/commit/27964a5c56a9b35b03308880580c61244207effc))

- **deps**: Update uv.lock after dependabot changes ([`53aaaa4`](https://github.com/finos/open-resource-broker/commit/53aaaa4d7b459fa2bfff2a5bc16cb0054cccd2a9))

- **deps**: Update uv.lock after dependabot changes ([`f619aef`](https://github.com/finos/open-resource-broker/commit/f619aefc8c80f7c822982a26215129618c0df34c))

- **deps-dev**: Bump handlebars from 4.7.9 to 4.7.10 in /sdk/typescript ([`527a029`](https://github.com/finos/open-resource-broker/commit/527a0295947669f68d8963058db24340e74e2fcf))

- **deps-dev**: Bump jest and @types/jest in /sdk/typescript ([`235d783`](https://github.com/finos/open-resource-broker/commit/235d7830228a394256254e9051986ccc14e70efc))

- **deps-dev**: Bump pre-commit from 4.6.1 to 4.6.2 ([`0e2ee61`](https://github.com/finos/open-resource-broker/commit/0e2ee61800b4c3b9cc1675d1f18310fd6bd491e1))

- **deps-dev**: Bump pyright from 1.1.411 to 1.1.414 ([`96cbf8b`](https://github.com/finos/open-resource-broker/commit/96cbf8bf2f6608203940b4a1310d6e694c0a60b8))

- **deps-dev**: Bump ruff from 0.16.1 to 0.16.9 in the dev-tools group ([`a71bf45`](https://github.com/finos/open-resource-broker/commit/a71bf45e246bbbc1a26ff9abe17aba7be64ae1ea))

- **deps-dev**: Bump ruff from 0.16.9 to 0.16.10 in the dev-tools group ([`fe8c56e`](https://github.com/finos/open-resource-broker/commit/fe8c56e70dd2c0af09c16c3ad744e50c328f92c0))

- **deps-dev**: Bump the testing-tools group with 4 updates ([`f5b628f`](https://github.com/finos/open-resource-broker/commit/f5b628f9c0c290294cd6cd3e81d61491128e78cf))

- **deps-dev**: Bump ts-jest ([`c40409a`](https://github.com/finos/open-resource-broker/commit/c40409a19abcadc94ead904eb0c663bad20c1609))

- **deps-dev**: Bump tsup ([`6df943a`](https://github.com/finos/open-resource-broker/commit/6df943a18f64c8a88dbdb124eb44a8d65b050b57))

- **deps-dev**: Bump typescript from 5.9.3 to 7.0.2 in /sdk/typescript ([`dcd6cfb`](https://github.com/finos/open-resource-broker/commit/dcd6cfbef9ad043d047bfce0b8b809b0e75e0c0c))

- **deps-dev**: Bump virtualenv ([`0d8e62e`](https://github.com/finos/open-resource-broker/commit/0d8e62ef1c30d0667eae434e75d33515deba82de))

- **deps-dev**: Bump virtualenv from 21.14.4 to 21.14.9 ([`2073ef5`](https://github.com/finos/open-resource-broker/commit/2073ef5596aa5e0d02bf5a9461ef03ebdca1f441))

- **deps-dev**: Bump werkzeug from 3.1.8 to 3.1.9 ([`e85d55d`](https://github.com/finos/open-resource-broker/commit/e85d55da2de34f8f72e4271a677b3b1d2474b676))

- **dev-tools**: Close request database file and document skipped cells in visualiser ([`2151845`](https://github.com/finos/open-resource-broker/commit/215184566182eb7b4ff31ce356c30c95b096bf7c))

- **gcp**: Declare google-api-core in the gcp optional extra ([`23fc61b`](https://github.com/finos/open-resource-broker/commit/23fc61bfa4b75c76f1ed437ecc85bc8f63a26105))

- **quality**: Require justification for getattr in Azure and Google Cloud providers ([`6547782`](https://github.com/finos/open-resource-broker/commit/6547782c5d0bd327e18f4427142c606d54367452))

- **sdk**: Add liveness/readiness operations to language SDKs ([`1cba87e`](https://github.com/finos/open-resource-broker/commit/1cba87e27ad76cb04ee39ca0d95e0399dac9e160))

- **sdk**: Regenerate OpenAPI spec for liveness/readiness endpoints ([`7637a02`](https://github.com/finos/open-resource-broker/commit/7637a0266d86af8b4ef4787e3c616528a135f185))

- **sdk**: Regenerate OpenAPI spec for SSE reconnect semantics ([`f385c5e`](https://github.com/finos/open-resource-broker/commit/f385c5ebb55305a617cb86d31ef5acfc59307540))

- **sdk**: Regenerate OpenAPI spec for the discovery endpoint ([`e1d0a70`](https://github.com/finos/open-resource-broker/commit/e1d0a70779ba908a17f1d3daf309a160f676b2af))

- **sdk**: Regenerate OpenAPI spec for wait mode and config-set persist ([`f4af7fe`](https://github.com/finos/open-resource-broker/commit/f4af7fe12ff1b41357b75f7fea1a98f86d9e345e))

- **sdk**: Require Node.js 22 and test on 22, 24 and 26 ([`bf9d757`](https://github.com/finos/open-resource-broker/commit/bf9d757a26a43f38638fc1d419190966c0c74118))

- **sdk**: Update test scripts for Jest 30 ([`e936e00`](https://github.com/finos/open-resource-broker/commit/e936e00532ba4d3e7e7e5fe50b8cecf5acbf4464))

- **slurm**: Move the mock server under tests, align with main, and address code scanning findings ([`e28cca0`](https://github.com/finos/open-resource-broker/commit/e28cca04e7f59111a4052f345bd3d35dc0c118b3))

### Continuous Integration

- Add FINOS license category gates for Python and TypeScript runtime deps ([`b7e4f82`](https://github.com/finos/open-resource-broker/commit/b7e4f82ecfbbc1b608c5fad5154110a919c8386c))

- Add weekly audit for stale security exceptions ([`894e935`](https://github.com/finos/open-resource-broker/commit/894e935d3b3f18f88a6a83d0854eb29dad445bf2))

- Cache the SPA's frontend dependencies in wheel builds ([`ba8f41b`](https://github.com/finos/open-resource-broker/commit/ba8f41be52fc9b72ece4b899ab35f2465d645c04))

- Clarify why pull request checks run without a paths filter ([`751e513`](https://github.com/finos/open-resource-broker/commit/751e513a261c7ce4eb82627a04873740322f6162))

- Confine App credentials to the release job and make formatting suggest-only ([`32e4fe4`](https://github.com/finos/open-resource-broker/commit/32e4fe4a6f8283c4b686c8cda012641818c01e33))

- Evaluate SPDX expressions in the runtime license gate ([`8d4cf28`](https://github.com/finos/open-resource-broker/commit/8d4cf28e5e69dbd22e553ffeee73d691df0baf54))

- Fix the SPA frontend cache key to survive the build it wraps ([`e1c781c`](https://github.com/finos/open-resource-broker/commit/e1c781cc87ccc863e775f19c5c6340a0ca73dfeb))

- Make security and SDK checks report on every PR ([`6351ac3`](https://github.com/finos/open-resource-broker/commit/6351ac3234a43bee7ebf373a26ea2b32cc5429d0))

- Migrate Trivy ignore file to YAML with expiring exceptions ([`7ee9473`](https://github.com/finos/open-resource-broker/commit/7ee9473c254acdb0dae11e451ca1f30e2574bc92))

- Pass untrusted workflow inputs through environment variables ([`abaf341`](https://github.com/finos/open-resource-broker/commit/abaf3412ee86808b6728746c140c31a4ac5dbcfa))

- Rebuild the cached virtualenv when the runner Python changes ([`520497d`](https://github.com/finos/open-resource-broker/commit/520497d1cc399422ad9aea539d85d5fd3b9bd5bf))

- Recognise common BSD license spellings in the runtime license gate ([`a5dad43`](https://github.com/finos/open-resource-broker/commit/a5dad4314c01bfce7f345186e4cb721213824c8d))

- Remove the legacy dependency maintenance workflow ([`4fe7015`](https://github.com/finos/open-resource-broker/commit/4fe7015776ba87c09a79038e9f58692445d9e805))

- Report required security checks on every PR and fix Dependabot blockers ([`3225be6`](https://github.com/finos/open-resource-broker/commit/3225be60d5303410c59c852a1c5282e71bb11c34))

- Run security scanning when its reusable workflow changes ([`8e23179`](https://github.com/finos/open-resource-broker/commit/8e23179ce689484990d1e621598cd38aa8a013a6))

- Run security scanning when the license gate or Trivy ignore file changes ([`d2e0af5`](https://github.com/finos/open-resource-broker/commit/d2e0af5e6e3bbc0eaf6d699385e45386cee46e91))

- Run tests and quality checks on every pull request ([`108ba02`](https://github.com/finos/open-resource-broker/commit/108ba02a1a3d2cffcaf3a97b3b984a745e495406))

- Self-warming dependency cache without a priming gate ([`0f407cf`](https://github.com/finos/open-resource-broker/commit/0f407cf09eccac6825b49976085952ca61623b6e))

- Skip auto-format push-back for dependabot PRs ([`6fc667e`](https://github.com/finos/open-resource-broker/commit/6fc667e98fc371186c909af1ef5211aa4ad411d3))

- Trigger workflows ([#257](https://github.com/finos/open-resource-broker/pull/257), [`616ae6b`](https://github.com/finos/open-resource-broker/commit/616ae6bbad0240389071b6f57c8a7867bf15d2a1))

- Use valid SPDX identifiers in the license allowlists ([`21bd73a`](https://github.com/finos/open-resource-broker/commit/21bd73abba6723dac358dbeb4b9f77e38b3c475e))

- Validate OSV advisory IDs before querying the API ([`94f6c43`](https://github.com/finos/open-resource-broker/commit/94f6c4393bc4cb73eaee816a80c598431ecd1c61))

- **containers**: Build the wheel once and share it across Python versions ([`e49eb88`](https://github.com/finos/open-resource-broker/commit/e49eb888b8f9d03a286df39ca9435d1430c97e6c))

- **containers**: Run once per push to main ([`5c6b73b`](https://github.com/finos/open-resource-broker/commit/5c6b73b5bb4c8d088d1507c11e568ca86032740a))

- **containers**: Run the container build when wheel build scripts change ([`5154a43`](https://github.com/finos/open-resource-broker/commit/5154a43be2cb36166df254b82c0737de5260eec4))

- **deps**: Auto-merge grouped minor and patch updates after CI passes ([`2d0819e`](https://github.com/finos/open-resource-broker/commit/2d0819e6f4b80a4fbc2c6879a37583cc3e41f8a1))

- **deps**: Batch weekly dependency updates per ecosystem ([`b46942b`](https://github.com/finos/open-resource-broker/commit/b46942b8dbae358abd898aa9c7f1cf23746d083a))

- **deps**: Bump the github-actions group across 1 directory with 16 updates ([`fcd2b21`](https://github.com/finos/open-resource-broker/commit/fcd2b21e4f4afa172c76cb82ca8de7b788e57a58))

- **deps**: Bump the github-actions group with 14 updates ([`4d374b4`](https://github.com/finos/open-resource-broker/commit/4d374b41cd94cd441b19fb69998567d8323f5b2d))

- **deps**: Bump the github-actions group with 6 updates ([`972781c`](https://github.com/finos/open-resource-broker/commit/972781c90d8c0fc75d1e56bc0eaa64e32506ab61))

- **deps**: Bump the github-actions-all group with 9 updates ([`343a786`](https://github.com/finos/open-resource-broker/commit/343a7860dfd71941d02b1b90cae29cc1d8b0260a))

- **deps**: Bump the github-actions-minor-patch group across 1 directory with 8 updates ([`2b54848`](https://github.com/finos/open-resource-broker/commit/2b548483c4c2c5c5de2eac75938fad98f7e611d0))

- **deps**: Bump the github-actions-minor-patch group with 2 updates ([`528a583`](https://github.com/finos/open-resource-broker/commit/528a583957e4da421c9cb91058f545f92fa3f35d))

- **deps**: Bump the npm_and_yarn group across 1 directory with 4 updates ([`3595155`](https://github.com/finos/open-resource-broker/commit/3595155e559b987491865350125afc906de1915a))

- **deps**: Bump undici ([`0212db7`](https://github.com/finos/open-resource-broker/commit/0212db7b3d89880102b35cd9be2b0fec86514c29))

- **deps-dev**: Bump nltk in the uv group across 1 directory ([`231d884`](https://github.com/finos/open-resource-broker/commit/231d884fd8e320f7f1e04beab1a5b722ec42d62c))

- **docs**: Pass the workflow ref through the environment ([`32d00e5`](https://github.com/finos/open-resource-broker/commit/32d00e5afc04ffcf1287d689ada65eecdf7fb920))

- **package-testing**: Build the wheel once and share it ([`565af16`](https://github.com/finos/open-resource-broker/commit/565af16c98616f4f12c0427f5726a1ede3f6e8e4))

- **sdk**: Use Node 22 for npm publish so OIDC trusted publishing works ([`2658e03`](https://github.com/finos/open-resource-broker/commit/2658e03294fd0539bd03007b06dd106510a5c44b))

- **security**: Enable ruff flake8-bandit (S) rules for src ([`5c84f8d`](https://github.com/finos/open-resource-broker/commit/5c84f8d83a25bc4db19fcd7730c324b876de6237))

### Documentation

- Add a vulnerability disclosure policy and point contributors at the issue forms ([`4ca2e0d`](https://github.com/finos/open-resource-broker/commit/4ca2e0d11669f78c27cc620627d3187d4ddc4efb))

- Add Azure and Google Cloud provider guides ([`f181a2f`](https://github.com/finos/open-resource-broker/commit/f181a2fba37d0adaaf26cef0421cf4ad6a8cb50c))

- Add slurm scheduler integration documentation ([`04e95e9`](https://github.com/finos/open-resource-broker/commit/04e95e9454ee3e2b356b2decdf5b2289eb65ac18))

- Describe SDK and provider support without counts ([`970d429`](https://github.com/finos/open-resource-broker/commit/970d429aa5da688ad5556664ed61f0659fbe89af))

- Describe supported providers and schedulers accurately ([`05de963`](https://github.com/finos/open-resource-broker/commit/05de963e796880c3b0260112a3d5a4a872940864))

- Describe the provider plugin architecture across all providers ([`4fecdcf`](https://github.com/finos/open-resource-broker/commit/4fecdcf8ddc0e1add3c94384310fcdc1fb6585ae))

- Document the single Google Cloud identity per ORB process ([`d161a2f`](https://github.com/finos/open-resource-broker/commit/d161a2f5643b51cdf802ddf68c07f5e60cdf6549))

- Fix MicroVM IAM guidance and add sizing/networking sections ([`6b6c2f3`](https://github.com/finos/open-resource-broker/commit/6b6c2f3b1cdb253370e3ccf6c10ddb59624fedff))

- Link provider guides, group features, and align product naming ([`8fc9234`](https://github.com/finos/open-resource-broker/commit/8fc9234ecdf4baaa72f2a1b35a843572b0fbf808))

- Shrink the README demo animation ([`c52c42b`](https://github.com/finos/open-resource-broker/commit/c52c42bbc792be0c2e57ea6b41ecffbfaf6d05ba))

- Update README, CHANGELOG, config examples, and add mock slurmrestd server ([`7ed17d6`](https://github.com/finos/open-resource-broker/commit/7ed17d6b4fee48354bbe8e212a6697df541f8b37))

- Use the official Slurm product name ([`652cea2`](https://github.com/finos/open-resource-broker/commit/652cea2deebf175159c1e4a2d0e29f0d9386868c))

- **cli**: Standardize help text across all commands ([`f6233c6`](https://github.com/finos/open-resource-broker/commit/f6233c6e7a76b0fc15affaa9254fe73feef6ef92))

- **config**: Explain intentional temp-file cleanup fallback ([`5109a6e`](https://github.com/finos/open-resource-broker/commit/5109a6eb584d34db6bb208a3f3210bbf1ab4a6f3))

- **providers**: Document the four AWS EC2 provisioning types ([`8084fb2`](https://github.com/finos/open-resource-broker/commit/8084fb2b33d8cce2db8d90208f6ff565cd8d0eb9))

### Features

- Add Azure provider support ([`1e0ce46`](https://github.com/finos/open-resource-broker/commit/1e0ce4685e798a0fc78946b0934f362190b99228))

- Add GCP provider support ([#257](https://github.com/finos/open-resource-broker/pull/257), [`616ae6b`](https://github.com/finos/open-resource-broker/commit/616ae6bbad0240389071b6f57c8a7867bf15d2a1))

- Add node name passthrough and provider tagging for slurm integration ([`88ebd5b`](https://github.com/finos/open-resource-broker/commit/88ebd5b49fde6e207a20a4279c0fdd1c936494c7))

- Add provider, scheduler, storage and interface context to issue forms ([`e51aec5`](https://github.com/finos/open-resource-broker/commit/e51aec55cd0b4474cc9924f4b7f7bc582825c9fe))

- Add slurm node mapper and bootstrap for cloud node lifecycle ([`c7100c5`](https://github.com/finos/open-resource-broker/commit/c7100c5c8b54c56ad9291ee275d56fac40ee4176))

- Add slurm ResumeProgram and SuspendProgram hook scripts ([`9adb451`](https://github.com/finos/open-resource-broker/commit/9adb451b121c0de15fa5738940c435cf92818a47))

- Add slurm scheduler registration and type scaffolding ([`5edca94`](https://github.com/finos/open-resource-broker/commit/5edca94f5e2b6997741ef6ee1c3b6f943e4f799e))

- Add slurm scheduler strategy with field mappings and response formatting ([`9d79fd3`](https://github.com/finos/open-resource-broker/commit/9d79fd3578a4919f75d9ff88930866af8775aef0))

- Add slurmrestd REST client and CLI fallback adapter ([`fef39a7`](https://github.com/finos/open-resource-broker/commit/fef39a78561b922da6e4d2a1fed4796309d90b4a))

- Better orb init support for azure/gcp ([`0a62cf7`](https://github.com/finos/open-resource-broker/commit/0a62cf77ac8e5a67ff09c89a7b5fe327c3d1473a))

- Expose display names in provider, scheduler and storage registrations ([`576ed40`](https://github.com/finos/open-resource-broker/commit/576ed4088ec13c4a4f247073e1b7c7c8a10811d7))

- Extend --wait blocking mode to request status, SDK, and REST ([`d207d9b`](https://github.com/finos/open-resource-broker/commit/d207d9b91b7bae1987d01c3b889a45ad0e7c8330))

- **api**: Add /livez and /readyz probe endpoints ([`ba5d6b6`](https://github.com/finos/open-resource-broker/commit/ba5d6b662b8c41495156406060d5c88cb936a737))

- **api**: Add AWS resource discovery endpoint ([`8ca8c07`](https://github.com/finos/open-resource-broker/commit/8ca8c0725ecfc321ac94f9d36a894cca5519ee6f))

- **api**: Add structured audit logging for authentication events ([`bd14aa2`](https://github.com/finos/open-resource-broker/commit/bd14aa2b5bd47207ad19e7c4c2d05f6e13baa4f2))

- **api**: Enforce HTTPS with redirect and configurable HSTS ([`e4c86fb`](https://github.com/finos/open-resource-broker/commit/e4c86fbfc7f5970f0659593d31260e37b6dde69a))

- **auth**: Centralise authorization claim extraction across JWT strategies ([`e159e39`](https://github.com/finos/open-resource-broker/commit/e159e39f25621fc9ad167571f300a4d6f956ffc8))

- **azure**: Add start/stop instance operations; document per-machine cleanup and health as unsupported ([`3be8c8f`](https://github.com/finos/open-resource-broker/commit/3be8c8fa01fe957ac772eab8f82907c72ac512f1))

- **config**: Persist 'config set' edits to disk ([`91bee35`](https://github.com/finos/open-resource-broker/commit/91bee3539375e9ef13b9cdd42f6046246dca9d51))

- **interface**: Add provider and single-machine operations to the catalog ([`edbbcbe`](https://github.com/finos/open-resource-broker/commit/edbbcbedb4030587c819584e8ff04af4a0b2ba56))

- **interface**: Route interfaces through a shared operation catalog ([`327a796`](https://github.com/finos/open-resource-broker/commit/327a796dd27354a422c2e658a31d653057b5b133))

- **machine**: Add machine health query with stored and live-refresh paths ([`911bdb6`](https://github.com/finos/open-resource-broker/commit/911bdb6e7c705c13fb2b331e95a60f5436f3f1bd))

- **machine**: Perform real provider teardown on resource cleanup ([`e57d37b`](https://github.com/finos/open-resource-broker/commit/e57d37bdfe0074a987f4271360e32c77afa29a66))

- **mcp**: Add a catalog-driven server on the official MCP SDK ([`3f06848`](https://github.com/finos/open-resource-broker/commit/3f06848ab16719ba0a8b5adae7f9eb8ed1975376))

- **mcp**: Port the catalog server to the 2.x SDK handler API ([`9a89a5b`](https://github.com/finos/open-resource-broker/commit/9a89a5b3ad425fb9b35952525a0320696a501da7))

- **mcp**: Serve the catalog-driven server and retire the hand-rolled paths ([`8d4764a`](https://github.com/finos/open-resource-broker/commit/8d4764a6db3fa74969d46bd7ae14196b198951db))

- **sdk**: Add dry-run override to ORBClient ([`71294a8`](https://github.com/finos/open-resource-broker/commit/71294a84125f771c3a039093d7bb809074ff18f3))

- **sdk**: Add resource-discovery operation to all language clients ([`329e554`](https://github.com/finos/open-resource-broker/commit/329e5546e730f4b53c584b27859c8d68e6b3c30c))

- **sdk**: Complete query methods and route cleanup to the admin service ([`d30a4e7`](https://github.com/finos/open-resource-broker/commit/d30a4e761e44366ffc7055a10ab53f1dc2d01e2b))

- **ui**: Live-update request list rows via SSE ([`9c50b8b`](https://github.com/finos/open-resource-broker/commit/9c50b8b55b47ec193672cd55b0bc0c5a155a17f9))

- SLURM scheduler integration — ORB can now act as a resource provider for SLURM clusters via ResumeProgram/SuspendProgram power management hooks (dynamic slot model with batch provisioning)
- SlurmSchedulerStrategy with full SchedulerPort implementation and batch resume/suspend handlers
- Bidirectional field mapping between SLURM and ORB domain concepts
- SlurmNodeMapper for node name ↔ machine ID translation with hostlist range expansion
- slurmrestd REST client for cluster health monitoring
- CLI fallback adapter for environments without slurmrestd
- Mock slurmrestd server for local development and testing
- Comprehensive documentation: integration guide, deployment scenarios, feature mapping, supported APIs

### Performance Improvements

- **gcp**: Parallelize per-instance create and mutate in GCPSingleVMHandler ([`daa9513`](https://github.com/finos/open-resource-broker/commit/daa95131077b8405d8bd8ba0659c448c8231222f))

### Refactoring

- Remove dead, unreachable and duplicate code ([`8080a2c`](https://github.com/finos/open-resource-broker/commit/8080a2c158c49efd8d08e6bcba8476d249722d1a))

- Remove unused API request validation module ([`19c8e25`](https://github.com/finos/open-resource-broker/commit/19c8e253ca8627b649282392cdddd71c7c0b3efd))

- Tidy imports, lambdas and string concatenation ([`fb03b3a`](https://github.com/finos/open-resource-broker/commit/fb03b3a9461d8007605318d5499603ee19d45108))

- Use pass in protocol and abstract stub bodies ([`8c1e27b`](https://github.com/finos/open-resource-broker/commit/8c1e27b4c8fcc472a7090e6aa30c09b09328c793))

- **application**: Standardise orchestrator error handling ([`7a93110`](https://github.com/finos/open-resource-broker/commit/7a931107e14d7210b135494a417b9814a8ff9882))

- **arch**: Invert the application->infrastructure resilience dependency ([`b6b3547`](https://github.com/finos/open-resource-broker/commit/b6b354704731d7b30579142c21f416a0eaeb2a80))

- **aws**: Route auth clients through the shared boto config factory ([`383bda9`](https://github.com/finos/open-resource-broker/commit/383bda991fe82c64152cdd656fc7e2b6e5d45d27))

- **aws**: Route inline botocore Config through the shared factory ([`d50b23e`](https://github.com/finos/open-resource-broker/commit/d50b23e8d303bfda3ba32d145ce5a1c47d8eb8fb))

- **config**: Remove AWS vocabulary from generic config schemas ([`590cf59`](https://github.com/finos/open-resource-broker/commit/590cf59a98dd5db95f34993f0513d0d9f08bf987))

- **gcp**: Standardize the getattr justification comment format ([`9025d8e`](https://github.com/finos/open-resource-broker/commit/9025d8ebde1a5379473cbc7c687bbb7df3b0b1b5))

- **health**: Log instead of swallowing k8s config-port resolution failure ([`f28fdf8`](https://github.com/finos/open-resource-broker/commit/f28fdf80056c616c83f1e0fb867a2e3f689245c0))

- **providers**: Invert provider→application handler and native-spec deps ([`1cc2b64`](https://github.com/finos/open-resource-broker/commit/1cc2b64235b73be4c89247c532a608729c2de85d))

- **scheduler**: Use the project logger in SchedulerRegistry ([`1afb6c5`](https://github.com/finos/open-resource-broker/commit/1afb6c5244b622ad5b7ab7383f4742236cabde25))

- **sdk**: Compute CQRS parameter mapping once ([`fd42520`](https://github.com/finos/open-resource-broker/commit/fd42520cbdc0a7a14f02fdd73b680a5ef000338c))

- **slurm**: Require an injected logger in Slurm helpers ([`abd8fcb`](https://github.com/finos/open-resource-broker/commit/abd8fcbbfdf77fed3512e1faeb59d214708f639f))

- **utils**: Drop duplicate deep_merge_dicts in favor of canonical deep_merge ([`2822aba`](https://github.com/finos/open-resource-broker/commit/2822aba228609360529843c6a524a779fa8be95c))

### Testing

- Add slurm contract, integration, and parametrized test coverage ([`3cb7964`](https://github.com/finos/open-resource-broker/commit/3cb79647d55be75b88218d31506e30cd70f7c274))

- Check issue forms, labels and README against the registries ([`e0af9f8`](https://github.com/finos/open-resource-broker/commit/e0af9f80f0e8d1e147cccd011b20bb2fb620d6af))

- Clear residual pyright errors in test suite ([`b8714cb`](https://github.com/finos/open-resource-broker/commit/b8714cba897032e5f39e4e9114385f1695891d7b))

- Compare parsed hostnames instead of substring checks ([`8ccf5b5`](https://github.com/finos/open-resource-broker/commit/8ccf5b51cdf47493f2b67127b790686f50d89236))

- Cover API request validation and the CLI entry point ([`899a1fb`](https://github.com/finos/open-resource-broker/commit/899a1fbde6245b9d4f15bc9b55c0cabe56b24346))

- Cover application services and event handlers ([`ec1992d`](https://github.com/finos/open-resource-broker/commit/ec1992d5859bdb3f16d1a1eacf415ad585ab7683))

- Cover AWS provider operations, registration, strategy and storage components ([`02eed10`](https://github.com/finos/open-resource-broker/commit/02eed107538956b96bbd1d2a775b7c2af6a05329))

- Cover forwarded-proto middleware and loopback-admin token auth ([`d42b607`](https://github.com/finos/open-resource-broker/commit/d42b607e7f03b0a10516a65e55bcb5816e76506e))

- Cover infrastructure adapters, storage and registry factories ([`097524e`](https://github.com/finos/open-resource-broker/commit/097524e86a4f92c60f4537ba276809b9c1933879))

- Cover Kubernetes legacy utilities, events and schema ([`db19330`](https://github.com/finos/open-resource-broker/commit/db193300d7d878d8ef2a5fb865d884da1bba1af1))

- Cover provider base strategies and execution service ([`cf2ffce`](https://github.com/finos/open-resource-broker/commit/cf2ffcefd889101da6e85a1c8fd56164ccd2ba40))

- Cover untested command and query handlers ([`2140246`](https://github.com/finos/open-resource-broker/commit/2140246509c67448bb79c6ef9d2aae1a9a5c7195))

- Make init credential tests independent of provider extras and the host shell ([`0be5de5`](https://github.com/finos/open-resource-broker/commit/0be5de50ce824a096071dba903ae25dc7ac8ee8b))

- Mark known AWS template and legacy backup defects as expected failures ([`9764311`](https://github.com/finos/open-resource-broker/commit/9764311025b484baccde5e1162edb61b8fe4a4cb))

- Move raises out of pytest.raises blocks; drop dead else branch ([`6589925`](https://github.com/finos/open-resource-broker/commit/658992510c370f3ea1d7793e6b0c4a4f29afa7b3))

- Remove dead code in test suite ([`492fac8`](https://github.com/finos/open-resource-broker/commit/492fac868f395fb31e51936dd6a4fb143c4fea17))

- Remove dead nosec comments from test suite ([`89df43b`](https://github.com/finos/open-resource-broker/commit/89df43bfad0cce0a84f2bc92a53d6b740e0847a4))

- Rename hand-rolled Mock* test doubles to Fake* ([`a6ce167`](https://github.com/finos/open-resource-broker/commit/a6ce167b098c9bb17c0e6bea6e568eb0d952eaf6))

- Resolve static-analysis findings in tests and dev tooling ([`7cf93a0`](https://github.com/finos/open-resource-broker/commit/7cf93a04b7d66c82269181d750242dbedc3465ba))

- Satisfy the type checker in bulk-handler, k8s, and UI state tests ([`5a2533c`](https://github.com/finos/open-resource-broker/commit/5a2533cf052f76a1141cf6a23da985b7ae304cda))

- Type mock introspection call on injected logger ([`bdbcdfb`](https://github.com/finos/open-resource-broker/commit/bdbcdfb3b9ba3081a612a24f9357eee70fa7c2d7))

- **api**: End-to-end RBAC enforcement over the full auth stack ([`c335c0a`](https://github.com/finos/open-resource-broker/commit/c335c0a51727258f09da52153274ffb9e49a287a))

- **api**: Rewind discovery-cache expiry relative to monotonic clock ([`a2f36fd`](https://github.com/finos/open-resource-broker/commit/a2f36fd10c0c447aad9c5ce23fe966717ae964e8))

- **architecture**: Require justified getattr calls in every provider ([`e140272`](https://github.com/finos/open-resource-broker/commit/e140272d0b5f9339b6f0e4f1c0aa17291f886104))

- **aws**: Cover fleet cleanup at capacity 2 and document moto limits ([`e43d126`](https://github.com/finos/open-resource-broker/commit/e43d126b2d128b4d3286a25c0170589ffe53d9da))

- **aws**: Cover fleet fulfilment mapping, contract parity, retry runtime ([`d226b37`](https://github.com/finos/open-resource-broker/commit/d226b37b45d601789195eae38069dc975f9d7c71))

- **azure**: Cover spot eviction transitions and 429 throttling ([`97f2b18`](https://github.com/finos/open-resource-broker/commit/97f2b1803900574f3c85a8c36ebdb6863acc6272))

- **cli**: Assert requests-status --wait/--timeout reach the status DTO ([`154e1a3`](https://github.com/finos/open-resource-broker/commit/154e1a382e051adbbf3890165213e4dea7d7e37e))

- **cli**: Guard --provider-type against multi-provider argparse conflict ([`7d4f7b1`](https://github.com/finos/open-resource-broker/commit/7d4f7b1939c9f8d45502dc30c02f19120f1c36bb))

- **interface**: Assert body consistency across interfaces ([`cfa2ee2`](https://github.com/finos/open-resource-broker/commit/cfa2ee2b905e9cba40b57bbfcd73dd8bfd3f7f7b))

- **interface**: Cover response formatting over both scheduler strategies ([`6cc76c9`](https://github.com/finos/open-resource-broker/commit/6cc76c9681f77d24d46f551a5a8d684365f3a5ba))

- **mcp**: Cover the server lifecycle and CLI handlers ([`2fa8167`](https://github.com/finos/open-resource-broker/commit/2fa81676136a7087c0a93d75d3e2fae29c806eda))

- **mcp**: Cover the unified server and refresh MCP docs and examples ([`e0512d6`](https://github.com/finos/open-resource-broker/commit/e0512d668554ef1afc76564fafd9be2ca944edcb))

- **slurm**: Add boundary-mocked unit tests for cli_adapter, rest_client, and template generation ([`ebb0a05`](https://github.com/finos/open-resource-broker/commit/ebb0a0517491517ed62460eec0b8de1d63a23596))

- **slurm**: Define SLURM-specific contract schemas instead of default aliases ([`d28d24d`](https://github.com/finos/open-resource-broker/commit/d28d24d78f797424d8a53cbf711fc07dc87f16ff))

---

**Detailed Changes**: [v1.8.5...v1.9.0](https://github.com/finos/open-resource-broker/compare/v1.8.5...v1.9.0)

## v1.8.5 (2026-07-24)

### Bug Fixes

- **aws**: Propagate fulfilment verdict through multi-fleet aggregation ([`fb2657d`](https://github.com/finos/open-resource-broker/commit/fb2657d60f327e7614d68240a8eedc9a38d97860))

- **interface**: Init credentials, pagination scope, and post-serve recovery ([`b767fa1`](https://github.com/finos/open-resource-broker/commit/b767fa1be836ced43d14d9c18c485b88db4fbcfb))

- **k8s**: Authenticate non-interactively regardless of terminal ([`0977b4a`](https://github.com/finos/open-resource-broker/commit/0977b4ab76bab4423d752899dc46fbe617619b58))

- **release**: Gate releases on intent, not on tests or cron ([`a91c5d3`](https://github.com/finos/open-resource-broker/commit/a91c5d324156c5bbc0fd3fb791bc75500aa02bc8))

- **request**: Terminalise a settled synchronous shortfall at acquire time ([`6732af4`](https://github.com/finos/open-resource-broker/commit/6732af4b823a5434dcb11c64d0674ab4669c3157))

- **sdk**: Sign Maven artifacts via gpg command, document trusted-publisher workflow ([`82bd104`](https://github.com/finos/open-resource-broker/commit/82bd10435758f246a639166dfb45e7e7d45713d5))

- **security**: Bump gitpython and suppress unfixable perl-base CVE ([`f3d0c8a`](https://github.com/finos/open-resource-broker/commit/f3d0c8a411dd41acce7378622a17d51032642860))

- **template**: Alias-aware default merge across all layers ([`a184cb3`](https://github.com/finos/open-resource-broker/commit/a184cb3e4a086dd45cf71db2c9a967cdc5872c83))

### Code Style

- **arch**: Satisfy static analysis on stubs and scanning config ([`f1998ee`](https://github.com/finos/open-resource-broker/commit/f1998eebfd01c3c353784188ba1d1ac8f6503a28))

### Features

- **request**: Fulfilment state machine with lazy deadline and diagnostics ([`9b13ff5`](https://github.com/finos/open-resource-broker/commit/9b13ff511986c3a441965d5e286a92054d7421e9))

### Testing

- **k8s**: Parallelize the live suite with real provisioned prerequisites ([`0e3d13f`](https://github.com/finos/open-resource-broker/commit/0e3d13f53873d87715de5fb9a34dcc493e3a4637))

---

**Detailed Changes**: [v1.8.4...v1.8.5](https://github.com/finos/open-resource-broker/compare/v1.8.4...v1.8.5)

## v1.8.4 (2026-07-23)

### Bug Fixes

- **ci**: Guard dev-pypi against publishing an untested commit ([`c81a44f`](https://github.com/finos/open-resource-broker/commit/c81a44f0273cc33bfe36d60f202995405b5e0bb5))

- **ci**: Stop Codecov carrying forward a stale flagged coverage session ([`ee470e4`](https://github.com/finos/open-resource-broker/commit/ee470e421cc0432d8971ba4edef1bca62b02eece))

- **docker**: Upgrade setuptools to clear RCE/ReDoS/path-traversal CVEs ([`1629169`](https://github.com/finos/open-resource-broker/commit/1629169fe33f324eccbd768b5629e5b622dd453c))

- **e2e**: Use template file for CLI create + return-by-request-id cleanup ([`0c6f15a`](https://github.com/finos/open-resource-broker/commit/0c6f15a048d7775cf28aded739267499decd16e2))

- **microvm**: Address PR review feedback ([`e5e226f`](https://github.com/finos/open-resource-broker/commit/e5e226f1f07adf80a442530df5d8dd347c0d73e0))

- **microvm**: Complete validation guard and redact all error logs ([`5712b1e`](https://github.com/finos/open-resource-broker/commit/5712b1ef1202ce75ceff08f5a57c91b91c5c6ab5))

- **microvm**: Make e2e test collectable without rich and gate on --live ([`dacb742`](https://github.com/finos/open-resource-broker/commit/dacb7425e9bf828099af52e99d7c6db3c5268e42))

- **microvm**: Remove tagging, add install hint to manual mode ([`69204cb`](https://github.com/finos/open-resource-broker/commit/69204cb9a496f85246bf039d1a6b2548a66e65d9))

- **microvm**: Satisfy pyright optional member access check ([`697e25d`](https://github.com/finos/open-resource-broker/commit/697e25d1adaadccaa52bbc6bace0f2e2651028cc))

- **orb**: Three latent bugs surfaced by new test coverage ([`a4a9bdb`](https://github.com/finos/open-resource-broker/commit/a4a9bdb4c071288d60ac601822f5f42b0c32e0ac))

- **sdk**: Correct publish token scope, GPG guard, dev-channel commit, and release gate ([`76bc288`](https://github.com/finos/open-resource-broker/commit/76bc2883971a236c5b5cc5b9b334b4cd4b1b332c))

- **sdk**: Correctness, resource-leak, and test-rigor fixes across all SDKs ([`9dd63a9`](https://github.com/finos/open-resource-broker/commit/9dd63a9f8d9230e16f5685b9381bffba8a1848e7))

- **sdk**: Regenerate spec with clean operationIds and the getRequest route ([`387328f`](https://github.com/finos/open-resource-broker/commit/387328f077a5964444e4a126d1b35165d11b6f89))

- **tests**: Resolve CI lint and CodeQL findings ([`e338a07`](https://github.com/finos/open-resource-broker/commit/e338a074e0155eaca995d22813b602c0e8688fcc))

### Build System

- **sdk**: Add GitHub Packages repo and make GPG signing conditional ([`69e0160`](https://github.com/finos/open-resource-broker/commit/69e0160a1909c037dda094c40d00dff11f4ca1f8))

- **sdk**: Add spec-drift guard and stabilise spec export formatting ([`7c5736e`](https://github.com/finos/open-resource-broker/commit/7c5736e6b3cf6af73ca7d0817f40ec89bde17d51))

- **sdk**: Config-driven publish destinations in .project.yml ([`de16e45`](https://github.com/finos/open-resource-broker/commit/de16e459fb2d263e5d24478479a9c988c8cdb21a))

- **sdk**: Openapi-generator infrastructure and generate-on-build ([`7212c4e`](https://github.com/finos/open-resource-broker/commit/7212c4e9ab5657dbb31ac491337f429b7216116f))

- **sdk/go**: Stamp version into the release commit instead of after the tag ([`c69d98f`](https://github.com/finos/open-resource-broker/commit/c69d98f4eff437fe852415fe74bfea48af725916))

### Chores

- **deps**: Bump coverage in the testing-tools group ([`1c379f2`](https://github.com/finos/open-resource-broker/commit/1c379f21153cc809b170c236d3820cf9826cf365))

- **deps**: Bump mypy from 2.2.0 to 2.3.0 in the dev-tools group ([`921b23f`](https://github.com/finos/open-resource-broker/commit/921b23fc712c61f2a6987b0f111818baacd1d596))

- **deps**: Bump the aws-dependencies group with 2 updates ([`b90f4e1`](https://github.com/finos/open-resource-broker/commit/b90f4e1911109730eb966725e94d01d78d28b4e9))

- **deps**: Update uv.lock after dependabot changes ([`feb44fd`](https://github.com/finos/open-resource-broker/commit/feb44fd796fcc336accf141460b096fb0dcdfbf9))

- **deps**: Update uv.lock after dependabot changes ([`717f583`](https://github.com/finos/open-resource-broker/commit/717f58393a2d052bb85f94e1613bc27d4e24f8f4))

- **deps**: Update uv.lock after dependabot changes ([`77f80c2`](https://github.com/finos/open-resource-broker/commit/77f80c264853119cdf1af18e56f80aeb0c90e45d))

- **sdk/go**: Update for v1.8.3 [skip ci] ([`2958a3c`](https://github.com/finos/open-resource-broker/commit/2958a3c594e9326522600c0b9df65c931305ba33))

### Code Style

- Auto-format code with ruff ([`6ddbfd3`](https://github.com/finos/open-resource-broker/commit/6ddbfd3f06afc2d01a54e8cebb2c8699c4e893db))

- Auto-format with ruff ([`c42c327`](https://github.com/finos/open-resource-broker/commit/c42c327ca2435599cfb2e6767d2e9448e862508a))

- Fix import ordering in microvm handler test ([`1c0609f`](https://github.com/finos/open-resource-broker/commit/1c0609f8c362a82223a6337a0f35c6c96919800d))

### Continuous Integration

- Restrict workflow token permissions to read by default (OpenSSF) ([`f353758`](https://github.com/finos/open-resource-broker/commit/f353758f6c2fa5b10659bcc226d0bf3e035c3b36))

- **arch**: Enforce import-linter layer contracts and standardize config deprecation ([`5cdf877`](https://github.com/finos/open-resource-broker/commit/5cdf87787e1b50afbfe36304a8da7e80c33eadac))

- **coverage**: Combined-coverage gate, UI-render omit, and Codecov alignment ([`237933f`](https://github.com/finos/open-resource-broker/commit/237933f30d325aeca8605898a196de059bb25a71))

- **sdk**: SDK build/test matrix, spec conformance, drift and publish jobs ([`a8c7ecc`](https://github.com/finos/open-resource-broker/commit/a8c7ecc712f611be39e9f5cfdfeef8330d628a7e))

- **sdk**: Unify SDK publishing into one reusable workflow with test + release channels ([`a43c3c1`](https://github.com/finos/open-resource-broker/commit/a43c3c1e8b4b51fd2efc38d2fb150646af41828c))

### Documentation

- Advertise the six-language SDKs in the main README ([`87cbfee`](https://github.com/finos/open-resource-broker/commit/87cbfee58d1df801973ad7b31f05a9735ce02850))

- **sdk**: SDK documentation, generate-your-own guide, and parity fixture ([`cc2ff08`](https://github.com/finos/open-resource-broker/commit/cc2ff080e763f9c47c6633c8debcce1144c7b07a))

### Features

- **api**: Codegen-ready OpenAPI spec and language-neutral sdk/spec ([`7997b5c`](https://github.com/finos/open-resource-broker/commit/7997b5c7d9cc34eead00358f8b9fc700452b0834))

- **aws**: Add Lambda MicroVM handler for isolated sandbox provisioning ([`72eeff4`](https://github.com/finos/open-resource-broker/commit/72eeff4b87ed9d6c305bff78b2a6df84ce1e3007))

- **k8s**: Finish AWS parity — config-driven resilience, HTTP proxy, metrics, strategy decomposition ([`60194fb`](https://github.com/finos/open-resource-broker/commit/60194fbe5d79d237f1a90cb0c759b80b5ec650c0))

- **sdk**: Publish SDKs to public registries with trusted publishing ([`324d5a6`](https://github.com/finos/open-resource-broker/commit/324d5a679955449ccad84ace720a12fcc53cd2d4))

- **sdk/csharp**: Hybrid .NET SDK over the shared OpenAPI spec ([`2f0e728`](https://github.com/finos/open-resource-broker/commit/2f0e728dcdc57287c2d18e90ffe120f302cfd7df))

- **sdk/go**: Hybrid Go SDK over the shared OpenAPI spec ([`e3998d4`](https://github.com/finos/open-resource-broker/commit/e3998d4f2ab431fc460550efcb55aef1a313bdf8))

- **sdk/java**: Hybrid Java SDK over the shared OpenAPI spec ([`32e82a7`](https://github.com/finos/open-resource-broker/commit/32e82a75adac1206d572c0210bca90e75b7bff42))

- **sdk/kotlin**: Hybrid Kotlin SDK over the shared OpenAPI spec ([`de927e6`](https://github.com/finos/open-resource-broker/commit/de927e65d54096f4ea60386798f48deb68db2da0))

- **sdk/typescript**: Hybrid TypeScript SDK over the shared OpenAPI spec ([`8f15304`](https://github.com/finos/open-resource-broker/commit/8f15304aa4f45ef83ebc8c9aedf5ef800e573660))

### Refactoring

- Tighten import-linter visibility, drop dead formatter, standardize SDK deprecation ([`7c7ff68`](https://github.com/finos/open-resource-broker/commit/7c7ff686a13321c34f55ea2ffe9c86a7c2c565e3))

- **cli**: Consolidate argument schema with intent-based parent parsers ([`033c2ff`](https://github.com/finos/open-resource-broker/commit/033c2ff7d40355621359c966ddfe59076f48962b))

- **domain**: Rename Template fields to domain-neutral machine_* vocabulary ([`dbdd0d3`](https://github.com/finos/open-resource-broker/commit/dbdd0d3e3cef0fbedab7c92cd557ebc0e3634c2d))

- **microvm**: Address PR feedback — field mappers, docs, README ([`a723841`](https://github.com/finos/open-resource-broker/commit/a7238414599b57a264cf4bf1438e0fc2832077e2))

### Testing

- Raise combined coverage to ~86% across the codebase ([`9ba922a`](https://github.com/finos/open-resource-broker/commit/9ba922aeb04148c38866910ef769cf6e32d4675b))

- **k8s_legacy**: Run the unit suite in CI and count its coverage ([`525c16b`](https://github.com/finos/open-resource-broker/commit/525c16b2f29a2f989ab3abf43f56cfaf3d1ae15f))

- **microvm**: Cover aws_client.microvm_client and ARN resolution skip ([`a87f476`](https://github.com/finos/open-resource-broker/commit/a87f47613390886527bb761f368b544939e6d6b0))

- **microvm**: Increase handler coverage to 99% ([`d353e9b`](https://github.com/finos/open-resource-broker/commit/d353e9ba4808b7f70262627845b763ed1b45310a))

- **sdk**: Add per-language runtime parity runner driven by scenario.json ([`f44ef02`](https://github.com/finos/open-resource-broker/commit/f44ef0247406d75c4b75bafee6e29406de2b89c1))

- **sdk**: Port Go operation-completeness check to TS/Java/Kotlin/C# ([`3261073`](https://github.com/finos/open-resource-broker/commit/326107346872682a7be274ef7fc4eb117b0008ca))

---

**Detailed Changes**: [v1.8.3...v1.8.4](https://github.com/finos/open-resource-broker/compare/v1.8.3...v1.8.4)

## v1.8.3 (2026-07-17)

### Bug Fixes

- **build**: Invoke install_dev_tools via python interpreter in sbom-generate ([`110496e`](https://github.com/finos/open-resource-broker/commit/110496ec47485e6e22e99e4a2736d5a0daa5fea5))

- **release**: Apply .trivyignore in container Trivy gate ([`a96bf5a`](https://github.com/finos/open-resource-broker/commit/a96bf5a6db37a5ffc7959bec7f36c8a266b4effd))

- **tests**: Make cli-bootstrap-ordering test order-independent ([`6eb7050`](https://github.com/finos/open-resource-broker/commit/6eb7050d975b238278a05f65d04881838dcd9b90))

### Chores

- **sdk/go**: Update for v1.8.2 [skip ci] ([`1d65fa6`](https://github.com/finos/open-resource-broker/commit/1d65fa61b2d29d5598b6cf423c2afc36a1af7614))

### Code Style

- Auto-format code with ruff ([`33c32fd`](https://github.com/finos/open-resource-broker/commit/33c32fd02649922b9b8561ae2370ad5dbd8909cb))

---

**Detailed Changes**: [v1.8.2...v1.8.3](https://github.com/finos/open-resource-broker/compare/v1.8.2...v1.8.3)

## v1.8.2 (2026-07-17)

### Bug Fixes

- **docker**: Suppress Debian 13 OS CVEs with no upstream fix in Trivy gate ([`194f380`](https://github.com/finos/open-resource-broker/commit/194f380f95b6980a31ffa9ca6daa2f7e4c5f74a3))

- **release**: Decouple release-asset signing from container build success ([`3aeb0dc`](https://github.com/finos/open-resource-broker/commit/3aeb0dc4e652e52868fd3cf18905d0095127420a))

### Chores

- **sdk/go**: Update for v1.8.1 [skip ci] ([`95b34c6`](https://github.com/finos/open-resource-broker/commit/95b34c65824b38f692a1062c706de16909ae414a))

### Documentation

- **providers**: Document entry-point registration and ProviderPlugin onboarding ([`2130075`](https://github.com/finos/open-resource-broker/commit/2130075276d1235796cfed3c8e101a7e7b0127a7))

### Features

- **bootstrap**: Assert configured storage backend is registered at startup ([`a39088e`](https://github.com/finos/open-resource-broker/commit/a39088e0ac4c31a7e8e45350f73c307e4cde9479))

- **providers**: Additive provider registration via entry-point discovery ([`9bb0790`](https://github.com/finos/open-resource-broker/commit/9bb0790582d3938d3bf3d79c1cb0d75c1975f86e))

- **providers**: ProviderPlugin base with aws/k8s adopters ([`63e2f43`](https://github.com/finos/open-resource-broker/commit/63e2f43fc4a7b74c26044f1ad757dc900db188e1))

### Refactoring

- **bootstrap**: Remove core-to-provider reverse-coupling imports ([`f31e63d`](https://github.com/finos/open-resource-broker/commit/f31e63daa155f9dbc652fc6413a5ea5d8d1b2749))

- **storage**: Move AWS storage registration into initialize_aws_provider ([`e4e5dbd`](https://github.com/finos/open-resource-broker/commit/e4e5dbdcf2ada5077dc249f8a9d2e098339e3860))

### Testing

- **providers**: Coverage for entry-point registration, plugin lifecycle, completeness ([`9a04af1`](https://github.com/finos/open-resource-broker/commit/9a04af13412cb49db8deae7cb377635e470df203))

---

**Detailed Changes**: [v1.8.1...v1.8.2](https://github.com/finos/open-resource-broker/compare/v1.8.1...v1.8.2)

## v1.8.1 (2026-07-16)

### Bug Fixes

- **release**: Repair the release pipeline and sign released artifacts ([`a587e8a`](https://github.com/finos/open-resource-broker/commit/a587e8afe9734b45fb9fb751657355cbd8e474a2))

### Chores

- **deps**: Remove redundant ci extra and guard dev-extra drift ([`2f5e1ae`](https://github.com/finos/open-resource-broker/commit/2f5e1ae88ed6e64948e5c45273ed8d61753e4a9f))

### Continuous Integration

- Decompose ci group into PEP 735 per-job dependency groups ([`c39a2bd`](https://github.com/finos/open-resource-broker/commit/c39a2bdd1b46455354372e93065d40efa459b98d))

- Per-job scoped dependency sync + working cache + drop redundant prereqs ([`29fe75e`](https://github.com/finos/open-resource-broker/commit/29fe75e700d040a571c1801e3a6accb3d4c706df))

- Prime dependency cache for security jobs ([`b4e7036`](https://github.com/finos/open-resource-broker/commit/b4e703691dde68ed53f1b6d1cb697ad9cf7adaec))

- Use uv run --no-sync and guard SPA build in CI ([`3206efa`](https://github.com/finos/open-resource-broker/commit/3206efa308dc0c127461994e77a7dc23e7ef81bc))

### Features

- **machines**: Return machines by request-id ([`91d0329`](https://github.com/finos/open-resource-broker/commit/91d03299c880ef39cc2945ee42e3c127119c0c2e))

---

**Detailed Changes**: [v1.8.0...v1.8.1](https://github.com/finos/open-resource-broker/compare/v1.8.0...v1.8.1)

## v1.8.0 (2026-07-14)

### Breaking Changes

- **`Template.instance_type` renamed to `Template.machine_type`.**
  The `instance_type` field on the `Template` domain model has been renamed
  to `machine_type` to reflect provider-neutral terminology.  The old name
  is accepted as a write-only alias (via `AliasChoices`) for backward
  compatibility with existing YAML / JSON configuration files, but it emits
  a `DeprecationWarning` when used in Python code.  Update template
  definitions to use `machine_type` at your earliest convenience.

- **`Template.instance_profile` renamed to `Template.machine_role`.**
  The `instance_profile` field has been renamed to `machine_role` for the
  same provider-neutral reason.  The old name is accepted as a write-only
  alias with a `DeprecationWarning`, just like `instance_type` above.
  Update template definitions to use `machine_role`.

- **`Template.provider_data` field removed.**
  The `provider_data` catch-all dict has been deleted.  Provider-specific
  data is now carried on typed subclasses (`AWSTemplate`, `K8sTemplate`,
  etc.).  Code that reads or writes `template.provider_data` must be
  migrated to the appropriate typed subclass field.

### Bug Fixes

- **api**: Grant viewer (not admin) when auth disabled — restore least-privilege default ([`7ebe27a`](https://github.com/finos/open-resource-broker/commit/7ebe27a6f5ca0ff28d730dca1c6bb3f96e98f782))

- **aws**: Call get_delay in retry strategy on_retry (was calculate_delay) ([`f678b8b`](https://github.com/finos/open-resource-broker/commit/f678b8be47e57982712680f366f46b3ff2bb5f42))

- **aws**: Complete instance_profile->machine_role rename ([`69ab76a`](https://github.com/finos/open-resource-broker/commit/69ab76a4f8cea971ab16cb7be65e076f6223b345))

- **bootstrap**: Guard AMI resolver registration to aws-configured deployments ([`302e910`](https://github.com/finos/open-resource-broker/commit/302e910d5f22178cebfdc2ffc8f808b84df94d49))

- **bootstrap**: Honour explicit Application config_path even without config_dict ([`524404f`](https://github.com/finos/open-resource-broker/commit/524404f6ba85846971fd9325b50c4550594982e8))

- **bootstrap**: Pass template_factory and logger explicitly to provider init and wire k8s extensions ([`f0ab728`](https://github.com/finos/open-resource-broker/commit/f0ab728a7a54f229b128abc9da0cdc8bf612e70b))

- **build**: POSIX-safe python slicing in get-version dev_int ([`dad1583`](https://github.com/finos/open-resource-broker/commit/dad158321dfdf9b59a5b0ef5877553f1b34a98c5))

- **cli**: Include total_count and next_cursor in list machines, requests and templates responses to match REST shape ([`f6f8c3c`](https://github.com/finos/open-resource-broker/commit/f6f8c3c9493b05b8c41b0f5f683feae66256c462))

- **cli**: Unpack Paginated.items in machines start/stop/return --all orchestrators ([`fbae99d`](https://github.com/finos/open-resource-broker/commit/fbae99d112d226157430dc74f83f93aeb2939d59))

- **code-quality**: Narrow exceptions, document silent excepts, and clarify type-checking imports ([`801452d`](https://github.com/finos/open-resource-broker/commit/801452d429039640f409e0f70f7931350f1231f6))

- **deps**: Bump nltk 3.9.4 -> 3.10.0 (clears GHSA-p4gq-832x-fm9v); drop duplicate --cov from addopts ([`7e25b5a`](https://github.com/finos/open-resource-broker/commit/7e25b5a279003a459ec7a84c2af793c4edee6e45))

- **di**: Resolve constructor params annotated with PEP 604 unions ([`5d23f28`](https://github.com/finos/open-resource-broker/commit/5d23f28ccb8df7f9f2ed1614acc08d69b823ba80))

- **error**: Map ConcurrencyError to HTTP 409 + retry at status-update site ([`9b58fc8`](https://github.com/finos/open-resource-broker/commit/9b58fc833b7f9d6a8ecbf132f83e5a7adede52a8))

- **infrastructure**: SecretStr serialisation + logger + scheduler correctness ([`8b28757`](https://github.com/finos/open-resource-broker/commit/8b28757e6dd52d6d2dcac15036de168d2aec0268))

- **init**: Fix credential source, region prompt, discover default, and provider naming after config-shape rename ([`6ca2e59`](https://github.com/finos/open-resource-broker/commit/6ca2e593d1485acb664e65e2ccaa177366501516))

- **interface**: Inject the DI container into system handlers instead of the global locator ([`cdf3d0e`](https://github.com/finos/open-resource-broker/commit/cdf3d0e7fa910cbd3a88dc53935848c683fd2577))

- **k8s**: Advance return requests to complete when release confirms pod deletion ([`f11feb1`](https://github.com/finos/open-resource-broker/commit/f11feb166b3f798e1120a2efe156c5ff267020cb))

- **k8s**: Classify CrashLoopBackOff as fatal and refuse subset release for StatefulSet and Job ([`b4a77b1`](https://github.com/finos/open-resource-broker/commit/b4a77b1aa5efad5757c0393c62ec6b97be03a3ca))

- **k8s**: Classify Succeeded pods and Completed jobs as success rather than failure ([`dac9ff9`](https://github.com/finos/open-resource-broker/commit/dac9ff9b1ca94e84302a6048fade38f3382f28ea))

- **k8s**: Correct workload failure detection surfaced by review ([`6245c94`](https://github.com/finos/open-resource-broker/commit/6245c94bf5f4e535ba6931205e8c7af45ed9e786))

- **k8s**: Correct workload fulfilment, StatefulSet service name, and release guards ([`d96ca64`](https://github.com/finos/open-resource-broker/commit/d96ca6403244a87fae4f128eccbe2e9114b94096))

- **k8s**: Do not fail a Deployment while replacement pods are still pending ([`d263511`](https://github.com/finos/open-resource-broker/commit/d2635112900c3684005074c6532082a39cbba225))

- **k8s**: Handler correctness, resilient scale-down, live-reloadable circuit breaker ([`7dc23dc`](https://github.com/finos/open-resource-broker/commit/7dc23dc72ded4b81c1c9c505d24460e39c54f1cb))

- **k8s**: Harden auth, error classification, metric cardinality and config bounds ([`932f8f6`](https://github.com/finos/open-resource-broker/commit/932f8f6482f59fe9ec63496983c5270dda8cfe52))

- **k8s**: Keep example workloads running and detect crash loops as failures ([`2bfc37b`](https://github.com/finos/open-resource-broker/commit/2bfc37b7016071a2ae5274a1f4a8fe78718f9520))

- **k8s**: Make configurable naming effective and strip req- from resource names ([`706eff1`](https://github.com/finos/open-resource-broker/commit/706eff14990dd21fae1c6b76d566232566cbf935))

- **k8s**: Make K8sError inherit from InfrastructureError, matching the AWS pattern ([`0feb02b`](https://github.com/finos/open-resource-broker/commit/0feb02b32867a681ceada2120d3d47691c270ec4))

- **k8s**: Make start/stop and in-flight cancel target the real controller ([`7110fc4`](https://github.com/finos/open-resource-broker/commit/7110fc490f3a020ee609c146e0f549eef5e790e4))

- **k8s**: Make the pod watch cache correct under resync and long runtime ([`53d54bf`](https://github.com/finos/open-resource-broker/commit/53d54bf582608537fca42c3fee84cf7965d0ff83))

- **k8s**: Resolve Job parallelism from the live spec and scope resync eviction ([`1be1386`](https://github.com/finos/open-resource-broker/commit/1be13868f96339ceec98e13f6517ebeea76fd50d))

- **k8s**: Respect template providerConfig.namespace override before falling back to provider default ([`1bf5f3b`](https://github.com/finos/open-resource-broker/commit/1bf5f3be3686d728a5a856f35cd2025a8ce27f8a))

- **k8s**: Return the controller that was actually created, not a mis-derived name ([`16d4f5d`](https://github.com/finos/open-resource-broker/commit/16d4f5d0bf8d3449bbebd47fd1e119da8ff42089))

- **k8s**: Surface pod waiting reasons (InvalidImageName, ImagePullBackOff etc) as errors instead of silent pending ([`d90a0b1`](https://github.com/finos/open-resource-broker/commit/d90a0b19a2ade7d69b8a407ba3c9d4ceee9b1ada))

- **k8s**: Validate provider-specific template rules and correct pod status signals ([`0ef17bb`](https://github.com/finos/open-resource-broker/commit/0ef17bbfba4332118cd10ee3c894729c50012b8f))

- **k8s,resilience**: Replace empty except blocks with explicit fall-through returns per code-quality feedback ([`324e333`](https://github.com/finos/open-resource-broker/commit/324e333fd88e644126a454e7994c84cab8acae85))

- **k8s/contract**: Decouple two acquires with independent adapters ([`f14f800`](https://github.com/finos/open-resource-broker/commit/f14f800073936c8f9c073d53f682f2bb42ae9b87))

- **k8s/kmock**: Model apiserver list semantics; filter by request-id label ([`15657e5`](https://github.com/finos/open-resource-broker/commit/15657e517f1e1df2afdb832510e3cf2100ae7651))

- **k8s/live**: Parse kubeconfig exec env block and scrub testing sentinels for provider-agnostic auth ([`08f893e`](https://github.com/finos/open-resource-broker/commit/08f893e66278c88a271eeace87108b0a870da1a3))

- **k8s/watch**: Correct 410-Gone recovery, cold-start health gate, resilient stop ([`dc2fa5f`](https://github.com/finos/open-resource-broker/commit/dc2fa5ff9eec65de5fd0276d8f9c9b6cb7330713))

- **machines**: Route provider identifier to start/stop so operations don't all-fail ([`d643358`](https://github.com/finos/open-resource-broker/commit/d6433581c707798505c1ab9af90e43ca57c22101))

- **observability**: Correct docs, add public k8s metric methods, harden tests ([`f7cb38f`](https://github.com/finos/open-resource-broker/commit/f7cb38f3623e985f9f3d8665a5607489f9a62c63))

- **observability**: Reset OTel globals between tests + working file exporter ([`b351ab8`](https://github.com/finos/open-resource-broker/commit/b351ab8c685bb5263d3ff428a6d97edcb9122a8e))

- **observability**: Type-ignore optional SDK imports + fix docs link ([`64df99c`](https://github.com/finos/open-resource-broker/commit/64df99c000048a034b162557f7dca5f127dfeec1))

- **pr285**: Remove k8s dependencies so provider extension points stand alone ([`73d8594`](https://github.com/finos/open-resource-broker/commit/73d859404285b6a502568596813e640adc9a4c0e))

- **providers,docker**: Auth token mount + version-agnostic ui path + schema classmethod + centralised provider fetch ([`6f8f23a`](https://github.com/finos/open-resource-broker/commit/6f8f23a048f024d6c7fdefb57a5652c779d5d8c6))

- **sdk**: Accept SDKConfig instance directly in ORBClient constructor rather than assuming dict ([`2e12177`](https://github.com/finos/open-resource-broker/commit/2e12177dc0d5bd67ffd7c7d12e6873f07b395e99))

- **security**: Harden auth posture, credential flow, and error/output leakage ([`0ca1c1d`](https://github.com/finos/open-resource-broker/commit/0ca1c1d0c55ed8619d980e836eeaf075f13de8c8))

- **security**: IAM ARN allowlist, loopback CORS/trusted_hosts, /info hardening ([`5500825`](https://github.com/finos/open-resource-broker/commit/55008250b618f6307ab1be9481112e05d9e73730))

- **security,config**: Tighten defaults + token cache + audit hooks ([`c2eade1`](https://github.com/finos/open-resource-broker/commit/c2eade180e429109264c0831a96eced54f785b2f))

- **server**: Trust starlette 'testserver' host in default trusted_hosts ([`df5ce63`](https://github.com/finos/open-resource-broker/commit/df5ce638af091834d161eb0deb7bb8f536f2143e))

- **server,cli**: Hardened reload IPC + storage migrate CLI + runtime lifecycle ([`6f5ef0a`](https://github.com/finos/open-resource-broker/commit/6f5ef0a36373eba9fae0d91112e44ddc3cda1f23))

- **storage**: Capture rowcount inside session block for reliable CAS ([`1df3489`](https://github.com/finos/open-resource-broker/commit/1df3489469fa67f5680fc175bd6b37cbda9d99b2))

- **templates**: Apply provider-specific rules during template validation ([`1965e8b`](https://github.com/finos/open-resource-broker/commit/1965e8b5383fe330f9db49172524743cccf483df))

- **test**: Shut down leaked OTel providers before clearing globals ([`ba5b138`](https://github.com/finos/open-resource-broker/commit/ba5b138f13885b590e315dac5728caf1489d893c))

- **ui**: Dashboard polish + pyright compat + spacing consistency ([`6209a99`](https://github.com/finos/open-resource-broker/commit/6209a99b4b00c99dcabe0b4dec39afd55e4c5514))

- **ui**: Remove sidebar-header divider + gap between dashboard refresh row and stat cards ([`5370107`](https://github.com/finos/open-resource-broker/commit/5370107c756f0c5e6f4517e17b50b824dd6b3b42))

- **ui**: Substate inheritance + column align + popover trigger ([`56187f2`](https://github.com/finos/open-resource-broker/commit/56187f263bac04f77118316d87e017c9bd7bb4ae))

- **ui**: Wrap sidebar logo in link to '/' so clicking navigates home ([`84b52dd`](https://github.com/finos/open-resource-broker/commit/84b52ddf867fe7f66e5ddfa9dbf9afed85a20fa7))

- **ui,api**: Anonymous /me fallback + unique provider schema keys + drawer refresh ([`e8e5cfe`](https://github.com/finos/open-resource-broker/commit/e8e5cfebb9dec92ae756f6936d2175311944af2c))

- **ui/requests**: Stamp last_refresh on load so shared refresh_control renders consistently ([`80a2c3d`](https://github.com/finos/open-resource-broker/commit/80a2c3d8f08d5a1bc4ba2433c247a06af015af86))

- **validator**: Check packaged default_config template via importlib.resources ([`0400f06`](https://github.com/finos/open-resource-broker/commit/0400f06fb477937e58db480a240718eaf1ef1700))

- **validator**: Consult platform_dirs and fall back to ~/.orb for config discovery ([`6bebeb5`](https://github.com/finos/open-resource-broker/commit/6bebeb54a4fe5f64ed7b7e4aeceb429adac3680d))

### Build System

- Add OpenTelemetry stack to the ci dependency group ([`0826b95`](https://github.com/finos/open-resource-broker/commit/0826b9503b8551ef7256da7746d3bc5c0e71a21b))

- Compile the SPA into the wheel via a setuptools build hook ([`a04cc13`](https://github.com/finos/open-resource-broker/commit/a04cc1322248d0c6b75fefadeb73179836449f20))

- **make**: Replace static provider targets with dynamic auto-discovery ([`ffcedd9`](https://github.com/finos/open-resource-broker/commit/ffcedd91fa88fee9290270c17259f9ae0e17c6e9))

### Chores

- Address code-quality bot comments ([`9b00c22`](https://github.com/finos/open-resource-broker/commit/9b00c220f5bd97588e047c2bf2c3fcfd7b0f73c5))

- Ignore generated per-provider-instance template files ([`7e8d5c3`](https://github.com/finos/open-resource-broker/commit/7e8d5c3a747d70107d4b8640bce8c4c94f742861))

- Remove orphaned dead code carried over from namespace move ([`0fc5408`](https://github.com/finos/open-resource-broker/commit/0fc5408908b1ec650d78f19b0df7512127e90c21))

- Remove service-locator singletons and stale duplicate factories ([`04d5634`](https://github.com/finos/open-resource-broker/commit/04d5634f88fc7cad13f67061d3d9a22c8dc31f80))

- Remove stale per-provider-instance template file with wrong name and content ([`ae29900`](https://github.com/finos/open-resource-broker/commit/ae2990074822b5ab40c7f404f035794beee5d3b6))

- **code-quality**: Fix empty-except body and expose reason in selection result ([`d52947d`](https://github.com/finos/open-resource-broker/commit/d52947d9ab46554ea2d2420263584b4b96a78de9))

- **config,deps**: Rate-limit defaults, alembic + sqlalchemy deps, MANIFEST for wheel ([`944b3ef`](https://github.com/finos/open-resource-broker/commit/944b3eff7685d7ccfd34b8f53573182d154c52e3))

- **cqrs**: Remove abandoned and duplicate query/command surface ([`3399d0c`](https://github.com/finos/open-resource-broker/commit/3399d0c8d93bb62b7bf43aaf503d0873559e434d))

- **deps**: Add kmock test dependency for k8s HTTP-level API mocking ([`c10daf4`](https://github.com/finos/open-resource-broker/commit/c10daf418b03820ea3f4b53f77e675b434aa8953))

- **deps**: Add kubernetes SDK + kubernetes-stubs-elephant-fork ([`75a476b`](https://github.com/finos/open-resource-broker/commit/75a476bb1a61acb6a1778153aa7f8cb610984dce))

- **deps**: Bump coverage in the testing-tools group across 1 directory ([`6ce1cb5`](https://github.com/finos/open-resource-broker/commit/6ce1cb5be3c86898bb8f01ad42a137cb65e7f9b8))

- **deps**: Bump coverage in the testing-tools group across 1 directory ([`b058501`](https://github.com/finos/open-resource-broker/commit/b058501cf8ff45118efdf5d148105409b623c2e7))

- **deps**: Bump mypy from 1.11.2 to 2.1.0 ([`20df471`](https://github.com/finos/open-resource-broker/commit/20df47191e128590181f676ef8a76367ff654675))

- **deps**: Bump mypy from 2.1.0 to 2.2.0 in the dev-tools group ([`ff7da98`](https://github.com/finos/open-resource-broker/commit/ff7da9807ebe3795b3f4c7ef1156f4649e9c36ba))

- **deps**: Bump pytest-cov from 5.0.0 to 7.1.0 ([`5617a07`](https://github.com/finos/open-resource-broker/commit/5617a0752274d8df9d27539209709c49f9ed1423))

- **deps**: Bump the aws-dependencies group across 1 directory with 2 updates ([`eadfc11`](https://github.com/finos/open-resource-broker/commit/eadfc11886dc14836ab29fd43c8d3bf0f87b439b))

- **deps**: Bump the aws-dependencies group across 1 directory with 2 updates ([`7bc51ae`](https://github.com/finos/open-resource-broker/commit/7bc51aea6c589c6182cb70c542029196d54eb224))

- **deps**: Bump the aws-dependencies group with 2 updates ([`d5d3045`](https://github.com/finos/open-resource-broker/commit/d5d3045eb147af36764ff4f2db82b104caa63d5d))

- **deps**: Bump the security-updates group across 1 directory with 4 updates ([`7d11750`](https://github.com/finos/open-resource-broker/commit/7d117509c333d9a12dd6ec6bd10ef1b721dc8e32))

- **deps**: Sync uv.lock after wave-1 refactors ([`c85c293`](https://github.com/finos/open-resource-broker/commit/c85c29380951a5687b4b0d684fb64ef7600d2745))

- **deps**: Update uv.lock after dependabot changes ([`db8b762`](https://github.com/finos/open-resource-broker/commit/db8b762bd8f325c772371c0a60fda98800443233))

- **deps**: Update uv.lock after dependabot changes ([`416e54a`](https://github.com/finos/open-resource-broker/commit/416e54aa2b958c5d252e3d1f69dd73388b93dcf4))

- **deps**: Update uv.lock after dependabot changes ([`fdd5e1c`](https://github.com/finos/open-resource-broker/commit/fdd5e1c959b5cc09eaf4b32ebb076a19b848a153))

- **deps**: Update uv.lock after dependabot changes ([`44c14d7`](https://github.com/finos/open-resource-broker/commit/44c14d7f08511136f7a04dc37a1027b47570c7cf))

- **k8s**: Apply ruff format and lint pass across provider files ([`f199142`](https://github.com/finos/open-resource-broker/commit/f199142c72798953fd7fecc4e5a7e6ed79f6a48f))

- **k8s**: Map the StatefulSet service name field and refresh shape-parity guards ([`eb64a8f`](https://github.com/finos/open-resource-broker/commit/eb64a8ff65912fd2655ced30c1ad09894b105ea5))

- **k8s**: Rebase onto post-#284 main, restore k8s extras, drop redundant provider-specific hostfactory scripts ([`a835a2b`](https://github.com/finos/open-resource-broker/commit/a835a2b02715407119ef4dc5d05664595aadbf3e))

- **observability**: Suppress false-positive unused-global alerts ([`4993fa3`](https://github.com/finos/open-resource-broker/commit/4993fa34b706c42b3c3e29ab5f648972c8a81b0a))

- **providers**: Remove unused BaseProviderStrategy abstract base ([`38072ac`](https://github.com/finos/open-resource-broker/commit/38072acd2c600f27d451a313ccc56fe39e15d2e9))

- **sdk/go**: Update for v1.7.0 [skip ci] ([`bfeee48`](https://github.com/finos/open-resource-broker/commit/bfeee48c3d285ece236b01ea61fecf10b17e6e99))

- **ui**: Ruff + PR review comments cleanup ([`cd99195`](https://github.com/finos/open-resource-broker/commit/cd991955d40e474e80670dd46801d4338aa763bf))

### Code Style

- Apply ruff auto-fix and format after wave-2 refactors and test backfill ([`a842385`](https://github.com/finos/open-resource-broker/commit/a842385641eb5fa43d0438cfb2b262caa45ed97c))

- Reformat telemetry imports after adding type-ignore comments ([`a6ed2db`](https://github.com/finos/open-resource-broker/commit/a6ed2dbd9aab824d141c3e017999380c971dc0fe))

- **api**: Annotate optional-dep guard in /metrics handler ([`972036e`](https://github.com/finos/open-resource-broker/commit/972036e64ecfa6f0c824fca068cdeeb62f7a475a))

- **test**: Use contextlib.suppress in telemetry test teardown ([`2b89f7b`](https://github.com/finos/open-resource-broker/commit/2b89f7bed93f1e68d7beb500f646f33d72814719))

### Continuous Integration

- Auto-discover package extras in package-testing ([`1167ea5`](https://github.com/finos/open-resource-broker/commit/1167ea58ae36851ad75c8c80b08da7a6899ea0db))

- Consume auto-discovered providers in nightly test-matrix; add timeouts ([`e2889e9`](https://github.com/finos/open-resource-broker/commit/e2889e9a4a8b15301b55c3b0afa013a1d805d717))

- Consume discovery in ci-tests; coverage-combine gate, alls-green, 16-core providers, timeouts ([`68e4d88`](https://github.com/finos/open-resource-broker/commit/68e4d88c36d12f52248720ac6b813544dc9ba9e6))

- Correct container-cleanup API path, paginate, shell:bash, timeouts ([`4704de8`](https://github.com/finos/open-resource-broker/commit/4704de8f40c07f00624d9deade7dc5d1d4348bdc))

- De-duplicate release/publish triggers; guard semantic-release to main ([`279a0c5`](https://github.com/finos/open-resource-broker/commit/279a0c539b1c855932c7d2f39ff59c83824428d6))

- Dev-container per-ref concurrency, push_images, cache, scan arch, single trigger, timeouts ([`033a14e`](https://github.com/finos/open-resource-broker/commit/033a14e3e4d102214881da42035eebcb8bdd264b))

- Fix broken action SHAs and bump to latest major versions ([`3838973`](https://github.com/finos/open-resource-broker/commit/38389738c51df421a2586d2e2161b925e725ae1b))

- Fix corrupted OpenSSF Scorecard action pin ([`ff763aa`](https://github.com/finos/open-resource-broker/commit/ff763aa1f3adcb18004f5fbda93b686af0c6419a))

- Fix imposter codeql-action pin across workflows ([`237547d`](https://github.com/finos/open-resource-broker/commit/237547dc56b0148d34926e21c49e44827bdc0b0d))

- Gate python-version drift; fix fork-PR auto-format suggester; timeouts ([`44d3163`](https://github.com/finos/open-resource-broker/commit/44d31638d1bee99323c434588fc17da399ddea95))

- Harden security — CodeQL on PRs, OpenSSF Scorecard, SLSA prep, pin semgrep; remove dead action ([`5941a33`](https://github.com/finos/open-resource-broker/commit/5941a336285c47ded6e3121b47fe3254ee30753e))

- Migrate app-token auth from app-id to client-id ([`0418d37`](https://github.com/finos/open-resource-broker/commit/0418d37e641c6fe7aca2db087f632e3c155c176c))

- Prod-release wheel-once, tag manifests, scan arch, SLSA attestations, timeouts ([`e018160`](https://github.com/finos/open-resource-broker/commit/e018160fb86e8f1b1f86bdac966493aebfd8e27b))

- Reusable-test cache/artifacts, codecov gating, shell hardening, workers input, timeout ([`f74e5c9`](https://github.com/finos/open-resource-broker/commit/f74e5c9ff9501dcc95cea743d990136cdaa3c69a))

- Single-source provider/extras/version discovery from .project.yml ([`57f6d07`](https://github.com/finos/open-resource-broker/commit/57f6d075a48ac8f50819709beb443161dfae63b9))

- Source timeout/coverage from .project.yml; 60% combined gate ([`042bcf4`](https://github.com/finos/open-resource-broker/commit/042bcf4549b199f1bb8b3c290f1501ea172df22e))

- Stop unit-suite hangs from the pytest timeout, SSE stream test, and OTel teardown ([`f506f18`](https://github.com/finos/open-resource-broker/commit/f506f184d4fcd644f09dcc250409a0ba8db50fcb))

- **arch**: Add import-linter contracts with baselined violations ([`cbe2c4a`](https://github.com/finos/open-resource-broker/commit/cbe2c4a7794cd1b190ebcdcc810b66c8c395a70a))

- **coverage**: Single combined Codecov upload, exclude legacy/entrypoints from the number ([`8582c71`](https://github.com/finos/open-resource-broker/commit/8582c71990c449bda103446f19752e4ef7b11b45))

- **dependabot**: Pin uv-lock checkout to PR head branch ([`09336c3`](https://github.com/finos/open-resource-broker/commit/09336c3a10aa573c65be32b84f75fb5e63008d04))

- **dependabot**: Use single (deps) scope on auto-generated commits ([`6540afb`](https://github.com/finos/open-resource-broker/commit/6540afbaa97e636416296887841aedeac1c94be3))

- **deps**: Bump the github-actions group across 1 directory with 2 updates ([`18213c9`](https://github.com/finos/open-resource-broker/commit/18213c9fe00818251fdbbc53d97843020b9565c7))

- **deps**: Bump the github-actions group across 1 directory with 9 updates ([`3d4edde`](https://github.com/finos/open-resource-broker/commit/3d4edde3ecdb7bd6ceab76148e381ffb340384e5))

- **deps**: Bump the github-actions group with 4 updates ([`6a2e1f8`](https://github.com/finos/open-resource-broker/commit/6a2e1f8f2657a281c6c9a816b65926609df3d47b))

- **docs**: Drop unused variable in mike_deploy.sh ([`f02f4d4`](https://github.com/finos/open-resource-broker/commit/f02f4d4a2c8e59592af755d948d1673ad5158226))

- **docs**: Make site root reachable before the first release ([`e8edca4`](https://github.com/finos/open-resource-broker/commit/e8edca48e448a02c7078c6c8fa832a99d13b5fac))

- **docs**: Publish versioned documentation with mike ([`5e7798d`](https://github.com/finos/open-resource-broker/commit/5e7798daeeb7496650df2ee2e83915ec9296b1e4))

- **docs**: Trigger docs deploy when the deploy scripts change ([`d736e9d`](https://github.com/finos/open-resource-broker/commit/d736e9d115dc9ddc9671a07d99687a721a7bcb18))

- **quality**: Resolve dep-review licenses + pyright config + uv lock ([`c22ddc7`](https://github.com/finos/open-resource-broker/commit/c22ddc7dd0c47c906fec34b27027f07e416d6515))

- **release**: Build UI static bundle before every wheel/sdist publish ([`645490c`](https://github.com/finos/open-resource-broker/commit/645490c724137ee180be292355178640898afbd3))

- **ui**: Smoke test for the real embedded stack ([`ae03aad`](https://github.com/finos/open-resource-broker/commit/ae03aadd4a0d7b666652fc8896dbacd6fe05eef1))

### Documentation

- Deployment guides, CHANGELOG, and env-var alignment ([`a494593`](https://github.com/finos/open-resource-broker/commit/a49459306a377159a36a757a7007479009695668))

- K8s provider guide, RBAC yaml, plugin authoring, migration from k8s-legacy ([`b1f84db`](https://github.com/finos/open-resource-broker/commit/b1f84db08ca58be18a6918cc949841b701b31cd7))

- Update provider-strategy base class and CQRS-rename references ([`db3a915`](https://github.com/finos/open-resource-broker/commit/db3a915ad63aba3dee27496787351ff8f1f2b3ec))

- **deployment**: Docker-compose examples for embedded + split UI modes ([`b488912`](https://github.com/finos/open-resource-broker/commit/b488912de127d26fab94413af8f3ddfd6e688b4e))

- **k8s**: Correct field defaults, complete config reference, and document scaling, TokenReview auth, and disruption-watch features ([`e80744b`](https://github.com/finos/open-resource-broker/commit/e80744b3271ca8aa80401431cb83d68831ffd322))

- **readme**: Add OpenSSF Scorecard badge ([`42688a0`](https://github.com/finos/open-resource-broker/commit/42688a0eca7cd2db1c9e55217a3f87b01225b0e0))

- **test**: Reword telemetry-import mention in test docstring ([`6d543c6`](https://github.com/finos/open-resource-broker/commit/6d543c60abd86835218272a3bba1f851e2c27542))

### Features

- **api**: Expand router surface + role-based access + SSE gap detection ([`77d33d0`](https://github.com/finos/open-resource-broker/commit/77d33d0ec719ba8f035238c060b48a34dfb37858))

- **api**: Machine_type on Template DTOs + operator-visible deprecation ([`12b8405`](https://github.com/finos/open-resource-broker/commit/12b8405338978c4e983fff5e3d944fa77a79dde5))

- **api**: Security middleware overhaul + loopback token safety ([`e2699b0`](https://github.com/finos/open-resource-broker/commit/e2699b0600e7f782ff3d38f39931258594cdaf47))

- **application**: Orchestrators, services, and CQRS handlers ([`17530c6`](https://github.com/finos/open-resource-broker/commit/17530c660112badafab57cefa43a7764f955a42f))

- **application**: Provisioning checkpoint, ACQUIRING supervisor, typed operation envelope, provider-agnostic error extraction ([`c28fb4c`](https://github.com/finos/open-resource-broker/commit/c28fb4ca6d2c26d967afa04c432b1f5f7b0a2450))

- **application**: Typed ports + DTO factories + repository exceptions ([`2a23f6c`](https://github.com/finos/open-resource-broker/commit/2a23f6cfc647e8f0d39538591fc8489d99a22557))

- **aws**: Finish AMI resolver caching wiring, remove pre-seam monolith ([`bf80190`](https://github.com/finos/open-resource-broker/commit/bf80190c8785d8c4e10cca29f77df310a57786b0))

- **bootstrap,config**: Wire new services + UI + rate-limit + audit-log schema ([`156a7cf`](https://github.com/finos/open-resource-broker/commit/156a7cf1d15ce5d5c53e0a052705a0348c954f42))

- **cli**: Add 'orb server ui-export' to copy the SPA bundle to a directory ([`7222258`](https://github.com/finos/open-resource-broker/commit/72222585db6b4974b1128c714d19e5d436693964))

- **cli/rest/sdk**: Provider_name and provider_type filters and generic --filter across all list operations ([`00aa729`](https://github.com/finos/open-resource-broker/commit/00aa7291c045f420e98bbce1e3e69dabcb4b0156))

- **cli/rest/sdk**: Provider_name and provider_type filters and generic --filter across all list operations ([`f879eb0`](https://github.com/finos/open-resource-broker/commit/f879eb0ccc8dcd992f02b8a58bf54e063167fa1b))

- **cqrs**: Wire dashboard metrics and bulk-get queries through the query bus ([`976b2bc`](https://github.com/finos/open-resource-broker/commit/976b2bc28fbe5db4ed5d9aa1548138577a5cb23a))

- **domain**: DiscoveryContext dataclass, ACQUIRING request status, and port refinements ([`e0cfcd0`](https://github.com/finos/open-resource-broker/commit/e0cfcd027f963f26cc4b35f00b2cf886a3c881e3))

- **domain**: Enforce Machine/Request provider invariants + return-request contract ([`68ea90e`](https://github.com/finos/open-resource-broker/commit/68ea90ebc618e3da81aa2a2e888bcda161753e87))

- **infrastructure**: Active-provider-driven template paths, template loader filter, circuit-breaker retry-status expansion, HF field mapper k8s support ([`da8a739`](https://github.com/finos/open-resource-broker/commit/da8a73970659a30c7bd19a344c1c61f3b54396bc))

- **interface**: Orb init classmethod-based credential enumeration, generic discovery routing, daemon-services startup hook ([`e67d0dd`](https://github.com/finos/open-resource-broker/commit/e67d0ddc481ed0a92535f1702c6d6afa9cfeb08f))

- **k8s**: Add Events-API node-disruption watcher and periodic LIST resync backstop ([`8b88eb0`](https://github.com/finos/open-resource-broker/commit/8b88eb04f4c879a40b5087fd35e2e6dfc1ec3aea))

- **k8s**: Add inbound TokenReview auth strategy and START/STOP via workload scaling ([`a273f1f`](https://github.com/finos/open-resource-broker/commit/a273f1f9c0221e8e49978be6f86a6d7a8f2a906c))

- **k8s**: Complete machine DTO fields and register k8s UI columns ([`0729757`](https://github.com/finos/open-resource-broker/commit/0729757204377e8697ba3a8ede23ebdb300fd7ec))

- **k8s**: Handlers — Pod, Deployment, StatefulSet, Job with shared K8sHandlerBase ([`7ce0e67`](https://github.com/finos/open-resource-broker/commit/7ce0e67adb13868844ee65715ac6ce749f095acc))

- **k8s**: HostFactory scheduler integration, script bundle, and CLI spec ([`28b51a4`](https://github.com/finos/open-resource-broker/commit/28b51a46855cba7aca629025bfe98624245490ec))

- **k8s**: Infrastructure adapters — k8s client, native-spec service, template adapter ([`2aa6c2b`](https://github.com/finos/open-resource-broker/commit/2aa6c2bef2ff4262969d591917efc92c88a6801d))

- **k8s**: Interactive infrastructure discovery service and init prompts ([`4c8626b`](https://github.com/finos/open-resource-broker/commit/4c8626b4f60fb5047a0a0b811c045ed9812402b7))

- **k8s**: Node-aware machine types, typed errors, deeper metrics, richer specs ([`8ec567c`](https://github.com/finos/open-resource-broker/commit/8ec567c14fb1f7ae0bb7c75db2bf17f4b31da57f))

- **k8s**: Pod-spec builders, native-spec templates, and adapters ([`4e525fa`](https://github.com/finos/open-resource-broker/commit/4e525fa0d7b0412098b9e339c77914028d43a1fc))

- **k8s**: Provider scaffolding — registration, config, auth, defaults, exceptions ([`08977cf`](https://github.com/finos/open-resource-broker/commit/08977cf4c27f9f523f48d17de7bdbfeecb55b9c2))

- **k8s**: Provider strategy — dispatch, handler registry, lifecycle, health enrichment ([`058bb16`](https://github.com/finos/open-resource-broker/commit/058bb1629aa8c2c599d3d6c36f5c909ed4838327))

- **k8s**: Report accurate start/stop capability and add machine-dict parity fields ([`9ad0950`](https://github.com/finos/open-resource-broker/commit/9ad0950c03ff1be9f3c3b7ae43f5b2fb3c151648))

- **k8s**: Run a workload from a manifest file via native_spec_path ([`e4b9f10`](https://github.com/finos/open-resource-broker/commit/e4b9f103ca08745586a0fc41e741ced9ef28b6a5))

- **k8s**: Startup reconciliation, orphan GC with in-flight grace period, and timeout GC ([`f32ac12`](https://github.com/finos/open-resource-broker/commit/f32ac1228ef05b5b329539d7232d00075932beef))

- **k8s**: Support an overridable restart policy for workloads ([`9acc24e`](https://github.com/finos/open-resource-broker/commit/9acc24e2b7eb0b4a77c0a91161aff59f03d1da02))

- **k8s**: Template validator with registration-time Pydantic checks ([`c808e6b`](https://github.com/finos/open-resource-broker/commit/c808e6ba501dcbf668a9620a2e3b06d799898942))

- **k8s**: Typed K8sTemplate domain aggregate and DTO extension ([`7887391`](https://github.com/finos/open-resource-broker/commit/78873913e31a7189c1a89e01e15a2a7db52b74e5))

- **k8s**: Validate templates provider-side and skip image resolution ([`5b93bfc`](https://github.com/finos/open-resource-broker/commit/5b93bfc030139bc1f3bb57c9f6e46fcada87a4e0))

- **k8s**: Watch-based pod state cache with multi-namespace fan-out and node state ([`46d7b85`](https://github.com/finos/open-resource-broker/commit/46d7b850d870e65336a14bcf72c9a01aacd43c20))

- **k8s-legacy**: Consolidate legacy k8s plugin under orb k8s-legacy ([`1b5beed`](https://github.com/finos/open-resource-broker/commit/1b5beedf91eae830b280797dcebcfb3d8bb31cfb))

- **k8s/config**: Forbid unknown keys and validate namespace, context, kubeconfig_path and label_prefix ([`d3412c7`](https://github.com/finos/open-resource-broker/commit/d3412c77a0a47d83267628c9cc6c2482551a972f))

- **k8s/metrics**: Emit active_pods, active_requests, apiserver_latency, circuit_breaker_state ([`aaca234`](https://github.com/finos/open-resource-broker/commit/aaca234f0d11cf8488583308403d910d08367931))

- **k8s/metrics**: Prometheus metric surface wired into handler and watcher hot paths ([`21a2480`](https://github.com/finos/open-resource-broker/commit/21a248082bf312549fbb4b64a457105e055ddc4f))

- **k8s/metrics**: Surface prometheus_client REGISTRY on /metrics endpoint ([`23f456e`](https://github.com/finos/open-resource-broker/commit/23f456e6adb9e1d6b24a36e0d6946b4d024dbac7))

- **k8s/strategy**: Implement get_cli_provider_config and other missing classmethods to match aws parity ([`d333954`](https://github.com/finos/open-resource-broker/commit/d333954d71caa2fc2de2bf8c1a0d6f2525eb3994))

- **observability**: Add OpenTelemetry foundation (config + bootstrap skeleton) ([`8485d2e`](https://github.com/finos/open-resource-broker/commit/8485d2e6a5abb6e8dc2d2e9c1cf34a32f5b12c61))

- **observability**: Delete homegrown MetricsCollector, add FastAPI spans + telemetry status endpoint ([`284fc68`](https://github.com/finos/open-resource-broker/commit/284fc68cbf28d9e72ff4fe1be177cd33515c758c))

- **observability**: Migrate AWS + k8s provider metrics to OpenTelemetry ([`741b8d2`](https://github.com/finos/open-resource-broker/commit/741b8d2db47f26f5207726710412d1803afe95ad))

- **providers**: Add get_cli_provider_config classmethod slot on base ProviderStrategy ([`10126e0`](https://github.com/finos/open-resource-broker/commit/10126e00de3f41f97648f24cefb73825f862a7a2))

- **providers**: Add TemplateExampleGeneratorRegistry mirroring other per-provider registries ([`bc58943`](https://github.com/finos/open-resource-broker/commit/bc58943e93038a7a5a64bcd83696b52ccad295de))

- **providers**: Declared UI column schema + AWS impl + UI merge ([`45e9d88`](https://github.com/finos/open-resource-broker/commit/45e9d88536e21d9f9f00a181927bfd1d39c854dc))

- **providers**: ProviderError + get_resource_id_pattern classmethod ([`54cedd9`](https://github.com/finos/open-resource-broker/commit/54cedd9a31a5c25276013b29cf303e60d4c3dfc5))

- **providers**: Registry hardening — instance-name lookup, provider-agnostic discovery, credential-enum classmethods on base ABC ([`dc5594f`](https://github.com/finos/open-resource-broker/commit/dc5594f9b678b1cef9ee6f72ba4d6300af10771e))

- **providers/aws**: Consolidated handler contracts + weighted-capacity release policy ([`6e3322c`](https://github.com/finos/open-resource-broker/commit/6e3322c72c82cf8d108b1ed0e66718e7aaf88a05))

- **registry**: Fail-fast SimpleRegistry + bootstrap provider-completeness assertion ([`c668565`](https://github.com/finos/open-resource-broker/commit/c668565047329d34a06372a49e185cb9ee37096e))

- **rest**: Add GET providers list endpoint and add total_count to requests list response ([`8f562ad`](https://github.com/finos/open-resource-broker/commit/8f562ad026cdca1e87e27416cbc355411179064e))

- **sdk**: Add deprecation shims for legacy region/profile surface pending v2 removal ([`fe4dba3`](https://github.com/finos/open-resource-broker/commit/fe4dba3e5dff20f0175c2c0d33cf9348f3a6eac1))

- **sdk,monitoring**: Unwrap Paginated results + storage.deserialize health probe + Go SDK fixes ([`8778239`](https://github.com/finos/open-resource-broker/commit/877823928ffc09b37c424055fce49aa64d797e68))

- **server**: Embedded UI runtime + wheel packaging + [ui] extra ([`a0631b0`](https://github.com/finos/open-resource-broker/commit/a0631b04b8a069dfa8e0181ccfd161058c95dd07))

- **storage**: File-lock JSON backend writes to prevent cross-process lost-update ([`1235ea7`](https://github.com/finos/open-resource-broker/commit/1235ea7146e5ccc2cb2fc030b948952a7d263973))

- **storage**: Optimistic concurrency control on SQL writes ([`2daa715`](https://github.com/finos/open-resource-broker/commit/2daa7155a7181a4b9f0ddd936819a62b405efd48))

- **storage**: SQL schema + Alembic migrations + typed repositories ([`08fa90e`](https://github.com/finos/open-resource-broker/commit/08fa90e73607bd249bb856a2612dfd27673091f8))

- **ui**: Reflex web UI scaffold + shared component library + pages ([`6d1ff18`](https://github.com/finos/open-resource-broker/commit/6d1ff1805f0bb052ea3c7b72dddded642f365c03))

- **ui**: Scaffold embedded reflex ui config ([`7a8f1c6`](https://github.com/finos/open-resource-broker/commit/7a8f1c63c78a604f58c26ea7c6e0de279c12b4b6))

- **ui**: Shared list_page_shell + cursor pagination + unit tests ([`cd2568f`](https://github.com/finos/open-resource-broker/commit/cd2568fb885393c132e2e300b6ca291d3e6f3edc))

- New `[k8s]` extra: modern first-class Kubernetes provider with Pod, Deployment, StatefulSet, and Job handlers, watch-based ingestion, startup reconciliation, and orphan garbage collection. Install with `pip install "orb-py[k8s]"`. See `docs/root/providers/kubernetes/index.md` for the full reference.
- New `[all-providers]` meta-extra: pulls in all currently implemented providers.
- New `[monitoring-aws]` extra: AWS-specific OpenTelemetry boto instrumentation (previously bundled inside `[monitoring]`).
- New `[test-aws]` extra: moto + response-mocking deps for AWS test suites.
- Architecture test `test_boto3_leak_detection.py`: asserts boto3/botocore are never imported outside `providers/aws/` except by guarded backward-compat shims.
- Unit tests `test_no_provider_install.py`: verifies ORB core modules boot cleanly when AWS deps are absent.
- Third-party provider plugin discovery via the `orb.providers` entry-point group. Plugins are loaded by `discover_provider_plugins()` after the built-in providers register; failures are logged and tolerated so a broken plugin cannot prevent ORB from starting. See `docs/root/providers/kubernetes/plugin-authoring.md` for the plugin contract and a worked Kubeflow MPIJob example.
- `KubernetesProviderStrategy.register_handler` classmethod: plugin extension point for attaching a new `provider_api` handler to the Kubernetes provider without forking the strategy.
- Kubernetes provider documentation under `docs/root/providers/kubernetes/`: overview, configuration reference, handlers guide, authentication guide, RBAC example, migration guide from `orb.k8s_legacy`, and plugin-authoring walkthrough.

### Performance Improvements

- **k8s**: Cache controller-status GET + rv=0 fallback LIST on status polls ([`3fe583f`](https://github.com/finos/open-resource-broker/commit/3fe583fd988dc5e05f0f683251bd4c95084f6314))

- **k8s/orphan-gc**: Parallelise orphan deletes with asyncio.gather + semaphore ([`70584be`](https://github.com/finos/open-resource-broker/commit/70584be93e42f874527c458f700a2e665f9b8cef))

- **k8s/reconciliation**: Parallel per-namespace fan-out; gate is_healthy on completion ([`5963f76`](https://github.com/finos/open-resource-broker/commit/5963f76edb8624dbb1cec394e8723db3d1e10f4f))

- **k8s/watch**: Per-key mark-stale locks ([`80119e2`](https://github.com/finos/open-resource-broker/commit/80119e2b8beef764fecf46c5677c356f1366b794))

### Refactoring

- JSONSerializer.serialize/deserialize_enum delegate to shared utility ([`26e8add`](https://github.com/finos/open-resource-broker/commit/26e8add9aa87868091295acaa0a512093cab6c0b))

- Purge AWS-shaped region and profile from provider-agnostic layers ([`32cf4c5`](https://github.com/finos/open-resource-broker/commit/32cf4c5351233d7e5ec2ad7d5f3f8cba8ad50d37))

- Remove dead REQUEST_STATUS_COMPLETED constant; consolidate _TERMINAL_STATUSES ([`934ad2c`](https://github.com/finos/open-resource-broker/commit/934ad2ccd4267479cb2ada4c0d7bf3f0d441b22b))

- Remove local _deep_merge in pod_spec — repoint to shared deep_merge util ([`3e51f31`](https://github.com/finos/open-resource-broker/commit/3e51f31c1ffcb80abb753b6c4d4f0003db870619))

- Reuse _build_connection_string in storage_command_handlers alembic path ([`1f52383`](https://github.com/finos/open-resource-broker/commit/1f523834006478efa46794c99096e8a92e64d2ed))

- **app**: Introduce ports for application->infrastructure leaks (Epic E4) ([`3accb54`](https://github.com/finos/open-resource-broker/commit/3accb544299b9e4a90ebd2feaeef91b4ff282a66))

- **app**: Introduce SystemInfoPort for os/psutil access in system query handlers ([`817bd6f`](https://github.com/finos/open-resource-broker/commit/817bd6f6c6e634c11a384cc6566e53abecf18456))

- **aws**: Credential-enum classmethods, generic error helper naming, defaults loader alignment ([`9a0ca2e`](https://github.com/finos/open-resource-broker/commit/9a0ca2eec89f8b55ad0277fc3ddfaf48d07ed8b0))

- **aws**: Extract ec2_fleet example templates and fulfilment helper ([`9ec6631`](https://github.com/finos/open-resource-broker/commit/9ec6631f86d5571652a6eba2c1d1b730a16938de))

- **aws**: Extract launch-template cleanup from AWSHandler god object ([`4d5ddae`](https://github.com/finos/open-resource-broker/commit/4d5ddae78757a50c83ea845a8ebb6c1424e6b8b6))

- **aws**: Mark service-locator in auth from_config as intentional ([`adccaf1`](https://github.com/finos/open-resource-broker/commit/adccaf10ae6abaaf9bddba0fde3f42b5e8ba2f11))

- **cli**: --provider-type via shared parent parser ([`f7e5ef9`](https://github.com/finos/open-resource-broker/commit/f7e5ef96f515fdd3808a33d5626431658851fdf3))

- **cli**: Remove --region and --profile from top-level init parser ([`e4d2f5f`](https://github.com/finos/open-resource-broker/commit/e4d2f5ff8f6eebd0a3fe9d9946a8c2b437979cd2))

- **config**: Purge region/profile from ConfigurationPort per pre-#275 architecture ([`a82d917`](https://github.com/finos/open-resource-broker/commit/a82d917dbce570fc700a2045b9bdf6759a5dbade))

- **config,cli,sdk**: Remove ConfigurationPort provider_name and provider_type overrides ([`fc16c95`](https://github.com/finos/open-resource-broker/commit/fc16c953eaaea376ed788a7ad03beb48125196b6))

- **di**: Move DI framework from domain to infrastructure layer ([`ec630ad`](https://github.com/finos/open-resource-broker/commit/ec630ad29a87c9479e9955936116fe1735f2aa7e))

- **domain**: Move argparse ProviderCLISpecPort out of domain layer ([`5c780a6`](https://github.com/finos/open-resource-broker/commit/5c780a6068507f1f217db44cd12e532d02b6f902))

- **domain**: Provider-neutral naming, drop AWS-shaped defaults ([`c5fea73`](https://github.com/finos/open-resource-broker/commit/c5fea731f53d67bee9c6feeddbf8c14b2a0d8874))

- **error**: Finish extraction of ErrorCategory/response/context from god object ([`11452c3`](https://github.com/finos/open-resource-broker/commit/11452c37cbf9f5bd9383643290e48e92a17fad75))

- **hostfactory**: Extract stateless status-mapper functions ([`f0f659b`](https://github.com/finos/open-resource-broker/commit/f0f659baa3d84f3d30f877cc3d05d7701fa0e567))

- **interface**: Replace get_container service-locator with constructor injection ([`0c769e2`](https://github.com/finos/open-resource-broker/commit/0c769e241c12bce96265ad20c23e7a598bc6d979))

- **k8s**: Decompose provider strategy into services, add cancellation and configurable naming ([`2745589`](https://github.com/finos/open-resource-broker/commit/2745589f49ea191a595d782bba1a5d902076cb75))

- **k8s**: Derive template adapter supported-fields from domain model_fields ([`7fb6cfd`](https://github.com/finos/open-resource-broker/commit/7fb6cfdd9af764c9b9d1dc0001284b6e90452499))

- **k8s**: Drop Request dependency from release_hosts and resolve namespace from resource labels ([`1ddfa4e`](https://github.com/finos/open-resource-broker/commit/1ddfa4e5d12996d93ba64a6d6630fc308024832d))

- **k8s**: Move handlers under providers/k8s/infrastructure/handlers to mirror aws layout ([`30d3819`](https://github.com/finos/open-resource-broker/commit/30d38197e54c1ebe65c99ebf68b5aa141617087c))

- **k8s**: Slim kubeconfig-context credential-source labels ([`041a95f`](https://github.com/finos/open-resource-broker/commit/041a95f41b2ff8b9b6575432c9cd96dcb9240188))

- **k8s**: Unify template env field name (environment_variables -> env) ([`32f63cf`](https://github.com/finos/open-resource-broker/commit/32f63cf4b870461a358a128e54890d351c529421))

- **k8s/handlers**: Defer reconciliation and watch imports to break module-load fan-out ([`4fee660`](https://github.com/finos/open-resource-broker/commit/4fee660a2d97abf21e63a3d3f3799568b2cf5994))

- **k8s/handlers**: Extract namespace, label and pod-state helpers to shared subpackage ([`46bc832`](https://github.com/finos/open-resource-broker/commit/46bc8327a5e42396d1c14381b4abcabf40e3d8dd))

- **k8s/handlers**: Wire base_handler delegation to shared subpackage utilities ([`213e568`](https://github.com/finos/open-resource-broker/commit/213e568bc1478e8d502a2a112e5f2398cba42119))

- **k8s/resilience**: Declare explicit RetryClassifierPort inheritance for nominal typing ([`85f3eab`](https://github.com/finos/open-resource-broker/commit/85f3eab2cec99a54104f2a21645585662a7dcedf))

- **k8s/strategy**: Inject NativeSpecService via constructor and remove service-locator fallback ([`b2cc090`](https://github.com/finos/open-resource-broker/commit/b2cc0901ea3163c3365770c106b4216cd37be5e4))

- **observability**: Address static-analysis findings ([`a5db96d`](https://github.com/finos/open-resource-broker/commit/a5db96dc927a1729bcc7ed92664f17c742a348bf))

- **observability**: Apply code-quality review fixes ([`54eee3e`](https://github.com/finos/open-resource-broker/commit/54eee3ee5c7e9522df8e4fd59e05e4666e8e2e2a))

- **observability**: Close file-exporter handle on failed exporter init ([`6409892`](https://github.com/finos/open-resource-broker/commit/64098924e5e41b7d0c78fc77b38f8411d6797d18))

- **observability**: Hold telemetry lifecycle flags on a state object ([`4d26a2a`](https://github.com/finos/open-resource-broker/commit/4d26a2a1373edf4096d61417d622f4499054ce57))

- **observability**: Use contextlib.suppress for intentional swallow-excepts ([`1b0e84b`](https://github.com/finos/open-resource-broker/commit/1b0e84b6c3c5d544ac05853e56a35b1502f4d920))

- **providers**: Break k8s->aws import via neutral NativeSpec protocol ([`8b9b7e0`](https://github.com/finos/open-resource-broker/commit/8b9b7e011512c2eccd49641fa56b91289b8fe413))

- **providers**: Extract provider selection policy from ProviderRegistry ([`642b416`](https://github.com/finos/open-resource-broker/commit/642b416ad570e96733c133c70649220216baac8d))

- **providers**: Route select_active_provider overrides through method args instead of port state ([`d4087f7`](https://github.com/finos/open-resource-broker/commit/d4087f74c20302f9e6c4bcbad3100dde0384b2a3))

- **providers,infra**: Reduce get_container service-locator usage ([`c036746`](https://github.com/finos/open-resource-broker/commit/c036746755774f85d581f275da21bb94ae216da5))

- **resilience**: Route non-retryable exception classification through provider-registered port ([`e1ecb91`](https://github.com/finos/open-resource-broker/commit/e1ecb913b8874c371e05bb4529f15cddf8c046a8))

- **resilience**: Route non-retryable exception classification through provider-registered port ([`c70e36a`](https://github.com/finos/open-resource-broker/commit/c70e36ae2e03c328525d14968aed38ca0887623b))

- **shared**: Remove hardcoded aws references from shared config, dashboard, sdk and init docstrings ([`9bda557`](https://github.com/finos/open-resource-broker/commit/9bda5576c96bd4d47745bbb0fa7e92d30a856076))

- **storage**: Collapse 5-class storage factory chain to direct registry call ([`4de62dc`](https://github.com/finos/open-resource-broker/commit/4de62dc7a1b304d808753e2b32bd88f825a4f268))

- **template**: Restore port-injected pattern in TemplateGenerationService ([`3c31632`](https://github.com/finos/open-resource-broker/commit/3c316325dd95e9ff545f13e334041e6f65b3fac6))

- **tests**: Migrate k8s tests from tests/unit/providers/k8s/ to tests/providers/k8s/unit/ for per-provider layout ([`5969776`](https://github.com/finos/open-resource-broker/commit/5969776f10351a04b98db09f500041d4b1f785dc))

- **tests**: Rename tests/providers/aws/moto/ to tests/providers/aws/mocked/ for provider-neutral convention ([`4e1a839`](https://github.com/finos/open-resource-broker/commit/4e1a839e476c3af990383292af9371f0a0dd5f38))

- **ui**: Shared cell formatters + drawer last_refresh cleanup ([`cb00c58`](https://github.com/finos/open-resource-broker/commit/cb00c588c78fd97d9a34609c87db347c33045167))

- **ui**: Unify list-page toolbar, filter row, load-more, error banner, skeleton ([`99b7cc2`](https://github.com/finos/open-resource-broker/commit/99b7cc23af2a250fe4fff1fdf289d5742d1f1765))

- **ui/config**: Reuse list_page_shell + list_grid_view for consistency ([`33cb81c`](https://github.com/finos/open-resource-broker/commit/33cb81c5f0adcfe94e66c59e69ddf18319e3f880))

### Testing

- Add SimpleRegistry and LaunchTemplateCleanupService unit tests ([`d781074`](https://github.com/finos/open-resource-broker/commit/d78107425f15ccaafcaafee9a3c8715df5844cae))

- Coverage for provisioning checkpoint, ACQUIRING supervisor, template filter, resilience, and init handler ([`519923c`](https://github.com/finos/open-resource-broker/commit/519923c3f6428df258941434f10a59b763db5c5e))

- Coverage for routers, middleware, server runtime, and integration paths ([`7505ab8`](https://github.com/finos/open-resource-broker/commit/7505ab82cdfa1faf5432860f69d22dd6787a6d93))

- Fix latent failures + reconcile k8s tests with main; RBAC/e2e/CodeQL coverage ([`aa99279`](https://github.com/finos/open-resource-broker/commit/aa9927998ae95fb79e5fa380df5e5ad00f1440c0))

- Shared conftest + import-guards + storage-deserialize health probe ([`c333b46`](https://github.com/finos/open-resource-broker/commit/c333b461085b14cdf683cc0c132cd2424f7744db))

- Unit + architecture coverage for domain, storage, application, orchestrators ([`5ea9ebb`](https://github.com/finos/open-resource-broker/commit/5ea9ebb3b7347a44da0bd7558b3b6601a003e6fd))

- Update start_daemon_services test to target renamed helper after rebase ([`607f779`](https://github.com/finos/open-resource-broker/commit/607f779ecc862e9ce1ecb1369bd4093cd296d8b9))

- **api**: Stop SSE role-gate test from draining the stream body ([`7d205e1`](https://github.com/finos/open-resource-broker/commit/7d205e1822fcce26e3c5f405d5113dba053afa6e))

- **k8s**: Add delivery-surface tests exercising CLI, MCP, REST, and SDK against a mocked API server ([`f28349a`](https://github.com/finos/open-resource-broker/commit/f28349aab20d989267d48d587a1ae514c07d8700))

- **k8s**: Add negative scenarios for rbac denial, quota, rate limit, and unreachable context ([`e70b748`](https://github.com/finos/open-resource-broker/commit/e70b748953231716790e731e399dd56bed0cff5b))

- **k8s**: Add template-shape parity drift-guard ([`d5ba883`](https://github.com/finos/open-resource-broker/commit/d5ba883ad76bf5c596d4921eccad7e86cd14ea0b))

- **k8s**: Backfill unit coverage for K8sClient, TemplateAdapter and mocked check_hosts_status ([`6f2ca15`](https://github.com/finos/open-resource-broker/commit/6f2ca15eace09c25ba918f23487c2aa7e54d643b))

- **k8s**: Cover cancel-mode dispatch routing in the strategy stub tests ([`25499cd`](https://github.com/finos/open-resource-broker/commit/25499cdbbf0d2f893baa4a642d982358c5fe3622))

- **k8s**: Eliminate sleep-based rendezvous and permanent skip in favour of deterministic primitives ([`acb5d1d`](https://github.com/finos/open-resource-broker/commit/acb5d1d26d101084316a8ad9e374ac96a91fc6b4))

- **k8s**: Handler coverage — Pod, Deployment, StatefulSet, Job acquire/release/status ([`a2625e5`](https://github.com/finos/open-resource-broker/commit/a2625e5f2b23e20b056bee7b4eb2d972184a55e2))

- **k8s**: Mocked lifecycle, DI wiring and error-path parity with aws test suite ([`3fe08ba`](https://github.com/finos/open-resource-broker/commit/3fe08ba3450807567cc12fba60ff3703a5d9ac92))

- **k8s**: Refuse-and-raise semantics + post-rebase import/registry fixes ([`aeda63d`](https://github.com/finos/open-resource-broker/commit/aeda63db12ec106ce5b1fcb93fe8629fb55e773a))

- **k8s**: Register retry classifier suite-wide to kill real retry-sleeps ([`976ad0b`](https://github.com/finos/open-resource-broker/commit/976ad0bc580ad4e7d3d3bf65a204199cbf852c0d))

- **k8s/contract**: Add contract test scaffolding inheriting from shared base contract classes ([`baaa16f`](https://github.com/finos/open-resource-broker/commit/baaa16f6ba90c3748f7c24ad10f7015ac0bdd9b4))

- **k8s/contract**: Correct acquire_resource_ids_are_stable scenario for kmock state reset ([`80d3dbc`](https://github.com/finos/open-resource-broker/commit/80d3dbc351be27fb55569d5a0852651bf01d958a))

- **k8s/live**: Add live-test conftest with label-scoped cleanup and --run-k8s gate ([`12a6f4e`](https://github.com/finos/open-resource-broker/commit/12a6f4e2321205a57d8692a4d8007d1919fb7b69))

- **k8s/live**: Scaffold fourteen live-cluster scenarios behind --run-k8s flag ([`84848ff`](https://github.com/finos/open-resource-broker/commit/84848ffedfed8beab156fae92824d88a34ac1f58))

- **providers**: Aws error-propagation naming, plugin discovery, and registry fallback coverage ([`628b5f0`](https://github.com/finos/open-resource-broker/commit/628b5f0b84da5c7823aa03d136cd5de858b5dc56))

- **providers/aws**: Weighted-capacity + eventual-consistency tolerance in live tests ([`6525700`](https://github.com/finos/open-resource-broker/commit/652570005b4c94fc59f9482dd2300c4ba5ced63a))

- **storage**: SQLQueryBuilder abstract-method regression suite ([`749ed51`](https://github.com/finos/open-resource-broker/commit/749ed515a4ec3c485ab58f9f72a637ae8cd2abea))

- **ui**: Expand unit + state-integration coverage; guard bundle port ([`9c3cc5c`](https://github.com/finos/open-resource-broker/commit/9c3cc5cb3e8d8b5f7f4a0802d7389d9f175ad877))

---

**Detailed Changes**: [v1.7.0...v1.8.0](https://github.com/finos/open-resource-broker/compare/v1.7.0...v1.8.0)

### Additional Release Information

#### Deprecated aliases

The following backward-compat aliases are available on the `Template` model
and will be removed in the next major release:

| Old name | New name | Notes |
|---|---|---|
| `instance_type` | `machine_type` | Accepted by `model_validate` and `__init__`; emits `DeprecationWarning` in Python |
| `instance_profile` | `machine_role` | Accepted by `model_validate` and `__init__`; emits `DeprecationWarning` in Python |

#### Changed

- The legacy Symphony-on-Kubernetes HostFactory plugin is now bundled with `orb-py` as an optional install extra rather than as a separate `open-resource-broker` PyPI package.  Install with `pip install "orb-py[k8s-legacy]"` and invoke via `orb k8s-legacy <command>`.  See `docs/root/operational/from-open-resource-broker.md` for details.  Runtime semantics are unchanged.

#### Operational changes

- **Daemon token file at `<work_dir>/server/orb-server.token`.**
  When `orb server start` is invoked (daemon or `--foreground` mode), a
  random bearer token is written to `<work_dir>/server/orb-server.token`
  with mode `0600`.  The CLI reads this file to authenticate loopback admin
  requests such as `orb server reload`.  The file is removed when the daemon
  exits.  Operators who snapshot the work directory should exclude
  `*.token` from backups.

- **`allow_destructive_admin` config field (default `false`).**
  Administrative endpoints that can wipe state (purge, bulk-delete, etc.)
  now require `allow_destructive_admin: true` in the server config.  The
  field defaults to `false` and must be opted in explicitly.

- **SQL storage strategy applies Alembic migrations on startup.**
  When `storage.strategy` is `sql`, the server now runs `alembic upgrade
  head` automatically on startup.  Operators using a managed database
  (RDS, Aurora) should ensure the database user has DDL privileges, or run
  migrations out-of-band with `orb db upgrade` before starting the server
  with `allow_auto_migrate: false`.

## v1.7.0 (2026-06-23)

### Bug Fixes

- Catch ImportError/ValueError from find_spec in provider bootstrap ([`1ce6df9`](https://github.com/finos/open-resource-broker/commit/1ce6df9988a2b654f77ee9a2348665b0c18b4e6d))

- **app**: Read-through sync for ListReturnRequestsHandler ([`57e9fa5`](https://github.com/finos/open-resource-broker/commit/57e9fa55871917dacbf8e69cd6c1d2ac2cba4519))

- **application**: Propagate ProviderContractError instead of swallowing ([`b5d718c`](https://github.com/finos/open-resource-broker/commit/b5d718c2a4ea5017417fa34bfa649afd11d08b69))

- **asg**: Exclude Detaching/Detached instances from capacity decrement ([`f8991b4`](https://github.com/finos/open-resource-broker/commit/f8991b4d0c0c5b62ed1f4d51bfafbaed53b1c2d7))

- **asg**: Guard release_instances against double capacity decrement ([`c20adb7`](https://github.com/finos/open-resource-broker/commit/c20adb7fe60a5d2442b738d0a46f940680b08991))

- **asg**: Membership filter falls back to all on empty/uncertain response ([`e7c4a7e`](https://github.com/finos/open-resource-broker/commit/e7c4a7e520cd0c7a9f9bfbb25ce741aaf4e80ef1))

- **auth**: Harden four auth security issues ([`d794add`](https://github.com/finos/open-resource-broker/commit/d794add5c78b7744190e20e994eec66c73032baf))

- **auth/cognito**: Cache JWKS and offload fetch via asyncio.to_thread ([`622cd6f`](https://github.com/finos/open-resource-broker/commit/622cd6f29de343573ec7b0b05ff33542433df728))

- **auth/cognito**: Raise on non-2xx JWKS responses ([`d45e097`](https://github.com/finos/open-resource-broker/commit/d45e09701d00aaef3739de144c13c0cfc2a82649))

- **cleanup**: Delete ASG and fleets correctly for weighted-capacity templates ([`92116b5`](https://github.com/finos/open-resource-broker/commit/92116b5620b4c2668da07445c12a9033de89ee73))

- **cleanup**: Fix EC2Fleet cleanup_e2e for maintain, request, and instant fleet types ([`d29c19a`](https://github.com/finos/open-resource-broker/commit/d29c19aa29f513c7f86b36c2feac6e63b862c8af))

- **config**: Bootstrap defaults registry before iteration ([`729752c`](https://github.com/finos/open-resource-broker/commit/729752cb72107ef57247ce2ef5bd731a28e82d34))

- **deps**: Bump lxml to >=6.1.0 (CVE-2026-41066) ([`5aef5f2`](https://github.com/finos/open-resource-broker/commit/5aef5f21c749fdcbdbfd302f355b348bc09eafa4))

- **deps**: Keep boto3 in core; [aws] extra is forward-compat alias ([`a93a0aa`](https://github.com/finos/open-resource-broker/commit/a93a0aa81e0d2bd7f50b79c7f98a40823186782e))

- **deps**: Regenerate uv.lock to clear msgpack CVE GHSA-6v7p-g79w-8964 ([`db88b2f`](https://github.com/finos/open-resource-broker/commit/db88b2f9104b96c07b2196144d1d7433abda866d))

- **deps**: Upgrade cryptography to 49.0.0 ([`ac14811`](https://github.com/finos/open-resource-broker/commit/ac1481172ab4fb7d74a2ad9332db7889cf06d045))

- **domain**: Move FollowUpContext to domain layer ([`7166325`](https://github.com/finos/open-resource-broker/commit/7166325fcc43e53c370e8892b49d9121b52e4879))

- **dto**: Private_ip_address Optional[str]=None instead of "" ([`20914eb`](https://github.com/finos/open-resource-broker/commit/20914eb096d177f871a6049ed7834c260db216dd))

- **dto**: Serialize MachineDTO.tags as plain dict ([`31ca6c0`](https://github.com/finos/open-resource-broker/commit/31ca6c0d2a33de33d24e2f2c99a6ce97e567a7c3))

- **handler/asg**: Always fetch group details when group_ids known ([`b8870c4`](https://github.com/finos/open-resource-broker/commit/b8870c4495b71bf383980fac52bc6f8e239d1c92))

- **handler/ec2-fleet**: Set resource_id on instant fleet machine stubs ([`e011f6e`](https://github.com/finos/open-resource-broker/commit/e011f6e34621dcc80ee94d689e03ba8a8d7b39ae))

- **health**: Only register dynamodb health check when DynamoDB storage is configured ([`6fb15ac`](https://github.com/finos/open-resource-broker/commit/6fb15ac74549414b9743fa83d5bcd6377c1d8aba))

- **live-tests**: Use profile-aware boto3 clients in multi-* termination tests ([`18b9cea`](https://github.com/finos/open-resource-broker/commit/18b9cea106058a2bdf9838f065cb83c271a894a4))

- **machine-sync**: Backfill missing resource_id from provider state ([`6d3439a`](https://github.com/finos/open-resource-broker/commit/6d3439adf8f41fa802d502ab6170661604116d91))

- **make**: Include [api] extra when running live AWS tests ([`fe98fed`](https://github.com/finos/open-resource-broker/commit/fe98fed50a3e7493bbc256472c2780fdf077e79b))

- **mcp**: Bootstrap Application before constructing MCP server ([`8958d27`](https://github.com/finos/open-resource-broker/commit/8958d2757adbc6be23b24db041f994f722192fdf))

- **return**: Write IN_PROGRESS on termination accept ([`e14d795`](https://github.com/finos/open-resource-broker/commit/e14d795b73e7437dc30b4f04640cc8994ea3f4b3))

- **scheduler/hf**: Surface ProviderFulfilment capacity fields in response ([`57dbd37`](https://github.com/finos/open-resource-broker/commit/57dbd37e0f02e2e6fd84bd9445c50300550099d7))

- **sdk**: Accept request_id (singular) as alias in get_request_status ([`ad1cb69`](https://github.com/finos/open-resource-broker/commit/ad1cb69c407f01d7be4cc43799cf956944a69b29))

- **sdk**: Prevent ORB scheduler config dict from being absorbed as string override ([`3489526`](https://github.com/finos/open-resource-broker/commit/34895269071ae59cb0e64e092dd4f0f72cbda468))

- **security**: Allowlist provider_type in dynamic module import ([`7d088be`](https://github.com/finos/open-resource-broker/commit/7d088be73dbb87d0e9960e6c7f6055d76037b2fe))

- **status**: Guard COMPLETED against partial-fulfillment race for async providers ([`186d6d7`](https://github.com/finos/open-resource-broker/commit/186d6d77b109a93232520da2f15ec42d81b41352))

- **storage**: Clean up availability probing and storage registration typing ([`8d9dda1`](https://github.com/finos/open-resource-broker/commit/8d9dda15124226b372cd831d83ed5802ff412f36))

- **storage**: Derive valid storage strategies from registry ([`8452ada`](https://github.com/finos/open-resource-broker/commit/8452ada235a21657b8915059a7d4875eb3f62a44))

- **storage**: Give AWSClient dynamodb accessors, drop raw-client handoff ([`07bf409`](https://github.com/finos/open-resource-broker/commit/07bf409efadb6c142c6a7cba5061fd9135509519))

- **storage**: Repair broken SQL/DynamoDB strategies + add cross-backend contract tests ([`f7b2b01`](https://github.com/finos/open-resource-broker/commit/f7b2b01d050e286954f54926015d4ccb4870cc80))

- **storage**: Serialise bool before int in DynamoDB converter ([`8b1d0d0`](https://github.com/finos/open-resource-broker/commit/8b1d0d043ab0a59bbfd7f65a6ecfbaecb73bbb84))

- **storage**: Stop double-parsing datetimes on DynamoDB read ([`c2aecfc`](https://github.com/finos/open-resource-broker/commit/c2aecfc1ab7cdf915d4decdad8569ecb66b6adaf))

- **strategy**: Offload check_hosts_status to thread pool ([`9237798`](https://github.com/finos/open-resource-broker/commit/9237798025d2f86b912705ed5a4019efce4517e1))

- **test**: Assign ephemeral port per ORB server instance; capture stderr ([`c49b130`](https://github.com/finos/open-resource-broker/commit/c49b1306badd770f9caa75ba0b1ea67ae13f5df6))

- **test**: Correct repo_root path depth in live conftest ([`d1986ce`](https://github.com/finos/open-resource-broker/commit/d1986cee4cf1d4f647ed61a93adc6284f35dd129))

- **test**: Export AWS_PROFILE/AWS_REGION from ORB config in live conftest ([`6b48893`](https://github.com/finos/open-resource-broker/commit/6b48893379ca5fa9bd2719e216e74b59b2b79abd))

- **test**: Live conftest checks ~/.orb/config.json before repo fallback ([`c9dbdeb`](https://github.com/finos/open-resource-broker/commit/c9dbdeb6cc6798531308ed711a5d664af61c504b))

- **test**: Live conftest reuses ORB's own config-discovery ([`08348d8`](https://github.com/finos/open-resource-broker/commit/08348d8c2c043f7fbb7141fbbbc5767eefe011c5))

- **test**: Make TemplateProcessor path resolution robust ([`68ca78d`](https://github.com/finos/open-resource-broker/commit/68ca78d0c93694753ce87afe7587f398d46ea454))

- **test**: Point fixtures at config/ subdir ([`c98e048`](https://github.com/finos/open-resource-broker/commit/c98e048222c9f59c6b727c95715e9a2050a84698))

- **test**: Restore cfg_port in _inject_moto_factory handlers ([`fcc971c`](https://github.com/finos/open-resource-broker/commit/fcc971ca215f42c9f3082b7dc7d848fd76b608e7))

- **test**: Use canonical registration in delegate test ([`82a1be6`](https://github.com/finos/open-resource-broker/commit/82a1be69fe67f4ffcdd68ad126be9f622a1592b8))

- **test**: Wrap handler construction in RequestDTOFactory patch ([`5f90f71`](https://github.com/finos/open-resource-broker/commit/5f90f714daae87c2ef8bdb1a3a9631c0a75c6590))

- **test/cleanup**: Mock _fleet_has_no_remaining_instances on partial-return tests ([`dd4c390`](https://github.com/finos/open-resource-broker/commit/dd4c3903a21011eadbb5fc4f6ef1b8b36d0e9ac8))

- **test/cleanup-e2e**: Bump fleet/ASG deletion wait to 300s ([`148a3a8`](https://github.com/finos/open-resource-broker/commit/148a3a8ff5a2310fcb81ca421e2465e1d50f06de))

- **test/cleanup-e2e**: Poll return via get_request_status not list_return_requests ([`0a1c7b1`](https://github.com/finos/open-resource-broker/commit/0a1c7b153956a101941d8fe892005c5d9996988b))

- **test/cleanup-e2e**: Relax instance-count assertion for weighted fleets ([`a1c1d85`](https://github.com/finos/open-resource-broker/commit/a1c1d85b6c0e89026393460764387eaec1d7305a))

- **test/live**: Bypass injected fake AWS credentials in cleanup-e2e and onaws ([`e595e88`](https://github.com/finos/open-resource-broker/commit/e595e88a31a936fdf90e3c22d755b6df2b27b3ab))

- **test/live**: Correctly detect weighted templates by resolving actual template config ([`45b34d0`](https://github.com/finos/open-resource-broker/commit/45b34d00c6b0847488abc13c00b2f0180704af58))

- **test/live**: Lazy-init boto3 clients in sdk, mcp, and rest-api test files ([`b9de7bc`](https://github.com/finos/open-resource-broker/commit/b9de7bc335a20f3eac24087785dc03764dfef1b5))

- **test/live**: Lazy-init boto3 clients to honour fixture-set AWS_PROFILE ([`e95afb5`](https://github.com/finos/open-resource-broker/commit/e95afb56947c8868db065bd69ba77712b7d96fc2))

- **test/live**: Pass profile_name to boto3 in remaining test files ([`61f7583`](https://github.com/finos/open-resource-broker/commit/61f7583d5ad032f61bd4953a4cc6dc11df0878cb))

- **test/live**: Skip partial-return capacity test when weighted scenario yields <2 instances ([`3792bd4`](https://github.com/finos/open-resource-broker/commit/3792bd417732fb2f01cd277a76297ce3ea26d87b))

- **test/live**: Use ASG instance WeightedCapacity when asserting partial return capacity ([`f917375`](https://github.com/finos/open-resource-broker/commit/f91737567f1227a8327b41dd905868ac4448cbfe))

- **test/live**: Validate privateIpAddress and fix ASG weighted-capacity cleanup ([`fd125ce`](https://github.com/finos/open-resource-broker/commit/fd125ce4e2eae03e2584ad4ecad53ef357816e49))

- **test/live**: Weight-lookup helpers log WARNING + propagate unexpected errors ([`0a2e86a`](https://github.com/finos/open-resource-broker/commit/0a2e86a2eaf9193789144a0ad26b35694ef88949))

- **test/live+handlers**: Remove invalid EndTime from DescribeFleetHistory, fix fleet_type comparison, and forward requested_count to describe_resource_instances ([`c8469ff`](https://github.com/finos/open-resource-broker/commit/c8469ff42a6dc0510d698f37aa02bc2c88755f21))

- **test/mcp**: Relax instance-count assertion for weighted fleets ([`2ab68e2`](https://github.com/finos/open-resource-broker/commit/2ab68e2268be37d8a0375e3c47c6df6bb05991fc))

- **test/multi**: Apply AWS_PROFILE env-var fallback for boto3 sessions ([`e77362e`](https://github.com/finos/open-resource-broker/commit/e77362e232c8adb35b48aae0d0036e71f48c14cc))

- **test/multi-ec2-fleet**: Filter fleet count by test session to ignore stale fleets ([`61d0f48`](https://github.com/finos/open-resource-broker/commit/61d0f4830c576409f1b517366703044a1682bd11))

- **test/partial-return**: Lookup fleet weight via describe_instances + Overrides ([`70d5170`](https://github.com/finos/open-resource-broker/commit/70d51705f87d376b1c2c68ea868e83e3deb39668))

- **test/partial-return**: Use fleet WeightedCapacity for capacity decrement ([`0f76707`](https://github.com/finos/open-resource-broker/commit/0f76707f08075fa9fd2e5092545f765c848ea872))

- **test/rest**: Narrow HTTPError.response Optional check ([`2dfa405`](https://github.com/finos/open-resource-broker/commit/2dfa40513bd4abcba2a613189ec58bf5c3ed9b2f))

- **test/rest**: Poll /requests/{id}/status and break on non-retryable 4xx ([`9a8b8d9`](https://github.com/finos/open-resource-broker/commit/9a8b8d9c853e9f20ced0e691eb39838279d51c56))

- **test/rest**: Raise per-request HTTP timeout from 60s to 120s ([`25c96d4`](https://github.com/finos/open-resource-broker/commit/25c96d48f093c890ff9e922a692254ba42581702))

- **test/rest**: Scheduler-aware request_id key in REST live tests ([`44d376a`](https://github.com/finos/open-resource-broker/commit/44d376a6be6833be3a3ffc4278ca902c90674902))

- **test/rest**: Use scheduler-appropriate key for template lookup ([`7c595cc`](https://github.com/finos/open-resource-broker/commit/7c595cc926a62cd3a7834075dc39f7de83c4d244))

- **test/scenarios**: Narrow exception handling in _load_template_vm_types ([`ce5741c`](https://github.com/finos/open-resource-broker/commit/ce5741cffba08b3bc346f6c6451f9061b1792a8f))

- **test/sdk**: Poll return completion via get_request_status ([`e04cb78`](https://github.com/finos/open-resource-broker/commit/e04cb781f739c2469c6679796aac71d5ca153216))

### Chores

- Align repo with FINOS requirements ([`8c3cacc`](https://github.com/finos/open-resource-broker/commit/8c3cacc0d8089e5557efa32f00f8e6a66fc3e15c))

- Ignore tests/providers/aws/live/run_templates/ artifacts ([`0bef7b3`](https://github.com/finos/open-resource-broker/commit/0bef7b382c9396fdb3e81b4cfb7458a87e6c27a1))

- Monthly dependency maintenance ([`9ead320`](https://github.com/finos/open-resource-broker/commit/9ead320a19ac0f4c282c57797c83980b12c1807d))

- Monthly dependency maintenance ([`c296366`](https://github.com/finos/open-resource-broker/commit/c2963666764f8714a5073196592baabc53254f94))

- Monthly dependency maintenance ([`170cf31`](https://github.com/finos/open-resource-broker/commit/170cf31e5852d3d49db40f9cf1e5e285ac400dac))

- Monthly dependency maintenance ([`09f0421`](https://github.com/finos/open-resource-broker/commit/09f04213f635b56581d219dcd75341078c6c434a))

- Move all files into k8s/ subdirectory ([`3dece0e`](https://github.com/finos/open-resource-broker/commit/3dece0e170fae850d42c3123e641d7f2eeada883))

- Post-audit cleanup of leakage and stragglers ([`16c4172`](https://github.com/finos/open-resource-broker/commit/16c4172194169edabe99adda233353834e15ef62))

- Replace OCI placeholder comments with doc reference ([`c2f99d3`](https://github.com/finos/open-resource-broker/commit/c2f99d3cd3635fd35b40289c54972c8a93da4a1a))

- Ruff fixes, dedupe Unreleased section in changelog ([`9691814`](https://github.com/finos/open-resource-broker/commit/9691814403df3862b1cdc8b3a4a0e20b64ad004c))

- Ruff format ([`a8641a2`](https://github.com/finos/open-resource-broker/commit/a8641a28109acc0c30e6f3c568fe3f2e89a5ba38))

- Ruff format provider handlers and fulfilment-contract tests ([`4d78de6`](https://github.com/finos/open-resource-broker/commit/4d78de66a6e066f4f7280a25121b08b184b842cb))

- Ruff lint + format pass ([`66c28ca`](https://github.com/finos/open-resource-broker/commit/66c28ca798ab8a3ca64847e1d3db6388a6b08fdd))

- Ruff lint + format pass; bump target-version to py310 ([`f55ec8f`](https://github.com/finos/open-resource-broker/commit/f55ec8f8b2e79e1be1164bb7f70dfb2754819a02))

- **auth/iam**: Remove unused ASSUME_ALL_PERMISSIONS class attribute ([`2ba37c3`](https://github.com/finos/open-resource-broker/commit/2ba37c3e374c397b8524b00cd44247cd1ffc7941))

- **deps**: Bump pytest in /k8s in the pip group across 1 directory ([`fc8a395`](https://github.com/finos/open-resource-broker/commit/fc8a395337985ba4587c06428c0fd3c9fb5b367d))

- **deps**: Bump the uv group across 1 directory with 1 update ([`36afbcb`](https://github.com/finos/open-resource-broker/commit/36afbcb1cf9441065852734a28cf5b444d43e114))

- **deps)(deps**: Bump google-auth in the security-updates group ([`647f3b3`](https://github.com/finos/open-resource-broker/commit/647f3b34d5c77f33d54f94d903ea28785697a783))

- **deps)(deps**: Bump pytest from 8.3.3 to 9.0.3 ([`1c81e02`](https://github.com/finos/open-resource-broker/commit/1c81e02c464b85cd7d421ca48db023bc32ae2348))

- **deps)(deps**: Bump pytest in the testing-tools group ([`0f45668`](https://github.com/finos/open-resource-broker/commit/0f4566831021b5a8c499014a1af662dc4846fc81))

- **deps)(deps**: Bump the aws-dependencies group across 1 directory with 2 updates ([`2cf08f3`](https://github.com/finos/open-resource-broker/commit/2cf08f325beee32a82ef9e46be6843e601d5ecdc))

- **deps)(deps**: Bump the aws-dependencies group with 2 updates ([`8cc3354`](https://github.com/finos/open-resource-broker/commit/8cc33540c874ecc0a4bb78578fe8ab70db77413b))

- **deps)(deps**: Bump the aws-dependencies group with 2 updates ([`764326f`](https://github.com/finos/open-resource-broker/commit/764326ff9facf1c6d592eca22a7603f280bb8e08))

- **deps)(deps**: Bump the security-updates group with 45 updates ([`c668b9d`](https://github.com/finos/open-resource-broker/commit/c668b9d6659a07e9749c0ecddb25e4f85cc1200e))

- **deps)(deps**: Bump the security-updates group with 6 updates ([`c39c2d9`](https://github.com/finos/open-resource-broker/commit/c39c2d97537bdb6c2ca7c9457e96a03f877e1547))

- **deps)(deps**: Bump the testing-tools group across 1 directory with 2 updates ([`1404f20`](https://github.com/finos/open-resource-broker/commit/1404f205cb46dcc29e35d0f498d14b61fd5732e6))

- **deps)(deps**: Bump the testing-tools group with 2 updates ([`8704745`](https://github.com/finos/open-resource-broker/commit/87047459c4008aec3c2ec2c398c86fd484fc701e))

- **sdk/go**: Update for v1.6.2 [skip ci] ([`390f576`](https://github.com/finos/open-resource-broker/commit/390f5764d5e586a3b0fac4f41189ef4c78b7603e))

- **templates**: Set maxNumber/max_instances=100 across all examples ([`7e600db`](https://github.com/finos/open-resource-broker/commit/7e600db4239c3fdfcfd693ed5fc5185bb4169210))

- **test**: Use _msg for unused tuple element ([`57fd2d9`](https://github.com/finos/open-resource-broker/commit/57fd2d9fc95d64210f4f8defa542ea77e368fc20))

- **tests/live**: Remove emoji glyphs from log strings ([`47ec556`](https://github.com/finos/open-resource-broker/commit/47ec55635711356e15667e9eeefe7016c682aec9))

### Code Style

- Auto-format code with ruff [skip ci] ([`63d9a7b`](https://github.com/finos/open-resource-broker/commit/63d9a7bf96acc46edf4654ebee3909bace4955a2))

- Auto-format code with ruff [skip ci] ([`ef6b7b1`](https://github.com/finos/open-resource-broker/commit/ef6b7b1bc092e1a992d1928148f18b13cbebf497))

### Continuous Integration

- Exclude k8s/ from shellcheck ([`75b49bc`](https://github.com/finos/open-resource-broker/commit/75b49bc60d1f642e113cc2cd8dfa71c31e7c37dd))

- Stop persisting GITHUB_TOKEN extraheader when App token is the push credential ([`a69c93b`](https://github.com/finos/open-resource-broker/commit/a69c93b93e32476f958d0206826ce8ef3ca81f87))

- **containers**: Redesign image cleanup to preserve production releases ([`c9851c3`](https://github.com/finos/open-resource-broker/commit/c9851c3f20d7ee533d34ceb812fcec729fb2ba21))

- **containers**: Use buildx imagetools for multi-arch manifest check ([`21ba077`](https://github.com/finos/open-resource-broker/commit/21ba077416d5a458e424a9ccc0ef9b27d11039eb))

- **dependency-review**: Exempt verified-permissive compound-licensed packages ([`9863e18`](https://github.com/finos/open-resource-broker/commit/9863e188837f3930d8999771a8cd801b2fb0c739))

- **deps**: Bump astral-sh/setup-uv in the github-actions group ([`6c6ab19`](https://github.com/finos/open-resource-broker/commit/6c6ab19311e137a04b4e01fc76e844ccff32e60f))

- **deps**: Bump the github-actions group across 1 directory with 11 updates ([`f0469f0`](https://github.com/finos/open-resource-broker/commit/f0469f0c32e3647ca3946553dc9bf2614b3c43c1))

- **deps**: Bump the github-actions group with 3 updates ([`ebb0680`](https://github.com/finos/open-resource-broker/commit/ebb0680c7d5558df5d169f1e0b1a531323ca4515))

- **make**: Cap PYTEST_WORKERS at half the CPU count ([`1a41634`](https://github.com/finos/open-resource-broker/commit/1a41634ccac99d12b46598f4c2bb630d4b0c734e))

- **make**: Drop duplicate container-health-check and test-docker recipes ([`e0fc17f`](https://github.com/finos/open-resource-broker/commit/e0fc17f1384927f919286c47e15f8dfe92902a51))

- **make**: Parallel pytest by default (PYTEST_WORKERS=auto) ([`9ca0f23`](https://github.com/finos/open-resource-broker/commit/9ca0f236339035c473a932b080ffd680a2e0d34f))

- **quality**: Drop App-install detail from suggester comment ([`14d1d0e`](https://github.com/finos/open-resource-broker/commit/14d1d0e1d9ec45725e99aaa891d5b9fae6e41037))

- **quality**: Revert auto-format job to GITHUB_TOKEN identity ([`8f87464`](https://github.com/finos/open-resource-broker/commit/8f87464276555316acea3acd48fd0fddc2347cca))

- **quality**: Split auto-format for fork PRs vs same-repo PRs ([`a658d77`](https://github.com/finos/open-resource-broker/commit/a658d777beeb0325ff92d2ab03354560b18ebe9e))

- **quality**: Use pull_request_target so suggester can post reviews ([`6ced613`](https://github.com/finos/open-resource-broker/commit/6ced61386def31c1f7522580581d10e601b8da7c))

- **release**: Attribute automated commits to the orb-cicd-app ([`d056247`](https://github.com/finos/open-resource-broker/commit/d05624768f1a37ed6bbbfe74d3b2d3ac528ce719))

- **trivy**: Ignore CVE-2026-54293 (nltk transitive, no upstream fix) ([`925ff79`](https://github.com/finos/open-resource-broker/commit/925ff79725894d2d459b30412009a74e84bc9840))

### Documentation

- Provider extension guide ([`83cb9a9`](https://github.com/finos/open-resource-broker/commit/83cb9a96c067ac330971b769a7fe71c2f9fad79f))

- **providers**: Fix stale TemplateExtensionRegistry import path in README ([`6456729`](https://github.com/finos/open-resource-broker/commit/64567291acd55d26a498bfdae00f381cb5a947f4))

### Features

- Surface AWS error details on failed requests ([`9c06f5f`](https://github.com/finos/open-resource-broker/commit/9c06f5fdd8a6dc5005dcbebba48b322b8a162fbc))

- Update project ([#27](https://github.com/finos/open-resource-broker/pull/27), [`3e7e6b1`](https://github.com/finos/open-resource-broker/commit/3e7e6b10951e03d2bbffa6e61d8030080a306502))

- **app**: Request_status_service acquire path trusts ProviderFulfilment only ([`df42653`](https://github.com/finos/open-resource-broker/commit/df4265335458c0284d1db75284ad10829715220f))

- **deps**: Move boto3 to [aws] optional extra ([`5751d59`](https://github.com/finos/open-resource-broker/commit/5751d59facaa518d26b2c8451bfc8f05d90f4001))

- **domain**: Add ProviderFulfilment contract value objects ([`c3c980f`](https://github.com/finos/open-resource-broker/commit/c3c980fec20ab137d17c6fd154ebc9e3898d4ce4))

- **domain**: Cache last ProviderFulfilment on Request metadata ([`779f351`](https://github.com/finos/open-resource-broker/commit/779f351ca2d07713d56df8193155655899f7dfab))

- **domain**: Typed OperationOutcome union ([`bbead3f`](https://github.com/finos/open-resource-broker/commit/bbead3fa8fd7274ed3a47a6374b80f73a2f3711c))

- **dto**: Factory + handlers plumb ProviderFulfilment into RequestDTO ([`8c4d4fa`](https://github.com/finos/open-resource-broker/commit/8c4d4faa58461ed271f3cb01fae3ac8b403348bf))

- **dto**: Surface capacity fields in RequestDTO from ProviderFulfilment ([`e3503f9`](https://github.com/finos/open-resource-broker/commit/e3503f93106038bd45cb41ad92eff6dc18e43241))

- **handler**: ASG emits ProviderFulfilment with weighted capacity sum ([`305ac42`](https://github.com/finos/open-resource-broker/commit/305ac421946e6a948b2f44038a44a849e284706f))

- **handler**: EC2Fleet emits ProviderFulfilment from check_hosts_status ([`0ce3304`](https://github.com/finos/open-resource-broker/commit/0ce3304f324e72ffeca52d3e497d72ac4abcf11f))

- **handler**: RunInstances emits ProviderFulfilment from check_hosts_status ([`8ef567b`](https://github.com/finos/open-resource-broker/commit/8ef567bade33a412503eaa7d8732c32b23c1125d))

- **handler**: SpotFleet emits ProviderFulfilment from check_hosts_status ([`36111c2`](https://github.com/finos/open-resource-broker/commit/36111c2cc0a775ec44d8e2c8a91c26e5c1601db0))

- **orchestration**: Async timeout + to_thread guards ([`97d4b7f`](https://github.com/finos/open-resource-broker/commit/97d4b7f31936a35ee8c6634de25ec63ec6bc21f3))

- **port**: Update check_hosts_status return type to CheckHostsStatusResult ([`dd61690`](https://github.com/finos/open-resource-broker/commit/dd6169097ccf5e34e485b744ad591ece612e8554))

- **readme**: Adding gif animations to demonstrate ORB in action ([`ca4be70`](https://github.com/finos/open-resource-broker/commit/ca4be70ef389c8cfac8b3a31c1592448b69e3b47))

- **registry**: Default_api via ProviderRegistration ([`6cfa0ba`](https://github.com/finos/open-resource-broker/commit/6cfa0ba6357effcdce4b95b7b862013eba6f964b))

- **registry**: ProviderDefaultsLoaderRegistry ([`4e0a403`](https://github.com/finos/open-resource-broker/commit/4e0a403ddc2f4337a9736e2686d4f756fabbe19d))

- **scheduler**: FieldMappingRegistry for HF provider hooks ([`5640291`](https://github.com/finos/open-resource-broker/commit/5640291878aca09f6395804b7b67d1123489f3a5))

- **storage**: Register Aurora storage backend ([`3cd524a`](https://github.com/finos/open-resource-broker/commit/3cd524a003430d11ec741d5bcd952dab1a8d58e7))

- **strategy**: Plumb ProviderFulfilment through metadata; drop _augment_capacity_metadata ([`cae6c4a`](https://github.com/finos/open-resource-broker/commit/cae6c4a9431842cd67c0226290228f811e25d953))

- New `[aws]` extra (alias for AWS deps currently in core). The canonical install
  command going forward is `pip install orb-py[aws]`. This continues to work
  unchanged when AWS deps move out of core in a future major version.

### Refactoring

- Consolidate provider registration ([`acd1e76`](https://github.com/finos/open-resource-broker/commit/acd1e768e22e2672f38a651a75cb636ce693c69a))

- Drop ProviderType enum, use str ([`af421b0`](https://github.com/finos/open-resource-broker/commit/af421b0cff7e543557c2268f1fd66ca7eb489710))

- Remove dead method, fix DI bug, generic provider loader ([`922d4d6`](https://github.com/finos/open-resource-broker/commit/922d4d6be6dac1e359ad947a45d021c7d8b6a897))

- Unconditional extension registry calls ([`47bed1f`](https://github.com/finos/open-resource-broker/commit/47bed1fe3a5ac0af4ee911c92367c0fc9605c022))

- **application**: Extract _update_request_status helper ([`e579f68`](https://github.com/finos/open-resource-broker/commit/e579f68890abf9abfea0f59f0df4e518da61cd72))

- **application**: Inject TemplateExtensionRegistry via port to remove infra import ([`217e4d6`](https://github.com/finos/open-resource-broker/commit/217e4d6bb4eb2d6d6e4dda57574c166b75acb69d))

- **application**: Rename aws_error_* DTO fields to provider_error_* ([`0cdd190`](https://github.com/finos/open-resource-broker/commit/0cdd1901a0a636930f3ced022a6e5dce3345615f))

- **application**: Rename storage envelope key aws_error to provider_error with read-side alias ([`52e4900`](https://github.com/finos/open-resource-broker/commit/52e4900611e83b20421e17bb393d8ff95b0f9816))

- **arch**: Move CLISpecRegistry and TemplateExtensionRegistry to infrastructure layer ([`cc61687`](https://github.com/finos/open-resource-broker/commit/cc6168702b03f1eb50ac5e53b6612d9366dca5a1))

- **auth**: Move iam/cognito to AWS registry ([`92375b9`](https://github.com/finos/open-resource-broker/commit/92375b9f5a910450c63fa6ebefb927cff88e1384))

- **auth**: Rename token blacklist to denylist per inclusive language policy ([`1f60047`](https://github.com/finos/open-resource-broker/commit/1f600470cd288025f07db2df0865e7859c75b0f0))

- **auth**: Type auth sub-configs, factory classmethods ([`ba51977`](https://github.com/finos/open-resource-broker/commit/ba51977dab9bd3d03e79812c44bb3bd1fb959d03))

- **cli**: Drive provider flags from spec registry ([`c644455`](https://github.com/finos/open-resource-broker/commit/c64445513dd813a5c9dd3c26595976bb879d9a9a))

- **commands**: Type _update_request_status helper params ([`8eec305`](https://github.com/finos/open-resource-broker/commit/8eec305808f356240aef17df3b306377cea92cdf))

- **domain**: Move AllocationStrategy to aws provider ([`dd2e9f1`](https://github.com/finos/open-resource-broker/commit/dd2e9f1aae14cc58669e7aca95e660f0452e6055))

- **dto**: Typed provider_config field ([`500d77b`](https://github.com/finos/open-resource-broker/commit/500d77bfa58381497a917e67bfaa9df5bf98e2e6))

- **handler/asg**: Use terminate_instance_in_auto_scaling_group for weight-aware decrement ([`8a73ad6`](https://github.com/finos/open-resource-broker/commit/8a73ad68e3ae51ce18d99e04d36a3a2c691446dc))

- **handler/fleet**: Release-by-weighted-capacity for EC2Fleet and SpotFleet ([`6e11710`](https://github.com/finos/open-resource-broker/commit/6e117100695a748d55c085eb3c7e572c631b23e5))

- **handlers**: Extract shared fleet fulfilment helper ([`2de6b93`](https://github.com/finos/open-resource-broker/commit/2de6b93a2f53698cbcdaa8473fb7e7fa2f4f1090))

- **handlers**: Remove dead fleet_type parameter from compute_capacity_based_fulfilment ([`ef9d957`](https://github.com/finos/open-resource-broker/commit/ef9d957135ad6d9c548ef8450016fed32160c3fd))

- **interface**: Remove hardcoded aws defaults ([`fa6cf33`](https://github.com/finos/open-resource-broker/commit/fa6cf33b215b2ca2170682e101506885253ca238))

- **strategy**: Use asyncio.to_thread instead of deprecated get_event_loop().run_in_executor ([`47e3623`](https://github.com/finos/open-resource-broker/commit/47e3623b20acc0efe21e6a54c5bf61c1a02e1ac3))

### Testing

- Reorganise tests to mirror src/orb/providers/ ([`915674e`](https://github.com/finos/open-resource-broker/commit/915674e6a69c78bbd9cc4fab47c5be308d9af83a))

- Ruff format + minor live-test cleanup ([`f7e2582`](https://github.com/finos/open-resource-broker/commit/f7e25824655b93c0668478471e7d69f5167637f5))

- Update moto and unit tests for CheckHostsStatusResult contract ([`6ca4175`](https://github.com/finos/open-resource-broker/commit/6ca41753f4472c457a2926a1312623c222cdce76))

- **app**: Rewrite request_status_service tests for fulfilment-only acquire path ([`15de2bb`](https://github.com/finos/open-resource-broker/commit/15de2bbe2884939818057459116cf59d75a7ab4c))

- **application**: Cover FAILED branch when zero instances and no resource_ids ([`9e3eff7`](https://github.com/finos/open-resource-broker/commit/9e3eff74736a6fc2a341ed08b59807629cbbdac9))

- **asg-handler**: Update unit tests for CheckHostsStatusResult contract ([`4557572`](https://github.com/finos/open-resource-broker/commit/4557572cf5b8b65c6f20f88c9b3b0142d943bdf9))

- **auth**: Add type: ignore[call-arg] on AuthConfig constructions with strategy only ([`16a9201`](https://github.com/finos/open-resource-broker/commit/16a9201eb38c3cc9ffe5e080455eb6fd38bd2888))

- **auth-subconfig**: Type: ignore[call-arg] on AuthConfig pydantic defaults in remaining test files ([`b8c7e26`](https://github.com/finos/open-resource-broker/commit/b8c7e2611d5880d1499facff8f6d611a17c23f0d))

- **aws-error**: Replace dict-unpack factory with typed ProvisioningResult constructor ([`43c00dd`](https://github.com/finos/open-resource-broker/commit/43c00dd28d0626fb1826c072d61993b3b703fe87))

- **aws-monitoring**: Update for CheckHostsStatusResult contract ([`eea896a`](https://github.com/finos/open-resource-broker/commit/eea896a3a52a2aecdad50506079dd18dd5b4fc15))

- **ec2-fleet**: Type _fleet_result state parameter as FulfilmentState ([`3828e6f`](https://github.com/finos/open-resource-broker/commit/3828e6f2e8e146c9e5819e18afc757c7b609a2f7))

- **handlers**: Direct unit tests for compute_capacity_based_fulfilment helper ([`e96aa5c`](https://github.com/finos/open-resource-broker/commit/e96aa5c3faa36742035108eccb063f3a2ca8c556))

- **integration**: Restore TemplateExtensionRegistry after clear_registry test ([`6680ccf`](https://github.com/finos/open-resource-broker/commit/6680ccf778eae599644c35325335aa11a582a2e6))

- **live**: Assert capacity-unit fulfilment + template-aware count ([`9c7b7cf`](https://github.com/finos/open-resource-broker/commit/9c7b7cff1c16f04a970edb489b8758fa2f720bbe))

- **live**: Assert running machines expose a private IP ([`c0bacef`](https://github.com/finos/open-resource-broker/commit/c0bacefa063d11af05f3fc518ac506866d411790))

- **live**: Helper for detecting weighted-capacity templates ([`7c4d323`](https://github.com/finos/open-resource-broker/commit/7c4d323d0e8d4d667f0cc085dbc413275d2432b2))

- **mocks**: Cast typed service attributes to MagicMock before asserting on mock methods ([`65880f8`](https://github.com/finos/open-resource-broker/commit/65880f895462eb84121d2d86095929a484138e89))

- **moto**: Re-export conftest helpers via __all__ to silence unused-import warnings ([`89f40da`](https://github.com/finos/open-resource-broker/commit/89f40da6eb23cfc17ce85db737fbb00428f2ec29))

- **scenarios**: Smoke test for _load_template_vm_types resolves real config ([`2f3e7dd`](https://github.com/finos/open-resource-broker/commit/2f3e7dd5c6afafd50f50fcd762cb85ae80d41aae))

- **spot-fleet-handler**: Update unit tests for CheckHostsStatusResult contract ([`052ec9b`](https://github.com/finos/open-resource-broker/commit/052ec9bf8937c2c63cbf77eb374092240a303fb2))

- **storage**: Address review nits on dynamodb converter tests and registration ([`a247148`](https://github.com/finos/open-resource-broker/commit/a247148195b26de426b66cdb55ccbc446bdd76e3))

- **storage**: Cover DynamoDB bool/timestamp conversion round-trips ([`9c42f82`](https://github.com/finos/open-resource-broker/commit/9c42f8277df38e52065beef53122f85827ba91bb))

- **telemetry**: Cast typed service attributes to MagicMock before assigning return_value ([`2a8b70b`](https://github.com/finos/open-resource-broker/commit/2a8b70bc4b14c7a4f1f2112f6a4124b54a30dafc))

---

**Detailed Changes**: [v1.6.2...v1.7.0](https://github.com/finos/open-resource-broker/compare/v1.6.2...v1.7.0)

### Additional Release Information

#### Changed

- `[monitoring]` extra no longer includes `opentelemetry-instrumentation-boto` (use `[monitoring-aws]`).
- `[all]` extra now includes `[all-providers]` so `pip install orb-py[all]` still pulls everything.
- `[dev]` shim extra now includes `[all-providers]` for full local development.
- Three module-level import sites guarded with `try/except ImportError` so ORB core boots when AWS extras are absent:
  `config/schemas/cleanup_schema.py`, `infrastructure/storage/registration.py`,
  `providers/registration.py` (deprecated shims).
- `tests/conftest.py`: bare `import boto3` replaced with guarded `AWS_AVAILABLE` flag; AWS provider tests auto-skip when `[aws]` extra is absent.

#### Notes

- `boto3` + `botocore` **remain in core** `[project.dependencies]` for now to
  preserve backward compatibility — `pip install orb-py` still works unchanged.
- When the second provider (Azure / GCP / OCI) lands, AWS deps will move from
  core to the `[aws]` extra and a major-version bump will signal the breaking
  change. Operators who use `pip install orb-py[aws]` today will see no
  behavior change at that cutover.

## v1.6.2 (2026-05-28)

### Bug Fixes

- **release**: Bootstrap throwaway config for OpenAPI spec export ([`0f37286`](https://github.com/awslabs/open-resource-broker/commit/0f37286349bacba76e2f5ccd3dfaa6bb0ae9afd6))

---

**Detailed Changes**: [v1.6.1...v1.6.2](https://github.com/awslabs/open-resource-broker/compare/v1.6.1...v1.6.2)

## v1.6.1 (2026-05-28)

### Bug Fixes

- **release**: Unbreak end-to-end release pipeline ([`8f03179`](https://github.com/awslabs/open-resource-broker/commit/8f031791fdbd5c9b69ad394746309bdb7c0e7959))

---

**Detailed Changes**: [v1.6.0...v1.6.1](https://github.com/awslabs/open-resource-broker/compare/v1.6.0...v1.6.1)

## v1.6.0 (2026-05-28)

### Bug Fixes

- Add type: ignore to rich.console import for pyright ([`10a1d8f`](https://github.com/awslabs/open-resource-broker/commit/10a1d8fbc03b6ed098549d80ae8e2c3a9c051d39))

- Align HostFactory scheduler with IBM Symphony 7.3.2 spec ([`17d89b5`](https://github.com/awslabs/open-resource-broker/commit/17d89b5a98c4e1d66a6cefdba9fbbb1ce6b4baeb))

- Bump go 1.22 to 1.24 and pin ogen to v1.19.0 in drift check ([`208e4bc`](https://github.com/awslabs/open-resource-broker/commit/208e4bca03cd2b8ab0b8f272b9c88e965f38bc09))

- Correct template weights to match vCPU counts and set realistic spot prices ([`980e24b`](https://github.com/awslabs/open-resource-broker/commit/980e24b44b56434873b9db6b288233f0c937791f))

- Drop unused imports and silence MachineId field shadowing warning ([`f3cadd8`](https://github.com/awslabs/open-resource-broker/commit/f3cadd8c6b2413951d745c4635cf437156f63a7b))

- Harden Go SDK release and add Go dependency monitoring ([`c999fcc`](https://github.com/awslabs/open-resource-broker/commit/c999fccd101490f7e248c6435981d05a76735030))

- Install all extras in CI so optional deps like rich are available for pyright ([`b8ae233`](https://github.com/awslabs/open-resource-broker/commit/b8ae233e9e3462a411cfde6e49ec725cce1d525c))

- Move type: ignore to from line for rich_argparse import ([`ba782ed`](https://github.com/awslabs/open-resource-broker/commit/ba782ed641c93477a2f57be388a5a846bb245a23))

- Preserve unique machine IDs during provider sync in list query ([`ba471de`](https://github.com/awslabs/open-resource-broker/commit/ba471dea307cb6e60435357b0348946fb71112b7))

- Remove duplicate fields, dead code, wrong IP names, and metadata duplication ([`ee5db3f`](https://github.com/awslabs/open-resource-broker/commit/ee5db3f48f111fbd92201b3a7beb400e51711b9a))

- Remove duplicate import in test_scheduler_header.py ([`981557e`](https://github.com/awslabs/open-resource-broker/commit/981557e521e03247928b00fbc8e17b95e32674f6))

- Resolve pyright, workflow, and GH code quality issues ([`c3b210d`](https://github.com/awslabs/open-resource-broker/commit/c3b210dc5e042da6a018d5c751536883ce3f332a))

- Restore sdk/go/ path segment in internal Go imports ([`b4f2031`](https://github.com/awslabs/open-resource-broker/commit/b4f2031e85a04ca36d0c94fcca24609ddce87e3e))

- Wire orb config show missing sections, fix fleetRole ARN expansion, add scheduler mismatch flag ([`4e4fd9d`](https://github.com/awslabs/open-resource-broker/commit/4e4fd9d7818460ebb1059e7260a90253a74cd88b))

- **api**: Rename correlation_id in error responses, guard request_id, fix return_machines null ([`8cb6ce4`](https://github.com/awslabs/open-resource-broker/commit/8cb6ce4b54e4f40ebadb37c9faa3c39210e88eb1))

- **aws**: Adapter emits top-level tags from raw AWS responses ([`2e29269`](https://github.com/awslabs/open-resource-broker/commit/2e29269683a771e7031ddf5db9fcf2412f6681e6))

- **aws**: Cache native spec service, non-retryable IAM errors, architecture cleanup ([`4c56399`](https://github.com/awslabs/open-resource-broker/commit/4c563996f0c0b2a2e96a05815b279c08fdc123f0))

- **aws**: Complete fallback payload, fix terminal price_type, fix needs_update ([`fe2e5c1`](https://github.com/awslabs/open-resource-broker/commit/fe2e5c1522ce0c0faa18bc7bb4cc5e8e2e1ae19c))

- **aws**: Correct example-template values ([`4e2c105`](https://github.com/awslabs/open-resource-broker/commit/4e2c105371e58812ea603618638839763c5f0924))

- **aws**: Dispatch DESCRIBE_RESOURCE_INSTANCES to the correct handler ([`7815ad5`](https://github.com/awslabs/open-resource-broker/commit/7815ad52c6186d0942d425defd72796d80ca7fe6))

- **aws**: Improving templates ([`5cacd1a`](https://github.com/awslabs/open-resource-broker/commit/5cacd1a46c88d38cc586df82f93727c900835b6f))

- **aws**: Remove placeholder infra stubs from template_defaults ([`73002c9`](https://github.com/awslabs/open-resource-broker/commit/73002c97264fe6943c25474a128ead6d7ff384cb))

- **aws**: SpotFleet handler uses adapter to parse raw AWS response ([`0a47924`](https://github.com/awslabs/open-resource-broker/commit/0a479246910b84451ca6430e2c454f5f82754470))

- **ci**: Add --no-isolation to python -m build to fix semantic release ([`1359fd3`](https://github.com/awslabs/open-resource-broker/commit/1359fd33ba8ab0574762f6b14214911438e3c55f))

- **ci**: Clear pre-existing pipeline failures surfaced by this PR ([`bf17664`](https://github.com/awslabs/open-resource-broker/commit/bf17664f2c5a09892eaed30fbcac1907e9003664))

- **ci**: Install ORB before sdk-go-export-spec, enforce onmoto tests in pipeline ([`7b14e06`](https://github.com/awslabs/open-resource-broker/commit/7b14e06baa6d4f4ff96ceaf5588a7e2f45620995))

- **ci**: Restore build dependency fallback and add --group ci to uv sync ([`a204614`](https://github.com/awslabs/open-resource-broker/commit/a2046140884784a80576781113cbf4c63a448082))

- **ci**: Update sdk-go workflow to use root go.mod and make targets ([`13c6389`](https://github.com/awslabs/open-resource-broker/commit/13c63895ad98d6b1374282282e73ae6f7fc05998))

- **cli**: Add --socket-path for Unix socket IPC and fix ANSI output in non-TTY contexts ([`a33db8a`](https://github.com/awslabs/open-resource-broker/commit/a33db8a7b0833ef40da41a07623b3c66fb7101ac))

- **config**: Rename app.log→orb.log, orb init dir persistence, remove default_config copy, scripts_dir schema ([`167a266`](https://github.com/awslabs/open-resource-broker/commit/167a2667ce05b74539067371a1e253ef14c073f7))

- **hf**: Fix str(None) in wire output, populate message for failed machines ([`02c8318`](https://github.com/awslabs/open-resource-broker/commit/02c83189094c67bc3e7ae778bd2d5e23813aea2e))

- **hostfactory**: Use list-returns subcommand in getReturnRequests.sh ([`2e45f9e`](https://github.com/awslabs/open-resource-broker/commit/2e45f9e70624f30e37bf2db0d601d0b8b2ee69e2))

- **hostfactory**: UserDataScript file-path detection corrupts UserData ([`c36b2b3`](https://github.com/awslabs/open-resource-broker/commit/c36b2b31551403b6dd77f7ea698007a514dedff7))

- **launch-template**: Unblock launchTemplateId-only flow ([`4c5b21d`](https://github.com/awslabs/open-resource-broker/commit/4c5b21d2acd10e0cc20e395aab6ae522359995b3))

- **release**: Drop --no-isolation from semantic-release-build ([`deefb93`](https://github.com/awslabs/open-resource-broker/commit/deefb939242c975b4ec8ecb9803a40aefb38700b))

- **release**: Skip dangling .venv inside semantic-release container ([`027a77c`](https://github.com/awslabs/open-resource-broker/commit/027a77c5ed70b7d493ba7d5175cad5986c0c7751))

- **request-flow**: Enforce state machine, fix model_copy, zero-instance handling ([`1a0581e`](https://github.com/awslabs/open-resource-broker/commit/1a0581e2d455ce4f317c636f2d382aa2a7d5540b))

- **request-flow**: Fix return path, orchestrator, and status sync bugs ([`7793424`](https://github.com/awslabs/open-resource-broker/commit/7793424b70d4279c78dac2ab8abd17e55f52851d))

- **scheduler**: Expose launchTemplateId in templates list output ([`cde712b`](https://github.com/awslabs/open-resource-broker/commit/cde712b6ad61504976c6bfa006d2a48529078b30))

- **storage**: Add legacy tags migration shim, round-trip test, fix missing fields ([`90f16dc`](https://github.com/awslabs/open-resource-broker/commit/90f16dc7b18755c7abd1e99e28e13d858b2167a0))

- **storage**: Flip requested_count read priority over legacy machine_count ([`1d5a345`](https://github.com/awslabs/open-resource-broker/commit/1d5a3458883af03952c866821b3db5cf4b9e0b55))

- **storage**: Persist price_type in MachineSerializer ([`5c2109f`](https://github.com/awslabs/open-resource-broker/commit/5c2109f4bb2b763597b5c8b0414ddf354866adc7))

- **sync**: Propagate tags and price_type through MachineSyncService ([`cd8f657`](https://github.com/awslabs/open-resource-broker/commit/cd8f657ad7cdf0b3eebd00dc165c8dd0a93153d2))

### Chores

- Add sdk-go make targets to .PHONY ([`c0d736a`](https://github.com/awslabs/open-resource-broker/commit/c0d736a9b846112fcf1ab9552e452478a080638c))

- Monthly dependency maintenance ([`551bf3f`](https://github.com/awslabs/open-resource-broker/commit/551bf3f2cceec68901fe89ae4a4a54c512f2d6a4))

- Monthly dependency maintenance ([`2e80f46`](https://github.com/awslabs/open-resource-broker/commit/2e80f46a8487b874e5aa052afe5012e4d400b906))

- Remove migration script, keep schema_version at 2.0.0, rename to _normalize_on_read ([`b03d8dd`](https://github.com/awslabs/open-resource-broker/commit/b03d8dd709dc562dde1bba43a7de144537c10fa0))

- Update uv.lock ([`9fe29db`](https://github.com/awslabs/open-resource-broker/commit/9fe29db4bdfc5e81d08901541611074af8b1b57c))

- **deps**: Upgrade to clear 12 known vulnerabilities ([`f530b86`](https://github.com/awslabs/open-resource-broker/commit/f530b86bbbae5b71d254d207bb8ebeb66cdde89a))

### Code Style

- Auto-format code with ruff [skip ci] ([`ce4f741`](https://github.com/awslabs/open-resource-broker/commit/ce4f741dc6f609710d56c958f00372f334f39e87))

- Auto-format code with ruff [skip ci] ([`af41e4e`](https://github.com/awslabs/open-resource-broker/commit/af41e4e0590824b41aa7f7412db3ce4ec23cb858))

- Auto-format code with ruff [skip ci] ([`e1d3064`](https://github.com/awslabs/open-resource-broker/commit/e1d3064c4c2b4f510d881369139828af8294659a))

- Auto-format code with ruff [skip ci] ([`4116a2a`](https://github.com/awslabs/open-resource-broker/commit/4116a2a73b01cd27651b63c7633270202213d230))

### Continuous Integration

- Pin GitHub Actions to commit SHAs ([`c09af7b`](https://github.com/awslabs/open-resource-broker/commit/c09af7b5bec87c5cc1182ad1b184b59e5abf9910))

- **deps**: Bump actions/github-script in the github-actions group ([`3057a41`](https://github.com/awslabs/open-resource-broker/commit/3057a41a947b191e6db4f4924ca738cda3650199))

- **deps**: Bump the github-actions group across 1 directory with 2 updates ([`4f6fa48`](https://github.com/awslabs/open-resource-broker/commit/4f6fa48f9c584ce2ec27b6d2115bf28ff4459fcd))

- **deps**: Bump the github-actions group across 1 directory with 3 updates ([`3bb760c`](https://github.com/awslabs/open-resource-broker/commit/3bb760c646965ee61e6937674f66821791211909))

- **security**: Exempt 4 packages with noisy compound SPDX licenses ([`649be76`](https://github.com/awslabs/open-resource-broker/commit/649be7627c09c8136e645a143111e2190b23a978))

### Documentation

- IAM permissions guide, consolidate installation docs, document config flags ([`68d5dd3`](https://github.com/awslabs/open-resource-broker/commit/68d5dd372977edb9af7495367fea0895b1658f7c))

- Remove orphaned docs/installation.md (content merged into docs/root) ([`e65a45a`](https://github.com/awslabs/open-resource-broker/commit/e65a45a0c60e4af5bc3e665bca1699a3de25bb7a))

- **deployment**: Rewrite dev deployment guide for accuracy ([`d1a2c9b`](https://github.com/awslabs/open-resource-broker/commit/d1a2c9bcfc2fa6e237a39931193a2ab699b42ff3))

### Features

- Default scheduler and REST API surface provider_data as human-readable ([`c5c601a`](https://github.com/awslabs/open-resource-broker/commit/c5c601af60e988ffc064f5ae9416b531d0507bcb))

- Establish metadata vs provider_data semantic rule with architecture test ([`f255df6`](https://github.com/awslabs/open-resource-broker/commit/f255df65a2f5e20f7286f13994f05d5a2afe9d28))

- Move go.mod to root for unified version tags ([`4f86efe`](https://github.com/awslabs/open-resource-broker/commit/4f86efef091b73de221fa1d3c1e6277637af8ed6))

- Wire up status check timestamps and clean RequestDTO ([`3f3d920`](https://github.com/awslabs/open-resource-broker/commit/3f3d92064f6c0bd49c304e0d7de3fc03a30a9428))

- **aws**: Make LT describe and version-create best-effort with on_update_failure ([`eeca8f7`](https://github.com/awslabs/open-resource-broker/commit/eeca8f7f6a301c0aa7a4d03a7cd2ffcb6e033326))

- **aws**: Runtime LT-networking inspection in RunInstances ([`365e084`](https://github.com/awslabs/open-resource-broker/commit/365e084da4306a18d4380c8ef184e54992de7dc8))

- **cli**: Add `orb requests watch` command with real-time progress dashboard ([`2439466`](https://github.com/awslabs/open-resource-broker/commit/2439466fb344b15a29fb63671126014af8ab461c))

- **hf**: Expose instanceType, priceType, instanceTags in HostFactory response ([`4e6663a`](https://github.com/awslabs/open-resource-broker/commit/4e6663a21d972c9d0278bb5f39bf31be6a5698c1))

- **hostfactory**: Tag invoke_provider log with originating wrapper script ([`9af5a5b`](https://github.com/awslabs/open-resource-broker/commit/9af5a5bf08e68308b7ff4d17933a91e252820bc1))

- **launch-template**: LT override versioning, on_update_failure, on_tag_failure ([`9ae2b8f`](https://github.com/awslabs/open-resource-broker/commit/9ae2b8f101a696464bf14411a7c3181eb239533d))

### Refactoring

- Consolidate MachineDTO.from_domain as single source of truth ([`bce9882`](https://github.com/awslabs/open-resource-broker/commit/bce9882cea155cc488f13c6bc523786970445c4d))

- Fix cloudHostId fallback, complete from_domain deprecation, add ResultStatus enum, move tests ([`5884300`](https://github.com/awslabs/open-resource-broker/commit/5884300c29270e693711ecae402cbb4da60c5994))

- Migrate vcpus/availability_zone/region to provider_data in AWS adapter ([`b1b3104`](https://github.com/awslabs/open-resource-broker/commit/b1b3104102feaf75d48218b46af9a2568d699608))

- Move orchestration telemetry from provider strategies to application layer ([`0171005`](https://github.com/awslabs/open-resource-broker/commit/01710059ad4ba031778e54c84aa79e6583605c2e))

- P3 cleanup — display_name, normalize_on_read, dead code docs, launch_time, tags ([`1f1c401`](https://github.com/awslabs/open-resource-broker/commit/1f1c401ce07a769278e9f6bf8664edaff6574bd2))

- **domain**: Remove Request.message, consolidate into status_message ([`1f8c5a9`](https://github.com/awslabs/open-resource-broker/commit/1f8c5a951fd4eb2fb39c857da6a23dc1a42d79d2))

- **domain**: Rename launched_at → provisioning_started_at for clarity ([`bef8b5d`](https://github.com/awslabs/open-resource-broker/commit/bef8b5d74cb2fa0ec26cb6e485fba1b12d610af9))

- **domain**: Self-flatten value objects via @model_serializer/@model_validator ([`1a1d59c`](https://github.com/awslabs/open-resource-broker/commit/1a1d59c7a7b5514126e6328b0619d9a6673ce901))

- **dto**: Consolidate result mapping, add MachineReferenceDTO.from_machine ([`15fd05d`](https://github.com/awslabs/open-resource-broker/commit/15fd05d4c5bbca9ab839ade204c4034e9cece861))

- **dto**: Replace instance_tags JSON string with tags dict on MachineReferenceDTO ([`9452a24`](https://github.com/awslabs/open-resource-broker/commit/9452a24e3405518981c770b1ca8c9b3341657064))

- **release**: Bypass run_tool.sh in semantic-release; tighten run_tool.sh ([`c41d7a6`](https://github.com/awslabs/open-resource-broker/commit/c41d7a693fb21e99e5582abe68ea1e522abab00b))

### Testing

- Add client template format tests and per-request scheduler header tests ([`ccc0205`](https://github.com/awslabs/open-resource-broker/commit/ccc02053c44d606ba88e78e74c61ddf5e79cf296))

- Add regression tests for adapter, dispatch, and RequestSerializer drift ([`4876d48`](https://github.com/awslabs/open-resource-broker/commit/4876d48e16e782b5b60ce5efde8046e056ed620d))

- Add unit tests for watch feature — orchestrator, factory fields, args parsing, serializer round-trip ([`d320783`](https://github.com/awslabs/open-resource-broker/commit/d320783afe8f09a33c3486c235593ce6409eaa78))

- Update tests for new behaviour, add onmoto LT edge case tests, fix return/LT cleanup ([`84cc373`](https://github.com/awslabs/open-resource-broker/commit/84cc373a66a217f924995f396c9f440740c821f8))

- **contract**: Add end-to-end field contract test and serialization drift validator ([`6c944cf`](https://github.com/awslabs/open-resource-broker/commit/6c944cfcb46eae5f30d237079a820c869a7016aa))

---

**Detailed Changes**: [v1.5.2...v1.6.0](https://github.com/awslabs/open-resource-broker/compare/v1.5.2...v1.6.0)

## v1.5.2 (2026-04-02)

### Bug Fixes

- **ci**: Exclude intentional missing-import test files from pyright, use config-driven paths ([`a01ba80`](https://github.com/awslabs/open-resource-broker/commit/a01ba80ad326eda4881585b01e54bf8f591561a1))

- **ci**: Exempt trufflehog from AGPL-3.0 license check ([`5078c48`](https://github.com/awslabs/open-resource-broker/commit/5078c484f5a98fb2783b3255c27d0115e00d84c3))

- **ci**: Fix ruff import sorting/unused imports and restore uv.lock from main ([`4ce90ab`](https://github.com/awslabs/open-resource-broker/commit/4ce90ab98ce7cf144b99273c16e2f8222d6b0c07))

- **ci+tests**: Add integration/onmoto/e2e to PR workflow, fix e2e test mocks ([`38885db`](https://github.com/awslabs/open-resource-broker/commit/38885db082c1c92bba6ed6a7ba1ccb509139bbb9))

- **ci+tests**: Fix coverage XML generation, codecov flags, and remaining test failures ([`29d0ca3`](https://github.com/awslabs/open-resource-broker/commit/29d0ca30d34d7f189fc087fd000e00f1d0ba95c9))

- **cli**: Use plain print for JSON output and fix Rich console line wrapping ([`c098051`](https://github.com/awslabs/open-resource-broker/commit/c09805165ae74e04c52e24a4eb8667a006f8750d))

- **config**: Config_dict path now applies full normalisation pipeline ([`5d9297b`](https://github.com/awslabs/open-resource-broker/commit/5d9297b0364d17bb2f6c11791d51e157d6cfd815))

- **onaws**: Correct partial return test matrix across all provider APIs ([`81c6c9e`](https://github.com/awslabs/open-resource-broker/commit/81c6c9efb52366226cca8192f741b92af1c6cc93))

- **providers**: EC2Fleet/SpotFleet request fleet deleted on partial return ([`8f44985`](https://github.com/awslabs/open-resource-broker/commit/8f449858ae915f92546209abc8d37755dfcc7c39))

- **tests**: Add explanatory comments to empty except blocks in test_cleanup_e2e.py ([`a716b89`](https://github.com/awslabs/open-resource-broker/commit/a716b89664ff6fbbafe192a6696d7aaf7dab79b4))

- **tests**: Fix 8 pre-existing test failures across e2e, integration, infrastructure, MCP ([`e418266`](https://github.com/awslabs/open-resource-broker/commit/e418266bc682cb7223f1a47cd8af408750df2c7e))

- **tests**: Fix create_return_request assertion to use created_request_ids ([`e831312`](https://github.com/awslabs/open-resource-broker/commit/e83131291e265bc56e7a30efae8123907b741420))

- **tests**: Fix Python 3.14 compatibility and coverage generation ([`03eba90`](https://github.com/awslabs/open-resource-broker/commit/03eba9039a046d60283e2e16241c26ae46e4d906))

- **tests**: Fix remaining integration and onmoto test failures ([`7072839`](https://github.com/awslabs/open-resource-broker/commit/7072839d0b0a6971a7ca5e22a33a5bf3f12fcc00))

- **tests**: Log return_request_id for traceability in cleanup step ([`9ae8f37`](https://github.com/awslabs/open-resource-broker/commit/9ae8f37693819745d471a57e0e4278675a12c44c))

- **tests**: Mock health port in auth_client fixture and bearer token test ([`aa16694`](https://github.com/awslabs/open-resource-broker/commit/aa16694bfd3eaebabafc669e55fc2175be0599d3))

- **tests**: Mock health port in base client fixture to prevent 503 in CI ([`0a0602d`](https://github.com/awslabs/open-resource-broker/commit/0a0602d99fe0bf5792ae71d12dc95e4dc5ec5cdf))

- **tests**: Remove duplicate deps imports flagged by GH code quality bot ([`6dcbbf0`](https://github.com/awslabs/open-resource-broker/commit/6dcbbf027f8df179bade43729229daff240532d5))

- **tests**: Rename unused return_request_id to _return_request_id in cleanup step ([`aea0ff8`](https://github.com/awslabs/open-resource-broker/commit/aea0ff802ce59cbcb51c8fb96b137890044f5f01))

- **tests**: Resolve all pyright errors across test suite and enforce in CI ([`30a3126`](https://github.com/awslabs/open-resource-broker/commit/30a3126cc7d5c371916d97e5ebdd58337e0a8802))

- **tests**: Skip partial return test when fewer than 2 physical instances provisioned ([`a6b60a6`](https://github.com/awslabs/open-resource-broker/commit/a6b60a64d5e225d33ea2f01bfc7d44416a1fbe6a))

- **tests+ci**: Fix remaining test failures and parallelise CI test jobs ([`2aa0100`](https://github.com/awslabs/open-resource-broker/commit/2aa0100c79ee5a3d71f1cef79a8921c04cd524ca))

- **tests+ci**: Fix scheduler-agnostic assertions and coverage XML parse errors ([`29d292f`](https://github.com/awslabs/open-resource-broker/commit/29d292f38a4595e82d1b2f2f02ebf97500d7d526))

### Chores

- Monthly dependency maintenance ([`eef30b3`](https://github.com/awslabs/open-resource-broker/commit/eef30b37eedd16fe33540e1f00444454a2e39f3d))

- Monthly dependency maintenance ([`54b2d49`](https://github.com/awslabs/open-resource-broker/commit/54b2d498d3e37286e4209972da3a6a02d0aeef65))

- Monthly dependency maintenance ([`2056d27`](https://github.com/awslabs/open-resource-broker/commit/2056d27ebe86f91e3b81ff8467f09ea65fdf2c5f))

- **deps**: Bump cryptography in the uv group across 1 directory ([`ca9434e`](https://github.com/awslabs/open-resource-broker/commit/ca9434e991de97b08cc0dc458821a22012009fbb))

- **deps**: Bump the uv group across 1 directory with 2 updates ([`b5562dc`](https://github.com/awslabs/open-resource-broker/commit/b5562dc9b0548be758965baa7927c412a1090442))

### Code Style

- Auto-format code with ruff [skip ci] ([`ef80687`](https://github.com/awslabs/open-resource-broker/commit/ef80687dfa3d9adc1a16dea126ba6ef82ba75d22))

- Auto-format code with ruff [skip ci] ([`bc38eab`](https://github.com/awslabs/open-resource-broker/commit/bc38eabe7531ab7df73212c744b275bcde2825c9))

- Auto-format code with ruff [skip ci] ([`343700e`](https://github.com/awslabs/open-resource-broker/commit/343700e9915b047bb9e8a934d9a70adcd3b0d8f7))

- Auto-format code with ruff [skip ci] ([`3e99dc6`](https://github.com/awslabs/open-resource-broker/commit/3e99dc6bd871d3256dd33e0593dbb9845535c449))

- Auto-format code with ruff [skip ci] ([`7d8a578`](https://github.com/awslabs/open-resource-broker/commit/7d8a5786eb7b6eec4cdaf6e3cf64ddb4b6f44d19))

- Auto-format code with ruff [skip ci] ([`bf4ba02`](https://github.com/awslabs/open-resource-broker/commit/bf4ba0266ed06b6c8e86f1599d92e4d0a75f09b3))

- Auto-format code with ruff [skip ci] ([`32d0e59`](https://github.com/awslabs/open-resource-broker/commit/32d0e591afc43ca5351181494e9a242e297a8d3a))

- Auto-format code with ruff [skip ci] ([`50906f1`](https://github.com/awslabs/open-resource-broker/commit/50906f1e5140a92aefa751095b59c40bcbf9ec98))

- Auto-format code with ruff [skip ci] ([`747aa9f`](https://github.com/awslabs/open-resource-broker/commit/747aa9f255499288503c33c4f55b75cd5705d7bc))

- Auto-format code with ruff [skip ci] ([`725054d`](https://github.com/awslabs/open-resource-broker/commit/725054d6bc0a336af6daad0f62b695422e80393d))

- Auto-format code with ruff [skip ci] ([`561bbf6`](https://github.com/awslabs/open-resource-broker/commit/561bbf6151ce353790e22a6e7aeacc8dbd443508))

- Auto-format code with ruff [skip ci] ([`d14cea6`](https://github.com/awslabs/open-resource-broker/commit/d14cea63adbcdf7e4bb76bb068e76f475c589a52))

- Auto-format code with ruff [skip ci] ([`75b4fd3`](https://github.com/awslabs/open-resource-broker/commit/75b4fd375c34bc5535ebed1de05f00aca71a88e1))

- Auto-format code with ruff [skip ci] ([`3d98f2f`](https://github.com/awslabs/open-resource-broker/commit/3d98f2f0064a9c9a4af70e2ac70e893aadcc33c7))

### Continuous Integration

- **deps**: Bump the github-actions group with 5 updates ([`2846dc5`](https://github.com/awslabs/open-resource-broker/commit/2846dc50a27709c48e9dc110d5972e6afb6cbe47))

- **deps**: Use ci prefix for github-actions dependabot commits ([`940eeca`](https://github.com/awslabs/open-resource-broker/commit/940eeca328236521bf9566d028e3aa7d98283d6d))

### Testing

- **onmoto**: Add EC2Fleet, ASG, SpotFleet price type matrix tests ([`3d54f5f`](https://github.com/awslabs/open-resource-broker/commit/3d54f5f09967b302854bf2b3b24e3a953714cf2e))

- **onmoto**: Complete epic 1670 — RunInstances gaps, cross-cutting, onaws fixes ([`a52c925`](https://github.com/awslabs/open-resource-broker/commit/a52c925de427e6549cf7170ea83a93e3c816f071))

- **onmoto**: Complete epic 2153 — full onmoto/onaws equivalence coverage ([`ad1d6e0`](https://github.com/awslabs/open-resource-broker/commit/ad1d6e059d3ceffc639b855454aaa4b580681a76))

---

**Detailed Changes**: [v1.5.1...v1.5.2](https://github.com/awslabs/open-resource-broker/compare/v1.5.1...v1.5.2)

## v1.5.1 (2026-03-23)

### Chores

- Add orb-maintainers as default reviewer in PR template ([`5df23eb`](https://github.com/awslabs/open-resource-broker/commit/5df23eba6f8f824b889d04a60743bcc1c2aad98b))

- Delete unused commands.py and queries.py from application/base ([`bec1f0c`](https://github.com/awslabs/open-resource-broker/commit/bec1f0c9e40a6931e3fb73ba9e83bb1783129af4))

- Fix import sort in bootstrap/__init__.py ([`050023f`](https://github.com/awslabs/open-resource-broker/commit/050023ff20a5155175a0d0f252c27f2c121094c5))

- Replace bare print() with console helpers in cli/main.py ([`8bd63ab`](https://github.com/awslabs/open-resource-broker/commit/8bd63ab4802da0a917d89057bd2c56bfd42b8009))

- Replace print() with print_console() in bootstrap/__init__.py ([`0a816ef`](https://github.com/awslabs/open-resource-broker/commit/0a816ef947b3231d3cfa6d3fbc45c073b1209819))

- Update middleware docstring example to use logger instead of print() ([`716de4a`](https://github.com/awslabs/open-resource-broker/commit/716de4a5647128e3030838562ad1fe1646e3f939))

### Code Style

- Auto-format code with ruff [skip ci] ([`253639e`](https://github.com/awslabs/open-resource-broker/commit/253639e9d7c8e5bd8f5ceeb6cac0066f2f8967cb))

### Features

- Add print_console() plain-text helper to cli/console ([`5afcd10`](https://github.com/awslabs/open-resource-broker/commit/5afcd10b038f5165ec083a87f71877680cb06099))

---

**Detailed Changes**: [v1.5.0...v1.5.1](https://github.com/awslabs/open-resource-broker/compare/v1.5.0...v1.5.1)

## v1.5.0 (2026-03-23)

### Bug Fixes

- Add --machine-id/-m, --request-id/-r, --template-id/-t flag forms to subcommands ([`bdcfa8c`](https://github.com/awslabs/open-resource-broker/commit/bdcfa8c36239142e241ab1766581399640fe0410))

- Add @handle_interface_exceptions to providers and infrastructure handlers ([`5ad3595`](https://github.com/awslabs/open-resource-broker/commit/5ad35950b9d42fb4b1dad13c88740d810756cfc5))

- Add dry-run preview job and manual approval gate to semantic release ([`47c9c74`](https://github.com/awslabs/open-resource-broker/commit/47c9c742fdfefbaba7ac4f30e330f80ec31feed9))

- Add enum choices to machines list --status flag ([`158accb`](https://github.com/awslabs/open-resource-broker/commit/158accb29db9ca58c7fdea581cbbc865eb39a821))

- Add explanatory comment to empty except in scheduler registry ([`69fd7cc`](https://github.com/awslabs/open-resource-broker/commit/69fd7ccef46ffcf70bfd0ad0a52502e7e4a49d4e))

- Add explanatory comment to empty except in test_container_factory_hook ([`6c5ff77`](https://github.com/awslabs/open-resource-broker/commit/6c5ff77222fe43a8952f6dc0f216a4e9c568bf27))

- Add format_machine_operation and format_template_mutation to ResponseFormattingService ([`f0e007a`](https://github.com/awslabs/open-resource-broker/commit/f0e007abd0daa310566b4880c7ec2a0782c4d789))

- Add request_id and return_request_id to MachineReferenceDTO ([`c2df2ce`](https://github.com/awslabs/open-resource-broker/commit/c2df2ce614f032fdb86ac9d6fc37d645e1282189))

- Add requestId and returnRequestId to machine entries in request status ([`353260e`](https://github.com/awslabs/open-resource-broker/commit/353260ef26a2646d5577b38a270d25195814640f))

- Add validate_aws_region to InputValidator ([`5d96de7`](https://github.com/awslabs/open-resource-broker/commit/5d96de7f55ac9cea59336402f830bf298d533820))

- Add validate_aws_region to InputValidator ([`1e748df`](https://github.com/awslabs/open-resource-broker/commit/1e748df2d1798b81cdefce24a60432de55617777))

- Address code review issues — merge machine_ids_flag, fix limit falsy-zero, normalise dest naming ([`fd13964`](https://github.com/awslabs/open-resource-broker/commit/fd13964b6660a40ac33f019d5c37dd273cc767ef))

- Address GH code quality comments — dead code, empty excepts, redundant assert ([`53ee321`](https://github.com/awslabs/open-resource-broker/commit/53ee321dc1dd36b1cb39d5c480936f8a64331518))

- Align SDK protocols.py — get_request_status request_ids, add stop/start_machines stubs ([`c04605c`](https://github.com/awslabs/open-resource-broker/commit/c04605c1c25d855850864ec436264d05d82c853d))

- Apply suggested fix to src/orb/domain/template/template_aggregate.py from Copilot Autofix ([`8bda3cf`](https://github.com/awslabs/open-resource-broker/commit/8bda3cf8b5b6673f49bbccdb3d7b485517ed7ba5))

- Cast registry to Any before hasattr reload call to satisfy pyright ([`82e05da`](https://github.com/awslabs/open-resource-broker/commit/82e05dab022f1a7fd68c1c0aee8f26e0532d6de9))

- CLI audit — ResponseFormattingService throughout, fix 11 bugs + list-returns machines ([`119771a`](https://github.com/awslabs/open-resource-broker/commit/119771af429bacf2d30a6f3e9f646126e9c30502))

- Config commands wrap results in InterfaceResponse ([`d4c0ebf`](https://github.com/awslabs/open-resource-broker/commit/d4c0ebfa9a8af7b8f46bfa04489c9e1abc5c30e3))

- Correct InfrastructureError import path in http_response_handler test ([`b737799`](https://github.com/awslabs/open-resource-broker/commit/b737799474f7cc2d1f8e55245fd182c89751165f))

- Correct stale test assertions — requestId→request_id, long→verbose, detailed→verbose, fix import order ([`be39857`](https://github.com/awslabs/open-resource-broker/commit/be3985726b6193082af0e699f06d7a1a54d3d601))

- Extract build_parser(), add --detailed to providers health, add CLI contract tests ([`1a51349`](https://github.com/awslabs/open-resource-broker/commit/1a513499fadec947306f643d5fc4494fbee209de))

- Fix actionlint errors in preview job ([`b2f457f`](https://github.com/awslabs/open-resource-broker/commit/b2f457f6619ea307e38d503560b99b42483c704c))

- Forward offset, limit, status from args to ListRequestsInput in handle_list_requests ([`15bcde4`](https://github.com/awslabs/open-resource-broker/commit/15bcde4225abd51ea23ea2827df04dae2e37225e))

- Handle_system_health returns InterfaceResponse on happy path ([`f7f8928`](https://github.com/awslabs/open-resource-broker/commit/f7f89287c918494ff4d23fb163475ca650cf0697))

- Handle_system_health returns InterfaceResponse, update tests to match; fix list_all→find_all in system_handlers ([`949147b`](https://github.com/awslabs/open-resource-broker/commit/949147b0a124bf200c57c69d853ff4ad2e85f4cf))

- Health endpoint runs checks before returning status ([`1f0e120`](https://github.com/awslabs/open-resource-broker/commit/1f0e120e93e299c9c4adb7fa2892773fa16ff7a3))

- Health_command_handler returns dict, fix system_health return type ([`cc08ae5`](https://github.com/awslabs/open-resource-broker/commit/cc08ae5b2c8c86412c4fd41338450b3290ff35c2))

- Include templates in RefreshTemplatesHandler command.result ([`d1c66b3`](https://github.com/awslabs/open-resource-broker/commit/d1c66b3cb38607ac83b0cd4837755f28d6908a48))

- Infrastructure handlers exit codes and data; templates generate error key ([`192e9c3`](https://github.com/awslabs/open-resource-broker/commit/192e9c3437ad45b35daeae0504098548e5594213))

- Log actual provider types on init instead of stale mock fallback ([`d7bc390`](https://github.com/awslabs/open-resource-broker/commit/d7bc3909f19f52dd3413bd3ddfe5905410ea7b70))

- Log provider instances (not type) on successful init ([`761f018`](https://github.com/awslabs/open-resource-broker/commit/761f018b1a7f435a8061612152dc0deca401116e))

- Machine handlers return type annotations and None guard ([`5330f0c`](https://github.com/awslabs/open-resource-broker/commit/5330f0cc3cc9a1009cf4048daa34529f0cf1e969))

- Machines stop/start use ResponseFormattingService; machines show wraps result in InterfaceResponse ([`4b70e5d`](https://github.com/awslabs/open-resource-broker/commit/4b70e5dacfdaf92efb22fb52202462fbcfe6d4b6))

- Map shutting-down/stopping machine state to executing not fail ([`66bd90b`](https://github.com/awslabs/open-resource-broker/commit/66bd90be6e6c966c54276e44f9e7c2fea629b145))

- Move AWS naming patterns into providers block, move database into storage, add contract test imports ([`8595693`](https://github.com/awslabs/open-resource-broker/commit/8595693f8fe854c43237a3bb65908e8334e03ac8))

- Normalise validation error dicts in request/machine/template handlers ([`a47057f`](https://github.com/awslabs/open-resource-broker/commit/a47057f4fbb03dba12d979c7ceda6f35e4328df7))

- Orchestrator consistency cleanup — config nesting, duplicate imports, health handler ([`d73d156`](https://github.com/awslabs/open-resource-broker/commit/d73d156e38d99028356462f94fb990a815f3abf6))

- Orchestrator consistency — 18 issues across serialisation, registry wiring, and envelope shape ([`43fc771`](https://github.com/awslabs/open-resource-broker/commit/43fc77184078317fe38d2dca1e9a4f85aef3c304))

- PR #173 second review — 7 issues across interface, MCP, AWS adapter, and DI ([`4b14268`](https://github.com/awslabs/open-resource-broker/commit/4b14268ad552263efca390cd16de3ff590933ab6))

- Preserve historical machine data (IP, subnet etc) for terminal/transitional states ([`24687b0`](https://github.com/awslabs/open-resource-broker/commit/24687b05b946293b1dde0408de4e12da13327f46))

- Providers JSON output + providers get command + scheduler validate DTO + system status real metrics + test type fixes ([`351c443`](https://github.com/awslabs/open-resource-broker/commit/351c443c29910c36c510436a21db506d04a908a7))

- Providers select now persists default via config write + fix args.provider_name ([`a2c861e`](https://github.com/awslabs/open-resource-broker/commit/a2c861e2447827f7925730939b3140e558b0e0cb))

- Remove --detailed subparser args; --verbose is already global ([`284adc5`](https://github.com/awslabs/open-resource-broker/commit/284adc5eeac2ad533c96254e7ab8d00bc11d7957))

- Remove broken requests create/return registry entries; explicit provider factory signatures ([`6aaf640`](https://github.com/awslabs/open-resource-broker/commit/6aaf640e607472c60b00ed051b990a2a32d6e78e))

- Remove PrivateIpAddress from required AWS instance fields — absent for shutting-down/terminated instances ([`2fdecb8`](https://github.com/awslabs/open-resource-broker/commit/2fdecb8340504eb2aba5968e475e0788f6a75c5f))

- Remove redundant if condition from release job ([`5fb6cf8`](https://github.com/awslabs/open-resource-broker/commit/5fb6cf8b4694e590251b41b44ac8448ac396ac0a))

- Rename GetRequestQuery.long→verbose, wire duration/success_rate/launch_template into RequestDTO ([`1909536`](https://github.com/awslabs/open-resource-broker/commit/1909536de0f79cf853550806789d1b386a3c6972))

- Rename machines list --template-id to --request-id and fix extract_output_format ([`8f3c451`](https://github.com/awslabs/open-resource-broker/commit/8f3c45109a5409142ee50edec7fc132a8b5830d2))

- Rename providers select positional to provider_name and add --args alias on exec ([`3d4db94`](https://github.com/awslabs/open-resource-broker/commit/3d4db94e64f264508f3fc912ea0cbe6fed42508a))

- Replace _make_bus_handler with proper handlers; wrap system metrics and mcp handlers in InterfaceResponse ([`a507da3`](https://github.com/awslabs/open-resource-broker/commit/a507da3bae66f8829b636eab58c13bd60d99c1c6))

- Replace broken upload-sarif with SPDX dependency submission for SBOM upload ([`efbca6a`](https://github.com/awslabs/open-resource-broker/commit/efbca6a546d9df9d15682df383ed13cb0f48b275))

- Replace empty string choice with auto for force_level input ([`63d3e8d`](https://github.com/awslabs/open-resource-broker/commit/63d3e8dae8e99feb15fdda13f25d1b5724b2b924))

- Replace MCP _get_tool_schema name-heuristic with static schema dict; fix count→machine_count ([`32c63e9`](https://github.com/awslabs/open-resource-broker/commit/32c63e9e83aba2903b30e869dabb25bcdb4d5a33))

- Resolve 2 test warnings — unawaited coroutine + asyncio fixture scope ([`0eac5b3`](https://github.com/awslabs/open-resource-broker/commit/0eac5b32543c677a3c75fb21397acf5106af9f48))

- Resolve 2 test warnings — unawaited coroutine + asyncio fixture scope ([`d300975`](https://github.com/awslabs/open-resource-broker/commit/d300975df282a1759a2bc5ebf75831bc3287dd7d))

- Resolve pyright errors from CLI consistency changes ([`5370acf`](https://github.com/awslabs/open-resource-broker/commit/5370acfe52e867136773234c005083197187096b))

- Resolve pyright errors from interface consistency changes ([`3f717b9`](https://github.com/awslabs/open-resource-broker/commit/3f717b978ef35f3ad1ac9202862366fda800db88))

- Resolve remaining pyright errors in handlers and contract tests ([`f954b89`](https://github.com/awslabs/open-resource-broker/commit/f954b897c2ba266c2704a8d04862e216918aab1e))

- Resolve ResponseFormattingService from DI singleton in dependencies.py ([`e5e2168`](https://github.com/awslabs/open-resource-broker/commit/e5e21682f98c3a4a81df5f5d822f21ea33935f77))

- REST provider_name filter on list_machines, stream decorator, typed validate body, requested_count alias ([`39be77c`](https://github.com/awslabs/open-resource-broker/commit/39be77ccecdfbc31ddda5ba6cb18985301e57bfc))

- Restore missing pytest markers (api, security) in pyproject.toml ([`2203486`](https://github.com/awslabs/open-resource-broker/commit/2203486db00d6feabf896bf78a884875fc7414f8))

- Restore naming patterns to providers.aws config, clean up dead config keys, fix contract test imports ([`8380de7`](https://github.com/awslabs/open-resource-broker/commit/8380de7acb8dea47e1cf9fc9ed2a6ff33225ee9b))

- Restore shutting-down to terminal count in request status ([`97ae241`](https://github.com/awslabs/open-resource-broker/commit/97ae241e20f6474304cce97e371e5462bff8ea9e))

- Return minimal machine record for terminal/transitional AWS states instead of failing validation ([`e05f960`](https://github.com/awslabs/open-resource-broker/commit/e05f9608864fa79f92872238de5164edeb450f78))

- Return path and machine display bugs ([`d4d2f07`](https://github.com/awslabs/open-resource-broker/commit/d4d2f0724c4c44536be64b2b87a9d4520bf93799))

- Return request not complete until machines fully terminated ([`677ee11`](https://github.com/awslabs/open-resource-broker/commit/677ee11fcddf23f21f47aa65369ab150387546b7))

- Router int-return guard for provider handlers ([`8d2ff5c`](https://github.com/awslabs/open-resource-broker/commit/8d2ff5c62d76c9f629f24194e60a5628b31f57dc))

- Ruff format and import order in loader and aws_provider_strategy ([`c6523bc`](https://github.com/awslabs/open-resource-broker/commit/c6523bca3378c608126f62e69f8a8cbf1020530c))

- Ruff import sort in orchestrator_registry and test file ([`a54af2f`](https://github.com/awslabs/open-resource-broker/commit/a54af2f734e14aef6ef0c641c6ab3b667d2289ed))

- Scheduler response formatting — HF spec fields, status_reason promotion, null stripping ([`f86e142`](https://github.com/awslabs/open-resource-broker/commit/f86e142b2124e636522a29a26e218113070aaab2))

- Scheduler validate exit code; mcp safe args.format access; init handles KeyboardInterrupt ([`c65677b`](https://github.com/awslabs/open-resource-broker/commit/c65677b4c032525c3f70aaa645bcffb9cc3cd6fe))

- SDK/REST/MCP output consistency — MCP tool registration, InterfaceResponse serialisation, REST formatter injection ([`6f24755`](https://github.com/awslabs/open-resource-broker/commit/6f24755c356555b2102592b7d8c08e6b44e2c39e))

- Show machine's own request_id in request status response ([`7e66cdd`](https://github.com/awslabs/open-resource-broker/commit/7e66cdd17077f861377fd0b47a79ae9f15ec4270))

- Smart requestId/returnRequestId display based on request context ([`0198a0e`](https://github.com/awslabs/open-resource-broker/commit/0198a0e2c528b485f2ffb6c94a5416ed245fa083))

- Storage health/metrics model_dump serialisation and storage test exit code ([`224f6cd`](https://github.com/awslabs/open-resource-broker/commit/224f6cd0762ab6ae18e98f2629e16fca1c55497d))

- Storage validate uses storage query; health/metrics wrapped in InterfaceResponse ([`b0d236f`](https://github.com/awslabs/open-resource-broker/commit/b0d236f65a4b3ebb63b1146a9dabc7245aa591ed))

- System reload/health/metrics use ResponseFormattingService; add format_success ([`48b556c`](https://github.com/awslabs/open-resource-broker/commit/48b556cec90499664c0c933269dd18636f3ddbb5))

- Template handlers return types and remove stale scheduler references ([`0df6d61`](https://github.com/awslabs/open-resource-broker/commit/0df6d61d3390e29b7adb8b3270fa943b17e3853b))

- Template_id filter, reload CLI args, flag_request_id handling, system_command_handlers cleanup ([`20bbd99`](https://github.com/awslabs/open-resource-broker/commit/20bbd996a34e83e534e9eedb778b0a3c25abc483))

- Unify handle_system_health return type to always return InterfaceResponse ([`6922ac3`](https://github.com/awslabs/open-resource-broker/commit/6922ac349aecb21f3b600b21d46eacf90e90f43a))

- Update aws_templates.json defaults and align config test assertions ([`ac61a84`](https://github.com/awslabs/open-resource-broker/commit/ac61a84b13fa9e8adb06216037c383c5c6e6b3c8))

- Update test schemas and fixtures for cloudHostId fallback behaviour ([`cd21b26`](https://github.com/awslabs/open-resource-broker/commit/cd21b2684701ee2f2e42d83af062a65fb5d711ab))

- Use correct ConsolePort method in init KeyboardInterrupt handler ([`6c8e300`](https://github.com/awslabs/open-resource-broker/commit/6c8e3008b2bc8ea1674e000b9025b4c36180a9f5))

- Use find_all() instead of list_all() in storage health probe ([`b16383d`](https://github.com/awslabs/open-resource-broker/commit/b16383d729096d62862ddb81a9ce8c1878928825))

- Use relative path in test_arch_checker_passes ([`ed23b36`](https://github.com/awslabs/open-resource-broker/commit/ed23b3642d7883f859de03ff0c1c9636c7ae5a76))

- Wire --strategy, --timeout, --request-type, --force, --timestamp-format args through to DTOs; fix infrastructure --all-providers dead branch ([`7e059d6`](https://github.com/awslabs/open-resource-broker/commit/7e059d64af8c86492dc5ed329cff451162354263))

- Wire --verbose through storage health with real latency probe ([`e1a7f26`](https://github.com/awslabs/open-resource-broker/commit/e1a7f26032f8a5eee329cb47ce3d56dffb3a0a67))

- Wire --verbose through system/config/storage handlers, remove --detailed everywhere ([`8009d5b`](https://github.com/awslabs/open-resource-broker/commit/8009d5be48bf739063cbc15a6be7977b3db59637))

- Wire dropped params in list_machines, list_templates, return_requests, provider_health, provider_metrics, get_template handlers ([`37f6feb`](https://github.com/awslabs/open-resource-broker/commit/37f6feb5f311e8e504a888688fa01ff58d703f27))

- Wrap raw dict error returns in InterfaceResponse for machine and template handlers ([`995080c`](https://github.com/awslabs/open-resource-broker/commit/995080c7209fc5e734722759fec9d5f7ea7358c7))

### Chores

- Monthly dependency maintenance ([`c3fc3b2`](https://github.com/awslabs/open-resource-broker/commit/c3fc3b2d3741502c74c6c3c0ec149bb3e6c0477f))

- Monthly dependency maintenance ([`cf7eccc`](https://github.com/awslabs/open-resource-broker/commit/cf7eccc0422055b17c538c8bdae1896c0efdd3e9))

- Replace author attribution with AWS ORB Maintainers ([`0c9486c`](https://github.com/awslabs/open-resource-broker/commit/0c9486cd67784315daad27a513fdde9ce5da4d71))

### Code Style

- Auto-format code with ruff [skip ci] ([`dee2bb4`](https://github.com/awslabs/open-resource-broker/commit/dee2bb4c79fe809844032156df84d4c8f0b85438))

- Auto-format code with ruff [skip ci] ([`e739941`](https://github.com/awslabs/open-resource-broker/commit/e739941235b79191042d8bca69c2069fb6147675))

- Auto-format code with ruff [skip ci] ([`b89e763`](https://github.com/awslabs/open-resource-broker/commit/b89e76373b73f88b0e4dec5b4a90752022c12998))

- Auto-format code with ruff [skip ci] ([`9a37366`](https://github.com/awslabs/open-resource-broker/commit/9a373666f77377fab9b40cf680a1151ff92daea9))

- Auto-format code with ruff [skip ci] ([`7fd9934`](https://github.com/awslabs/open-resource-broker/commit/7fd9934a33eb385030f88119455ab09341280470))

- Auto-format code with ruff [skip ci] ([`774c390`](https://github.com/awslabs/open-resource-broker/commit/774c390b8ce6b56c7ae14cfba6a2b8932fae3fe6))

- Auto-format code with ruff [skip ci] ([`b0ef843`](https://github.com/awslabs/open-resource-broker/commit/b0ef843b532fefaa64c04ab37ea86ddce7d20d2e))

- Auto-format code with ruff [skip ci] ([`d9bdaaa`](https://github.com/awslabs/open-resource-broker/commit/d9bdaaa8fbc29f06356264d1a47096855285b2a3))

- Auto-format code with ruff [skip ci] ([`fadda1d`](https://github.com/awslabs/open-resource-broker/commit/fadda1d9e9067efc6e40faa1f93e3ad7496c6168))

- Auto-format code with ruff [skip ci] ([`c8ebf6b`](https://github.com/awslabs/open-resource-broker/commit/c8ebf6bd9691682878aa4e4189c66f2645560553))

- Auto-format code with ruff [skip ci] ([`36716c1`](https://github.com/awslabs/open-resource-broker/commit/36716c1a9662a01dd6ba28b1912e5bd89f08a03a))

- Auto-format code with ruff [skip ci] ([`e1344e6`](https://github.com/awslabs/open-resource-broker/commit/e1344e653b666b18648e750f94bcd7df55148992))

- Auto-format code with ruff [skip ci] ([`ba5edbe`](https://github.com/awslabs/open-resource-broker/commit/ba5edbe8c45c7349973f0cd912e8ba2d6a4d1f23))

- Auto-format code with ruff [skip ci] ([`d9383a7`](https://github.com/awslabs/open-resource-broker/commit/d9383a72d4ef02c300b8278ee22defe071cf2f92))

- Fix import ordering for response_formatting_service move ([`b20ae24`](https://github.com/awslabs/open-resource-broker/commit/b20ae2491d1542510cf7ca3d35d7d68225334f35))

- Fix import ordering in contract and e2e test files ([`d37ea5d`](https://github.com/awslabs/open-resource-broker/commit/d37ea5d70e65013bdadf9e0a8a4015ffd8828d62))

- Fix import ordering in storage_command_handlers ([`fca491c`](https://github.com/awslabs/open-resource-broker/commit/fca491ce27902addac0292e06ac3945e94900f90))

- Fix ruff format and import ordering in test files ([`ee26a0d`](https://github.com/awslabs/open-resource-broker/commit/ee26a0dfd90d2f81e4ba18f166605d7332352809))

- Ruff import sort fixes ([`d04ff94`](https://github.com/awslabs/open-resource-broker/commit/d04ff94cb75c889a1d07a62c7416e5d20a90a2ab))

### Continuous Integration

- Add Codecov test analytics — junit_family=legacy and test-results-action upload ([`53e2efc`](https://github.com/awslabs/open-resource-broker/commit/53e2efcd7ac4edb82daf9f960e61b5ce165c3ef6))

- Add CODECOV_TOKEN to codecov upload step ([`0f4fc9e`](https://github.com/awslabs/open-resource-broker/commit/0f4fc9e94a57951582d551e7fa3a1aaebad0693c))

- Consolidate pytest/coverage config, add codecov.yml, promote CI badges to README ([`6a8a120`](https://github.com/awslabs/open-resource-broker/commit/6a8a1205f8c89ee8f6f7d270a3a44ebbf755eb6e))

- Remove mypy from pre-commit hooks and pyproject.toml excludes ([`1ea0a77`](https://github.com/awslabs/open-resource-broker/commit/1ea0a77a87d56f5afcbe3d60ee621bfcd4142c0f))

- Remove mypy — pyright covers all type checking ([`ec8f63f`](https://github.com/awslabs/open-resource-broker/commit/ec8f63f95e20101e702d375bd111891108118109))

### Documentation

- Add Documentation badge to README ([`2aa45a7`](https://github.com/awslabs/open-resource-broker/commit/2aa45a765f715c558fe1d6f0ffbedd692f90ec06))

- Remove duplicate CI badges from Documentation & CI details section ([`9b37555`](https://github.com/awslabs/open-resource-broker/commit/9b375552e162a3437d119ba8573e54c74afb8708))

### Features

- Add --wait/--timeout to machines return and machines terminate ([`99de4fe`](https://github.com/awslabs/open-resource-broker/commit/99de4fe9e08a951f540903b928647d917a773f56))

- Add force_level input to workflow_dispatch for manual bump override ([`ed277ca`](https://github.com/awslabs/open-resource-broker/commit/ed277ca8d5967e4294747329952a0b89836a964e))

- Add scheduler/storage orchestrators, formatter methods, migrate handlers ([`0d598d2`](https://github.com/awslabs/open-resource-broker/commit/0d598d2e6356586c11c60d898263c387590f8179))

### Performance Improvements

- Run return deprovisioning as background task ([`791239d`](https://github.com/awslabs/open-resource-broker/commit/791239d352fd99291d078ac79c559602a4cc18fc))

- Skip describe calls on return path when resource_mapping provided ([`03cf7e1`](https://github.com/awslabs/open-resource-broker/commit/03cf7e1e904d572762a16b48dc1961a9ce277879))

- Skip describe_instances on EC2Fleet instant fleet hot path ([`7f68269`](https://github.com/awslabs/open-resource-broker/commit/7f682691551e15e17388fa56f240301b9e9247dd))

### Refactoring

- Decouple AWS defaults from default_config.json into provider-owned config ([`92a7b30`](https://github.com/awslabs/open-resource-broker/commit/92a7b3012c5f2b59c14ddca9a04874f3c1fddbdf))

- Extract _extract_status_reason helper in machine_adapter ([`8ab0514`](https://github.com/awslabs/open-resource-broker/commit/8ab05147f0dd06b070b7350a3c04bbb45ff8c0ab))

- Extract composition root to orb.bootstrap package ([`c819ec8`](https://github.com/awslabs/open-resource-broker/commit/c819ec870cb72339f6e85350f63e5a85a6774193))

- Introduce ResponseFormattingService for uniform handler return values ([`ddf0869`](https://github.com/awslabs/open-resource-broker/commit/ddf0869f45a4cc75133311fe77f4b4f4af42b2c7))

- Move ResponseFormattingService to interface layer + fix warnings ([`4924e5a`](https://github.com/awslabs/open-resource-broker/commit/4924e5af65bdac0f52b7b10122a5e697e214d88a))

### Testing

- Fix async request poll mock shape and key names ([`92d4868`](https://github.com/awslabs/open-resource-broker/commit/92d486874daf5ef026046da328be4ff516cb240d))

- Fix dead formatter assignment and self-comparison assertion ([`5027aca`](https://github.com/awslabs/open-resource-broker/commit/5027acaa3aae3378c0247b1cfa5010b924a2c064))

- Fix e2e spot fleet tests — use AWSTemplate and correct RequestStatus values ([`2df3d87`](https://github.com/awslabs/open-resource-broker/commit/2df3d8709a02eeaf9acfbd9c63999723eaf2df5f))

- Suppress unused scheduler variable warnings ([`575cc6b`](https://github.com/awslabs/open-resource-broker/commit/575cc6badf243a433c7085b51754f13a061c6bee))

- Unwrap InterfaceResponse in contract test helpers ([`4be88c9`](https://github.com/awslabs/open-resource-broker/commit/4be88c9ff4b1e5cfdeaf942bee1de25662c0cd2a))

- Update machines start/stop tests for InterfaceResponse return type ([`8e1b894`](https://github.com/awslabs/open-resource-broker/commit/8e1b89463fbf31cba69f2ef425b6b0448c61f724))

- Wire ProviderRegistryPort into mock container in full workflow test ([`fd6ba4d`](https://github.com/awslabs/open-resource-broker/commit/fd6ba4d4d5177735ca423ebb002af4c5934d3bb0))

---

**Detailed Changes**: [v1.4.0...v1.5.0](https://github.com/awslabs/open-resource-broker/compare/v1.4.0...v1.5.0)

## v1.4.0 (2026-03-18)

### Bug Fixes

- Config dead code removal and env var fixes ([`ccf9fe1`](https://github.com/awslabs/open-resource-broker/commit/ccf9fe16840d2fc9631a11aaa84adfd1117ccc1c))

- Post-review robustness — polling abort threshold, no_op on empty return, hasattr cleanup ([`436436c`](https://github.com/awslabs/open-resource-broker/commit/436436c1ae0c8856d3b64439588515f3df28f339))

- RequestStatusError crash and SDK pagination kwargs dropped ([`3490587`](https://github.com/awslabs/open-resource-broker/commit/34905878fda40e01b507344279b487a7453533e0))

- Resolve 127 reportCallIssue pyright errors in test suite ([`d7e1fc2`](https://github.com/awslabs/open-resource-broker/commit/d7e1fc256bd154f6fccde2036a7bdb54c2669c00))

- Resolve 7 SDK and orchestration bugs identified during doc alignment ([`7bd4667`](https://github.com/awslabs/open-resource-broker/commit/7bd4667c648f64d2f1fab61d06a85080ecbc24fc))

- Resolve CI failures, CodeQL issues, and code quality comments ([`46c95b4`](https://github.com/awslabs/open-resource-broker/commit/46c95b49299586b394a0d2e29cdf288823ffe7ec))

- Template storage round-trip and SDK scheduler override correctness ([`41cd99f`](https://github.com/awslabs/open-resource-broker/commit/41cd99fd617c1293dc0c7f9c0ae67be9132b32c5))

- Unify Command/Query ABC hierarchy to eliminate cast(object) workarounds ([`b6b6c4f`](https://github.com/awslabs/open-resource-broker/commit/b6b6c4fd413a0dbdc9a5b9dd4fc108fb72fbee59))

- Wire remaining orchestrators into DI registry; thin CLI and REST handlers ([`f4f16de`](https://github.com/awslabs/open-resource-broker/commit/f4f16dec120d2dab3788519d6f9a5a8957f6c28d))

### Documentation

- Delete APIHandlerFactory dead code and clean up stale references ([`d376216`](https://github.com/awslabs/open-resource-broker/commit/d37621619c57ea00ccd5705e9872180a819af5a6))

### Features

- Add NotFoundError and AlreadyExistsError to SDK; surface DuplicateError→409 ([`490b8a0`](https://github.com/awslabs/open-resource-broker/commit/490b8a0eaa0172e9ec5d592c4cd7c3c6ba471710))

- Add stop/start/provider orchestrators; swap concrete buses for ports ([`799e463`](https://github.com/awslabs/open-resource-broker/commit/799e463b72626a4e538f6bd54fd4bd4851e5f7d3))

- Add template orchestrators — Create, Update, Delete, Validate, Get, List, Refresh ([`7beca6e`](https://github.com/awslabs/open-resource-broker/commit/7beca6e394938063a0fc12b0f3ffe2d19cc622bc))

- Orb config show — GetSystemConfigQuery with nested section DTOs ([`67df91b`](https://github.com/awslabs/open-resource-broker/commit/67df91be9f5ba372096072fd2749511573c7687a))

- Orchestration layer — base class, registry, 9 core orchestrators ([`78b9762`](https://github.com/awslabs/open-resource-broker/commit/78b9762e6a6688993fc6744bd5cc2b2a259a3400))

- Rewrite CLI/MCP and REST template handlers to use orchestrators ([`582fa37`](https://github.com/awslabs/open-resource-broker/commit/582fa3756f008a4d1d83e37d859bcc30afe294b3))

- Wire SDK and CLI adapters to orchestrators ([`201dad1`](https://github.com/awslabs/open-resource-broker/commit/201dad134d2ce1f16497b70248f34f0794b0a311))

---

**Detailed Changes**: [v1.3.0...v1.4.0](https://github.com/awslabs/open-resource-broker/compare/v1.3.0...v1.4.0)

## v1.3.0 (2026-03-16)

### Bug Fixes

- Add explanatory comment to empty except in client.py wait_for_request ([`3c88554`](https://github.com/awslabs/open-resource-broker/commit/3c885547e0d69c2c7484005a6a79ce3634d4c67f))

- Add explanatory comment to empty except in reset_singletons.py ([`86ddca1`](https://github.com/awslabs/open-resource-broker/commit/86ddca1d977f6ab42b2968592f1a9e026aed0956))

- Add get_cache_location() to platform_dirs and route cache through it ([`1546b0b`](https://github.com/awslabs/open-resource-broker/commit/1546b0b2b8c007eb9c2cb7ee722e9fd2fc26e35b))

- Add increment_gauge/decrement_gauge to MetricsCollector ([`0e949f5`](https://github.com/awslabs/open-resource-broker/commit/0e949f5f5e23f2fcd148c5683463ceb4cfc2d51e))

- Add instance_type/image_id to UpdateTemplateCommand, fix aggregate methods and immutable pattern ([`0247d8f`](https://github.com/awslabs/open-resource-broker/commit/0247d8ffc1a3ed011525afa5d4c9f3c235c203fc))

- Add logging to empty except blocks and suppress unused param warnings ([`6b194f9`](https://github.com/awslabs/open-resource-broker/commit/6b194f9279bd5dafd2899105bba5dbdd51161b5b))

- Add ORB_ROOT_DIR support to all platform_dirs functions and fix install paths ([`5af378c`](https://github.com/awslabs/open-resource-broker/commit/5af378c59a7c63a6b593218cdfbbfdcc7343006f))

- Add type: ignore[return] to Protocol stubs and fix unused vars in delegation guard ([`5ca57e5`](https://github.com/awslabs/open-resource-broker/commit/5ca57e5ecb839d8fe00dbff26824c66ca79c8f47))

- Address code quality bot comments — pass in ABC, remove lambdas, unused imports ([`9aae52d`](https://github.com/awslabs/open-resource-broker/commit/9aae52dbc018a40e04b5db6f146ed39fd5381c22))

- Address code quality review comments ([`42a0d23`](https://github.com/awslabs/open-resource-broker/commit/42a0d233fcb295a35059580e30476f0087be6eec))

- Address GH code quality comments on PR 169 ([`fd50c3f`](https://github.com/awslabs/open-resource-broker/commit/fd50c3ff2c829a5158aac92df4382beb5e8d3427))

- Address GH Code Quality findings and ruff violations ([`55f57b0`](https://github.com/awslabs/open-resource-broker/commit/55f57b0b74c21313d6e54aa0fee861a0418b56e2))

- Address remaining GH code quality comments ([`14aa70e`](https://github.com/awslabs/open-resource-broker/commit/14aa70ee301641a5a1541571f3cf549ca87784df))

- Address remaining GH Code Quality comments on PR #158 ([`ad3356a`](https://github.com/awslabs/open-resource-broker/commit/ad3356a2014a8bd037ac8bb62cfc3fe3ccf12e2e))

- Bypass registry cache in _discover_infrastructure ([`e388dcc`](https://github.com/awslabs/open-resource-broker/commit/e388dcc6790d7bd158808035548554176f87c8d8))

- CI metrics workflow, Docker config, and example config cleanup ([`127f051`](https://github.com/awslabs/open-resource-broker/commit/127f05102684a5182ac8034b6577addda1bad6bc))

- Clean up ORB_CONFIG_DIR env var in onaws test fixtures ([`dcb979d`](https://github.com/awslabs/open-resource-broker/commit/dcb979d5336c2e979dc371d13450da68646f6fd8))

- Clear BaseRegistry._instances on singleton reset to fix test isolation gap ([`0600447`](https://github.com/awslabs/open-resource-broker/commit/06004471e59e79b20bd005df2adf81cf46ef210b))

- CLI --wait polling, flag_ prefix, storage validate, --validate-only flag ([`6d8776b`](https://github.com/awslabs/open-resource-broker/commit/6d8776b79697c81873c2031bd8f049d24e5aad31))

- Complete audit fixes for tasks 1714 and 1718 ([`b3fb825`](https://github.com/awslabs/open-resource-broker/commit/b3fb825dcff8a81f36b6b2d330267263d2588eb9))

- Consolidate dual import in test_provisioning_orchestration_service_di ([`66494cb`](https://github.com/awslabs/open-resource-broker/commit/66494cb841786700d6b79e1d7be8fd499037e295))

- Consolidate hardcoded request ID prefixes and wire config-driven defaults ([`a893699`](https://github.com/awslabs/open-resource-broker/commit/a89369945f45bb5169de85ee8b6e8cac21f87b4d))

- Correct import path in domain configuration_service ([`582f323`](https://github.com/awslabs/open-resource-broker/commit/582f32399a985e6869f2a5e6fa1ad0f59bf6d519))

- Correct test imports for exception classes ([`60e759d`](https://github.com/awslabs/open-resource-broker/commit/60e759d6865585af6a57b2544c792527426f4eda))

- Correct test_acquire_fleet_missing_fleet_type_returns_failure assertion ([`d3bf596`](https://github.com/awslabs/open-resource-broker/commit/d3bf5963d22f7e38ded16cd23ef9bcf70368d90d))

- Credentials-first flow and VPC discovery stale cache in orb init ([`7fb7858`](https://github.com/awslabs/open-resource-broker/commit/7fb78589bb6ca3ddd40039d44363c37953baba1c))

- Defer setup_environment() until after arg parse, skip for orb init ([`cbb392d`](https://github.com/awslabs/open-resource-broker/commit/cbb392d610ec817eeaf19cac0a91a20b528e4084))

- Delete dead DomainConfigurationService and fix pyright errors ([`8146633`](https://github.com/awslabs/open-resource-broker/commit/81466332ca979d42ac15530d53eff2c2713c92a8))

- Delete dead monitoring MetricsEventHandler, fix gauge methods in application handler ([`bd34c7a`](https://github.com/awslabs/open-resource-broker/commit/bd34c7a96dc4107b443e8c5ad24535873a5aa99a))

- Delete dead test files and consolidate smoke imports ([`c1e6282`](https://github.com/awslabs/open-resource-broker/commit/c1e6282e134f1b2f5d067fdb343c91f3cc966e1d))

- Fix _check_application_health double-run, disk check path, and health_dir work/ placement ([`eadf5fa`](https://github.com/awslabs/open-resource-broker/commit/eadf5fafdfbad2e14f38c1c9bc2dd40ff3fcd9d8))

- Fix pyrightconfig.json absolute venvPath ([`03ef967`](https://github.com/awslabs/open-resource-broker/commit/03ef9675cf992d7339002a32a0cbc525a703a351))

- Get_loaded_config_file() uses get_config_location() not relative paths ([`886ef70`](https://github.com/awslabs/open-resource-broker/commit/886ef7046dc20144c6250deed3f04f98abaea2aa))

- Guard boto3 client creation with moto in test fixtures ([`5442d82`](https://github.com/awslabs/open-resource-broker/commit/5442d82fa8c6d880662f1e319ad9991129a27a22))

- Guard get_domain_events/clear_domain_events with hasattr in template repository ([`c2b1825`](https://github.com/awslabs/open-resource-broker/commit/c2b182520bf819b6581a687554348aacffba10fb))

- Guard is_in_use() with hasattr in DeleteTemplateHandler ([`302a27b`](https://github.com/awslabs/open-resource-broker/commit/302a27bd1c6f0b67eafec36fa72ff15e602df536))

- Guard metrics flush_traces logger call against shutdown race ([`079f3ea`](https://github.com/awslabs/open-resource-broker/commit/079f3eabd99018e1c248ff90b406383bb34381ec))

- Handle all input shapes in transform_subnet_id ([`d9829e0`](https://github.com/awslabs/open-resource-broker/commit/d9829e0d0caaae540dd0f4776015f3e32127b0bb))

- Handle None provider_config in create_aws_strategy ([`d112a04`](https://github.com/awslabs/open-resource-broker/commit/d112a04e14169cd513e37af7072bda2a53acc397))

- Implement active_only filter in ListTemplatesHandler, align SDK default ([`f3be764`](https://github.com/awslabs/open-resource-broker/commit/f3be76459458a344a3f61f19c4a93930ec1b3d2d))

- Implement get_cleanup_config in ConfigurationAdapter ([`0036f85`](https://github.com/awslabs/open-resource-broker/commit/0036f85bf9869915455aab9e1982c1a64195f0f1))

- Include requestId in orb requests list output ([`0b7344d`](https://github.com/awslabs/open-resource-broker/commit/0b7344d9a4dae15f74607ddb71d959fde688627f))

- Inject ConfigurationPort into ProviderRegistry singleton via DI ([`4f62eba`](https://github.com/awslabs/open-resource-broker/commit/4f62eba59636d381d5e797a52ea75ce45e0145ad))

- Inject ConsolePort into AWSProviderStrategy for infrastructure discovery ([`4b919ee`](https://github.com/awslabs/open-resource-broker/commit/4b919ee12c47822f7b34e2853bd7a2f4d348d29a))

- Inject ConsolePort into AWSProviderStrategy from DI container ([`06a0253`](https://github.com/awslabs/open-resource-broker/commit/06a0253223b8f926409b006f6601657eb1f076cc))

- Inject LoggingPort into HealthCheck and add PermissionError fallback in mkdir ([`e641d5d`](https://github.com/awslabs/open-resource-broker/commit/e641d5d5baeba9ac0b16b3f19712ee0fffd708a9))

- Load default_config.json via importlib.resources in ConfigLoader ([`e5f0de3`](https://github.com/awslabs/open-resource-broker/commit/e5f0de3c94e9801e2c4b32446c5a113e66e047d7))

- Make Codecov upload non-fatal when coverage XML is missing ([`220e702`](https://github.com/awslabs/open-resource-broker/commit/220e7023512de6ee844ba09cb9cd4c5d6ea1acae))

- Make HealthCheck thread-safe and register_check idempotent ([`4835da5`](https://github.com/awslabs/open-resource-broker/commit/4835da5c0c4f777b1fde04aebafdf32ae5759836))

- MCP tool dispatch TypeError, handle_get_template scheduler formatting, dead storage fetch ([`a7c08b4`](https://github.com/awslabs/open-resource-broker/commit/a7c08b4bdbc31434b54e03fbcbcaa6447977579d))

- MetricsCollector PermissionError fallback, MetricsEventHandler thread safety, remaining DIP violations ([`195c8b5`](https://github.com/awslabs/open-resource-broker/commit/195c8b558e0213ba59d0e93604c7d5980475967f))

- Move AWS health check registration from strategy creation to bootstrap ([`9ea5acb`](https://github.com/awslabs/open-resource-broker/commit/9ea5acb73d9d5e53e31b8dd9cd4b61b3a6576351))

- Move get_health_location() fallback inside work/ directory ([`6fdfe32`](https://github.com/awslabs/open-resource-broker/commit/6fdfe32bd6b6e6a4cfbb7937c4b27b00fa1ed719))

- Orb templates update --file now reads and applies the JSON file ([`0f7a25f`](https://github.com/awslabs/open-resource-broker/commit/0f7a25fee3e4fca3b9788d869d1c3d8413dffd95))

- Pass full template fields to validate_template_config in CreateTemplateHandler ([`87812b1`](https://github.com/awslabs/open-resource-broker/commit/87812b163a8c5f76ea0cc65396599f3d22320170))

- Pass+type-ignore in Protocol methods, log empty except in aws_cli_spec ([`29305f8`](https://github.com/awslabs/open-resource-broker/commit/29305f806b871651e14a205e6e8ed00e71dbcb7a))

- Register EventBus as DI singleton for reliable event delivery ([`c2eec29`](https://github.com/awslabs/open-resource-broker/commit/c2eec29196c63230979b784086a8a8ba17584c33))

- Register storage validate CLI command and honour --validate-only flag ([`03fd35e`](https://github.com/awslabs/open-resource-broker/commit/03fd35e04a72d90b46f2b6678c430c0c2771500b))

- Register template commands in SDK _COMMAND_OUTPUT_FIELDS ([`185709f`](https://github.com/awslabs/open-resource-broker/commit/185709f7232461deaffbbc3f1825c22a01ae8117))

- Remove collect_ignore hiding test_machine_status_cqrs_migration ([`9f5891b`](https://github.com/awslabs/open-resource-broker/commit/9f5891b09ebd82300d5d1506b836309222855593))

- Remove dead _get_installed_scripts_path function ([`757ea80`](https://github.com/awslabs/open-resource-broker/commit/757ea807a4edc599bc7718d0128661465c0fe408))

- Remove double-commit in template handlers — UoW auto-commits on __exit__ ([`45065e8`](https://github.com/awslabs/open-resource-broker/commit/45065e89ffd64626a169aca7798e859755a0e3d8))

- Remove duplicate broken SchedulerPort registration from scheduler_services.py ([`35298cc`](https://github.com/awslabs/open-resource-broker/commit/35298cce98ba6455a75377d196d0e3baa6618f64))

- Remove flaky repeated-pairs assertion from token generation test ([`4d816b4`](https://github.com/awslabs/open-resource-broker/commit/4d816b439b95efb53b28e631a251dd552547fe43))

- Remove off-script ConfigurationPort methods and fix test failures ([`6300844`](https://github.com/awslabs/open-resource-broker/commit/6300844958c49a5d163854ea7f7ffa02812602c3))

- Remove service-locator from AWSCLISpec.generate_name() ([`638d669`](https://github.com/awslabs/open-resource-broker/commit/638d6695b6b1741837849e6cb6c8e7ce55787bcf))

- Remove silent import fallback masking failures in conftest ([`c95d951`](https://github.com/awslabs/open-resource-broker/commit/c95d9513f2c11f34a846313a2d56773be070f86d))

- Remove stale test_no_aws_import_in_factory after factory.py deletion ([`b73430e`](https://github.com/awslabs/open-resource-broker/commit/b73430e3ec941e544d488bb03e2719f3549fb011))

- Remove unnecessary moto importorskip ([`cf07498`](https://github.com/awslabs/open-resource-broker/commit/cf07498289a66a76c12c4c4ddcfcee03fb7737ba))

- Remove unused patch import from test_metrics_event_handler ([`a867a1a`](https://github.com/awslabs/open-resource-broker/commit/a867a1ab00d727d891553d0d45442dbee811b7c5))

- Replace 16 assert statements with explicit AWSConfigurationError raises ([`e66090f`](https://github.com/awslabs/open-resource-broker/commit/e66090fd7705aed3b6e8280093698abc38175d97))

- Replace asyncio.get_event_loop() with non-deprecated APIs ([`b8bb85a`](https://github.com/awslabs/open-resource-broker/commit/b8bb85a8449ee9dd7f33bf5207ac2ebd1c05591f))

- Replace logging.getLogger with get_logger (DIP violation sweep) ([`a8382df`](https://github.com/awslabs/open-resource-broker/commit/a8382dfb14725241531db3f7900f138d98f76119))

- Replace mutable class-level defaults with factory functions ([`8488a86`](https://github.com/awslabs/open-resource-broker/commit/8488a86d6b88764f356f0a8959d224c6b42f7dda))

- Replace silent exception swallowing with warning logs in cleanup paths ([`2d33317`](https://github.com/awslabs/open-resource-broker/commit/2d33317893d289a10f90f9e24d2a023f002d7ab9))

- Resolve all template handler repository/aggregate interface mismatches ([`b3eb630`](https://github.com/awslabs/open-resource-broker/commit/b3eb6304e165a1315d311780c3c28326ba5508fc))

- Resolve AWS resource and launch template cleanup leaks ([`0814443`](https://github.com/awslabs/open-resource-broker/commit/0814443b40afc613630df8173439cca45ada642f))

- Resolve except-pass antipatterns, DI duplicate registration, and pytest-asyncio config ([`1c05a05`](https://github.com/awslabs/open-resource-broker/commit/1c05a05875d32933e011b306693a6983f63d632a))

- Resolve GH code quality comments on PR #169 ([`3f4efc1`](https://github.com/awslabs/open-resource-broker/commit/3f4efc1ed964af017487a620d3563a807f467948))

- Resolve GitHub code quality comments (unused imports, lambdas, ellipsis stubs) ([`11648e3`](https://github.com/awslabs/open-resource-broker/commit/11648e3bc5d1c51bbf7710e36a5dac59243abb35))

- Resolve onmoto and integration test failures ([`08488cf`](https://github.com/awslabs/open-resource-broker/commit/08488cfa3a8a95845fa7692bcb9e2a9f32229240))

- Resolve provider boundary violations, datetime serialization, and test failures ([`7789867`](https://github.com/awslabs/open-resource-broker/commit/7789867350bf4f505f074e2202ba2296b50bebb0))

- Resolve pyright diagnostics in test and adapter files ([`5da816e`](https://github.com/awslabs/open-resource-broker/commit/5da816e3d09f7b05c63bc9066cbb877ac3b74641))

- Resolve pyright diagnostics in ValidateTemplateQuery ([`a558a9e`](https://github.com/awslabs/open-resource-broker/commit/a558a9e5468a13ea157675f3f4b4efd54bbe6c89))

- Resolve pyright type errors in test files ([`448b4dd`](https://github.com/awslabs/open-resource-broker/commit/448b4ddd3acb6184b8c74549d57940f37a57ab6f))

- Resolve QA defects D1-D6 from PR #169 review ([`1327adc`](https://github.com/awslabs/open-resource-broker/commit/1327adc3e607220d589785c1f24fa5f22e931777))

- Resolve ruff issues - unused validator variable and import sorting ([`a8fc6f4`](https://github.com/awslabs/open-resource-broker/commit/a8fc6f42e36ef598d7968abefcceef931c8696db))

- Resolve ruff violations and PR code quality comments ([`3635f36`](https://github.com/awslabs/open-resource-broker/commit/3635f36bfc2d4aea1c415287c7f97ad4c74ce6c4))

- Resolve test isolation issue in templates router tests ([`971e8e7`](https://github.com/awslabs/open-resource-broker/commit/971e8e7e8f8de4410555c23393d359ceddef21a6))

- REST route ordering, sync fallback, request-type filter, dead code removal, SDK docstring ([`a9fcb60`](https://github.com/awslabs/open-resource-broker/commit/a9fcb607ea4542173b75fe9e1f29cd0301d6c96a))

- Restore health.py thread-safety fixes and monitoring test files ([`b4f8046`](https://github.com/awslabs/open-resource-broker/commit/b4f804609125322f57cb06fcce5f01ae7e09c662))

- Restore InfrastructureError local import in domain __init__ ([`8f60598`](https://github.com/awslabs/open-resource-broker/commit/8f60598e0bcc768d81d214fa1f8a5e19cd702a26))

- Rewrite loadability tests to use importlib.resources and fix stale conf docstrings ([`ac3ac7c`](https://github.com/awslabs/open-resource-broker/commit/ac3ac7c7601dfc8cde0ecb1237b15c84272e440c))

- Separate auth from operational requirements in orb init flow ([`52a46ae`](https://github.com/awslabs/open-resource-broker/commit/52a46ae6922686e7477f75f2eae9304fdac60a10))

- Sort imports in test files after exception location change ([`5acd589`](https://github.com/awslabs/open-resource-broker/commit/5acd5894de93218df9f7b12b85add2f75ae0696d))

- Sort imports to satisfy ruff I001 ([`3e0ff42`](https://github.com/awslabs/open-resource-broker/commit/3e0ff4290eadca6c08934cbb30dcda4744c09a08))

- Type _PLATFORM_DIRS_ROUTING as Callable[[], Path] to fix pyright ([`66a2e9d`](https://github.com/awslabs/open-resource-broker/commit/66a2e9d49abeaf369de05eae86ba53b5cb572bcf))

- Update health tests for HealthCheckConfig API and restore thread safety ([`5fb10ae`](https://github.com/awslabs/open-resource-broker/commit/5fb10ae8436f2fdac8e381bb8c8989a12782bc25))

- Update remaining scheduler_port imports to application.ports location ([`1447ca0`](https://github.com/awslabs/open-resource-broker/commit/1447ca08c918b849151d7030865e76c4fab5c3d6))

- Update request_machines_handler for scheduler-aware formatting ([`2303ec7`](https://github.com/awslabs/open-resource-broker/commit/2303ec71c6b5203d2f47e1dca60dc3f033aa3fa5))

- Update scheduler port import paths in interface test files ([`d91a5c3`](https://github.com/awslabs/open-resource-broker/commit/d91a5c3d69ceafc06439d5c50d18c5972f11cd01))

- Update sdk programmatic config tests for default config merge behaviour ([`a5ee4b9`](https://github.com/awslabs/open-resource-broker/commit/a5ee4b97033c04c7f4c4532ee66d36c5d99761f5))

- Update test constructors for changed dataclass signatures ([`e210fc5`](https://github.com/awslabs/open-resource-broker/commit/e210fc55aa81386e8133511fa0f4e202eab2d398))

- Update test for removed RequestTimeout.default() ([`f358007`](https://github.com/awslabs/open-resource-broker/commit/f3580073cc4d1745d58ef6d35ce0fea2d357074c))

- Update tests for new template_factory param and get_cleanup_config method ([`714a846`](https://github.com/awslabs/open-resource-broker/commit/714a8460d853f5d5f6a062860d68296f459e96c7))

- Update unit tests for scheduler port refactor ([`6a332c4`](https://github.com/awslabs/open-resource-broker/commit/6a332c456c557cca665978eefd65950b47f25263))

- Use public PathResolutionService in startup_validator ([`2be5ebd`](https://github.com/awslabs/open-resource-broker/commit/2be5ebd3ea7b1406f39e912fe86d178389528860))

- Use runtime path resolution in DI wiring test ([`a754bd2`](https://github.com/awslabs/open-resource-broker/commit/a754bd270d2b0ecafb1faa3f266176494082ce7d))

- Use save/delete instead of add/update/remove in template handlers ([`9215fad`](https://github.com/awslabs/open-resource-broker/commit/9215fad62f06348eb3e09fa855fdbe6ca64a7401))

- Wrap template_id in TemplateId value object in Create/UpdateTemplateHandler ([`31f2ca2`](https://github.com/awslabs/open-resource-broker/commit/31f2ca2b7f965daba54fea281c5ff812c8dd527b))

### Chores

- **ci)(deps**: Bump the github-actions group with 2 updates ([`4525497`](https://github.com/awslabs/open-resource-broker/commit/4525497f8600a2fecd9db1448e2062cab49de160))

- **ci)(deps**: Bump the github-actions group with 2 updates ([`0f9c529`](https://github.com/awslabs/open-resource-broker/commit/0f9c5298e1fd89b226851104e70af71c710edfad))

- **ci)(deps**: Bump the github-actions group with 8 updates ([`38e83a7`](https://github.com/awslabs/open-resource-broker/commit/38e83a760f9954007d05f2ec1f4693ded1ba1612))

- **deps)(deps-dev**: Update mkdocstrings-python requirement ([`3a4974c`](https://github.com/awslabs/open-resource-broker/commit/3a4974c9aa8239bb94863efbd1a51bfdb8e71534))

### Documentation

- Add end-to-end workflow guide and update SDK usage example ([`24be9e0`](https://github.com/awslabs/open-resource-broker/commit/24be9e0a4433d55b7a5fc6b2cabb637643079926))

- Fix config directory path — show all install-type variants ([`760e7c6`](https://github.com/awslabs/open-resource-broker/commit/760e7c60c089e855592e7ec142c995528b743f79))

- Fix factual errors and add config/template CRUD coverage ([`caa3ef5`](https://github.com/awslabs/open-resource-broker/commit/caa3ef57f75ce4ec328172858592c4fccdd25496))

- Fix machines return command syntax in README ([`cac33b0`](https://github.com/awslabs/open-resource-broker/commit/cac33b0bb551fe65a5e01b0133b59c447dd90aa0))

- Fix orb init non-interactive flags — separate AWS-specific from generic ([`34f6925`](https://github.com/awslabs/open-resource-broker/commit/34f6925c42fcda7643840e340985723f72cbe0fa))

- Remove unimplemented config validate/reload commands from end-to-end guide ([`acd5cc3`](https://github.com/awslabs/open-resource-broker/commit/acd5cc30d3d2500ef3b877079b0cc78bf3a5f69d))

### Features

- Add GET /metrics endpoint serving Prometheus text format ([`60a8c72`](https://github.com/awslabs/open-resource-broker/commit/60a8c7227be39db3c8b373be86596b207f548fca))

- Add is_mise_install() predicate and route mise to ~/.orb/config ([`7f4836a`](https://github.com/awslabs/open-resource-broker/commit/7f4836ab384bc66e471420acbce266132f851c4f))

- Add list_requests MCP tool and remove onmoto xfail guards ([`0bb73b4`](https://github.com/awslabs/open-resource-broker/commit/0bb73b4c81ce977a974f8bde27fc2f2fb456cf4b))

- Add ORB_ROOT_DIR env var and unify directory layout ([`f80d214`](https://github.com/awslabs/open-resource-broker/commit/f80d214fbbba88e304b55d1505d8fa454b538234))

- Add ORB_SCRIPTS_DIR env var override to get_scripts_location() ([`aaf9d5b`](https://github.com/awslabs/open-resource-broker/commit/aaf9d5b725c0ae539bd526fa960173091383c7e0))

- Add wait_for_request() and wait_for_return() helpers to SDK ([`3c97868`](https://github.com/awslabs/open-resource-broker/commit/3c978689873b79315c43e0268bd385a9ae5c3c81))

- Emit metrics on provider fallback and circuit breaker transitions ([`57ccee0`](https://github.com/awslabs/open-resource-broker/commit/57ccee04108774a3154ceaec0aef2a1b864a8f05))

- Fire MachineProvisionedEvent per machine after successful provisioning ([`d22a99a`](https://github.com/awslabs/open-resource-broker/commit/d22a99a103f69a1cc9ce04d1cc88ac2749380c17))

- Inject SchedulerPort into REST routers for scheduler-aware response formatting ([`add377e`](https://github.com/awslabs/open-resource-broker/commit/add377ef156d1e1241d5bc028c388841974d6a76))

- Inject SchedulerPort into SDKMethodDiscovery for consistent scheduler-aware SDK responses ([`ceb44a9`](https://github.com/awslabs/open-resource-broker/commit/ceb44a9db6aec373234e09dd0c14b753dd4ac5d0))

- Typed AWS storage config, DIP-compliant logging, storage config migration ([`4b541c5`](https://github.com/awslabs/open-resource-broker/commit/4b541c5a9dc85317166550b2228cadb426029e9f))

- Wire config-driven request ID prefixes into command handlers ([`bddc0d8`](https://github.com/awslabs/open-resource-broker/commit/bddc0d8c672111a6a3b5b0af9483a7818d401cae))

- Wire RequestCompletedEvent to MetricsCollector ([`1433556`](https://github.com/awslabs/open-resource-broker/commit/1433556a9e1209292e364d064f87f43112021f54))

---

**Detailed Changes**: [v1.2.2...v1.3.0](https://github.com/awslabs/open-resource-broker/compare/v1.2.2...v1.3.0)

## v1.2.2 (2026-03-07)

### Bug Fixes

- Use absolute URLs for README logo so it renders on PyPI ([`ec33036`](https://github.com/awslabs/open-resource-broker/commit/ec330363dc7fed870458194980009f98d1dfbdab))

---

**Detailed Changes**: [v1.2.1...v1.2.2](https://github.com/awslabs/open-resource-broker/compare/v1.2.1...v1.2.2)

## v1.2.1 (2026-03-07)

### Bug Fixes

- Resolve release pipeline failures in coverage and container tags ([`70f8925`](https://github.com/awslabs/open-resource-broker/commit/70f8925bbac8884d33878dab433c6df2c7307611))

---

**Detailed Changes**: [v1.2.0...v1.2.1](https://github.com/awslabs/open-resource-broker/compare/v1.2.0...v1.2.1)

## v1.2.0 (2026-03-07)

### Bug Fixes

- Add --profile support and consistent region defaults to admin scripts ([`5551065`](https://github.com/awslabs/open-resource-broker/commit/5551065a5c952098681acd7a2e4eefcb6c3a9574))

- Add -f/--file and -d/--data flags to subcommands via add_global_arguments ([`1d636f7`](https://github.com/awslabs/open-resource-broker/commit/1d636f7e9c2276cdd452427d5dac7926fb2e178e))

- Add ASG and SpotFleet branches to describe_resource_instances ([`57d6aea`](https://github.com/awslabs/open-resource-broker/commit/57d6aeacfbcaa8c1ed835183e4b9f152be355e2f))

- Add AWS client resolver to provider strategy ([`7967406`](https://github.com/awslabs/open-resource-broker/commit/79674066d97f184b12fc1b72a1a3aefd589012f0))

- Add check_health delegation method to AWS strategy ([`a95b5f8`](https://github.com/awslabs/open-resource-broker/commit/a95b5f856cb7a80f8b29a96e2e2cecd417c52aee))

- Add conditional badge generation to prevent failures ([`d5379ff`](https://github.com/awslabs/open-resource-broker/commit/d5379ffe44008a53df4234ed614334c57425a167))

- Add default_grace_period to RequestConfig so return requests respect configured value ([`c4d19d8`](https://github.com/awslabs/open-resource-broker/commit/c4d19d8a477cac0f8dd555cc8d96976610f88b9e))

- Add DNS names and price type fields to machine data ([`b79ed6e`](https://github.com/awslabs/open-resource-broker/commit/b79ed6ecadb035aee872dc06a1672eb97b9929d4))

- Add fleetType to EC2Fleet Instant templates and enable SpotFleet ondemand support ([`65f5851`](https://github.com/awslabs/open-resource-broker/commit/65f58515146f35bf0d4e3f2eccaaaab85a831148))

- Add generic provider registration to eliminate hardcoded AWS checks ([`70c3a11`](https://github.com/awslabs/open-resource-broker/commit/70c3a116b5c72dce5e07506de53f701df3e149ab))

- Add get_handler() to AWSProviderStrategy delegating to handler registry ([`70bbcdf`](https://github.com/awslabs/open-resource-broker/commit/70bbcdf0f778ad4a3c216fe767c2ae82bff5e3e2))

- Add get_resource_prefix to ConfigurationPort, migrate all handlers off service locator ([`0015bc3`](https://github.com/awslabs/open-resource-broker/commit/0015bc319962599d47428c1d83e149a3f5100283))

- Add lazy initialization to domain services to break circular dependencies ([`5001663`](https://github.com/awslabs/open-resource-broker/commit/50016634c3c094fc0c0e7bb2081d59c1c34c539f))

- Add machine JOIN logic to ListRequestsHandler ([`29eb613`](https://github.com/awslabs/open-resource-broker/commit/29eb6139fcc9d4c6e1dcff50540cc07d89444c4d))

- Add machine-specific formatting for show command ([`c113daf`](https://github.com/awslabs/open-resource-broker/commit/c113daf525ed668bf167ee022f1a2f0ab1bc2e80))

- Add MCP tools direct routing ([`3128df9`](https://github.com/awslabs/open-resource-broker/commit/3128df919a2e24cba58c1f8f593f148718570d6b))

- Add missing Any import in AWSHandlerFactory ([`ca5e85b`](https://github.com/awslabs/open-resource-broker/commit/ca5e85b3971f6d9b83f739cf7ba4b4bd05616bdb))

- Add missing app_config property to ConfigurationAdapter ([`f7173a7`](https://github.com/awslabs/open-resource-broker/commit/f7173a7b29b86b10588041f082488eabb078e008))

- Add missing config_manager arg to GetReturnRequestsRESTHandler DI registration ([`30630e0`](https://github.com/awslabs/open-resource-broker/commit/30630e0d3be73286045815a58fe9fc990163a78b))

- Add missing Dict and List imports to request status service ([`f7026c9`](https://github.com/awslabs/open-resource-broker/commit/f7026c90a2cb08e9effdca7e76b7874f52cedf01))

- Add missing field mappings and use machine_types in all handler templates ([`9eff1ac`](https://github.com/awslabs/open-resource-broker/commit/9eff1ac21188ce968e6678c79398fbe65513bc92))

- Add missing Jinja context keys to all three config builders ([`db761cb`](https://github.com/awslabs/open-resource-broker/commit/db761cb9bf7dd10f07818d14a306011186a6e8e6))

- Add missing ListRequestsQueryHandler ([`5ff5f19`](https://github.com/awslabs/open-resource-broker/commit/5ff5f194c68f8b0dc0f266d3f6f98cfe60833745))

- Add missing os import to default scheduler strategy ([`8a40514`](https://github.com/awslabs/open-resource-broker/commit/8a40514405e2d04fb3c79b383a37056f5a15b33d))

- Add missing permissions to package-testing workflow ([`06fc733`](https://github.com/awslabs/open-resource-broker/commit/06fc7337b3c03f48f1dcd29958f5fcf564d0e9e8))

- Add missing provider_name and provider_type to RequestDTO.from_domain ([`66c1770`](https://github.com/awslabs/open-resource-broker/commit/66c177032a9c1089fe982701bad81c402f04c627))

- Add missing system command handlers to CLI execution ([`4c51442`](https://github.com/awslabs/open-resource-broker/commit/4c5144279f2a6b92b38dbd744ca19cba6fa87518))

- Add missing unsupported_features field to ValidationResult construction ([`681a442`](https://github.com/awslabs/open-resource-broker/commit/681a442f7e417411bc3a4b53128e0de51a8792e7))

- Add onaws conftest.py - auto-create logs/ dir and add repo root to sys.path ([`6218820`](https://github.com/awslabs/open-resource-broker/commit/6218820b450751a9e5a7717a711ff8c2fe7b8ac8))

- Add packages read permission to Container Build workflow ([`d373746`](https://github.com/awslabs/open-resource-broker/commit/d3737468b5d6c0ce17c30961ebeb19e3ba4ea4ba))

- Add packages:read to container validation and decouple cleanup from validation ([`74e116c`](https://github.com/awslabs/open-resource-broker/commit/74e116c1ce0e11eb8b477c4eb2e83858ea38542a))

- Add provider fields to HostFactory status response ([`c0825db`](https://github.com/awslabs/open-resource-broker/commit/c0825db51f164824dfb54beabdb321b596417fc3))

- Add provider_override param to DefaultSchedulerStrategy.load_templates_from_path ([`393c40f`](https://github.com/awslabs/open-resource-broker/commit/393c40fa633b18806898aaefb34a08419b2a0f5e))

- Add scheduled container cleanup and fix existing cleanup jobs ([`4f4bf3e`](https://github.com/awslabs/open-resource-broker/commit/4f4bf3ed77bbd306aed25ee26c19d79d287237f9))

- Add singular machine alias for consistency ([`b36b505`](https://github.com/awslabs/open-resource-broker/commit/b36b505d08f1f532de2798ea794cb56193e7961f))

- Add storage show command, clarify --provider flag ([`3645121`](https://github.com/awslabs/open-resource-broker/commit/3645121a082b8880c0d28a1f919e03223d6ff398))

- Add synchronous query execution support ([`7ac4aa6`](https://github.com/awslabs/open-resource-broker/commit/7ac4aa617500f525e6bc4795375288bdeb921213))

- Add vmTypes to SpotFleet templates and restore error response shape for failed requests ([`bc46e88`](https://github.com/awslabs/open-resource-broker/commit/bc46e88e7d2028906ffaf69d54e6a36550ae1de0))

- Address container CVEs and pin trivy-action to working version ([`e50fd8b`](https://github.com/awslabs/open-resource-broker/commit/e50fd8bf03074a557e499f6552c101c1896219b1))

- Align Advanced Metrics workflow with established patterns ([`d401bd9`](https://github.com/awslabs/open-resource-broker/commit/d401bd9fd15d0f87ebd7b0a86ff43b5363a6434b))

- Align config schemas and default_config with actual runtime usage ([`e839619`](https://github.com/awslabs/open-resource-broker/commit/e83961938faf70ec08da5d881901a5d10296ff7a))

- Align default_config.json with Pydantic AppConfig model ([`fdbf013`](https://github.com/awslabs/open-resource-broker/commit/fdbf0132c72eb1278f363fc32fd07432a2571293))

- Align HF parse_request_data return type with default strategy ([`c7b69f2`](https://github.com/awslabs/open-resource-broker/commit/c7b69f28040ea0062aeb267e48db9a6724032926))

- Align requestMachines response with IBM HF spec ([`f8b5060`](https://github.com/awslabs/open-resource-broker/commit/f8b50604ba89a61c783c6f7b26d2aa1b22996f7b))

- Align return request response format with request machines ([`4722042`](https://github.com/awslabs/open-resource-broker/commit/47220429054ed7f696ba5441eb8023ba293e8670))

- Align startup validator with config loader path resolution ([`d9ea31a`](https://github.com/awslabs/open-resource-broker/commit/d9ea31aa13d905625d6881c372b63e1fbd93c660))

- Align tests and command types with CQRS and config env var changes ([`65f085d`](https://github.com/awslabs/open-resource-broker/commit/65f085d30a48673615515779d526044cc25c5440))

- Allow explicit onaws path to bypass aws test skip in pytest ([`e4ae467`](https://github.com/awslabs/open-resource-broker/commit/e4ae467ec448e0287dff9ada2210db9e53f9337e))

- Allow werkzeug compound BSD-3-Clause license in dependency review ([`ff44037`](https://github.com/awslabs/open-resource-broker/commit/ff44037c019bcafb15331aa16351578a0bd86e3a))

- Always check AWS credentials when onaws tests are collected ([`c41d80f`](https://github.com/awslabs/open-resource-broker/commit/c41d80fba346bd57f6926b3b555a302b5b1e4d21))

- AMI cache to work/.cache, config.json to config/ subdir, scripts/ gitignore, fast-fail loops ([`706401b`](https://github.com/awslabs/open-resource-broker/commit/706401b0d79e8e7f83379ede862c51b6efdd2abf))

- Authentication error suppression in orb init ([`d471dba`](https://github.com/awslabs/open-resource-broker/commit/d471dba83868e406076442a986788c0d4369acbf))

- Auto-sync coverage source from .project.yml, convert providers to bullets ([`5f8b585`](https://github.com/awslabs/open-resource-broker/commit/5f8b585e888c65902f6ef2c9672126db33c8aed2))

- AWS handlers to use unified machine_types field ([`f2bff51`](https://github.com/awslabs/open-resource-broker/commit/f2bff51bda4f33107477485ad2e91f99669b65ca))

- Broaden handle_get_request_status return type to include list ([`8664be2`](https://github.com/awslabs/open-resource-broker/commit/8664be23a028200e801f787e8cc18c64be4071a1))

- Bump urllib3 to >=2.6.3 and trivy-action to 0.34.0 ([`330caa3`](https://github.com/awslabs/open-resource-broker/commit/330caa3c63255c2d524eab012a97aa6aed620cec))

- Call format_request_status_response in handle_get_request_status ([`a145a8b`](https://github.com/awslabs/open-resource-broker/commit/a145a8b9136893560ab83923279642b0c1cbffd0))

- Check AWS credentials once at session start, exit early with clear message ([`4313011`](https://github.com/awslabs/open-resource-broker/commit/43130110335398fc38a8e1423b9c036ef994ed99))

- Circular dependencies in provider architecture ([`974c15a`](https://github.com/awslabs/open-resource-broker/commit/974c15a1bfc86361ebb61ddd84b6d36245ee40bc))

- Circular dependency in registry initialization ([`09d0ded`](https://github.com/awslabs/open-resource-broker/commit/09d0ded23dac16474c2f3392c32199860ef01591))

- Circular dependency in scheduler strategies ([`907ff38`](https://github.com/awslabs/open-resource-broker/commit/907ff38b242927c57a6cee51528b860c3f9f3075))

- Clean architecture compliance for describe_resource_instances and machine sync ([`c181c2c`](https://github.com/awslabs/open-resource-broker/commit/c181c2c09e76af00e41ca40ddc797b9689bb2f0d))

- Clean Architecture implementation issues ([`74e1875`](https://github.com/awslabs/open-resource-broker/commit/74e18753429e0e3a4e1471f9d1404cfa6bb25303))

- Clean architecture violations and improve documentation ([`7c493be`](https://github.com/awslabs/open-resource-broker/commit/7c493be1aa0f26cab99c9a50ee96b1b7d49b3ba8))

- CLI routing for scheduler formatting ([`6875058`](https://github.com/awslabs/open-resource-broker/commit/6875058abf54321991da08dad548de90830604c6))

- Complete Clean Architecture Provider Registry refactoring ([`546b130`](https://github.com/awslabs/open-resource-broker/commit/546b130dfef0204ab18e1805d075a3b19e4865fb))

- Complete CLI help text consolidation ([`626fe15`](https://github.com/awslabs/open-resource-broker/commit/626fe1532ed60bc09707622466d57bd9ac8cefcb))

- Complete CQRS/DI compliance across all registries ([`e50aab6`](https://github.com/awslabs/open-resource-broker/commit/e50aab6cb2bb927362536843abba53a3e9050d79))

- Complete DI container cleanup ([`27bd9f8`](https://github.com/awslabs/open-resource-broker/commit/27bd9f87b34badda2d7c38f99931d0e737794813))

- Complete provider override support for get_template_query ([`1adf2f7`](https://github.com/awslabs/open-resource-broker/commit/1adf2f72ff90b7eb51bf5ec4f9f193e2efb28ec1))

- Complete repository serialization clean architecture fix ([`e4fab80`](https://github.com/awslabs/open-resource-broker/commit/e4fab80028e9afb7054366b49ae0cd79c0599aa7))

- Complete return request flow implementation ([`a76467b`](https://github.com/awslabs/open-resource-broker/commit/a76467b438af9b253da00193a6a7658b6439fbe2))

- Complete return request logic with proper resource-based termination ([`35fb424`](https://github.com/awslabs/open-resource-broker/commit/35fb424a6675076dadebb95f6e71a99ece77f1f7))

- Complete service extraction ([`374a5d6`](https://github.com/awslabs/open-resource-broker/commit/374a5d6d7be598cd5039d7fefd9213cb13e9d20d))

- Config_port missing in handler factory + SpotFleet instance TagSpec ([`90fd62c`](https://github.com/awslabs/open-resource-broker/commit/90fd62cd68df524fb0b0dff949ea5b4696cb2e90))

- Configure badge generation with proper gist and secrets ([`c4d6a80`](https://github.com/awslabs/open-resource-broker/commit/c4d6a808a5520460be7976bcf3893bafde777b1e))

- Conftest reads profile/region from config/config.json at session start ([`a7ba277`](https://github.com/awslabs/open-resource-broker/commit/a7ba277a2d34b39cb65c2d08c24251e9070a8aa9))

- Consolidate and standardize CLI help text ([`d493a9c`](https://github.com/awslabs/open-resource-broker/commit/d493a9c0966f49f01264ba03728619dfc4dafdc6))

- Consolidate provider instance registration ([`90efd54`](https://github.com/awslabs/open-resource-broker/commit/90efd54d7ddb3eb05286a6987bb43f5bda047432))

- Consolidate template defaults merging with constructor injection ([`0e2d13b`](https://github.com/awslabs/open-resource-broker/commit/0e2d13bde956acff726971c449617f212d2eaa02))

- Convert domain Template to AWSTemplate before passing to handlers ([`5dabcab`](https://github.com/awslabs/open-resource-broker/commit/5dabcab389c1b32dc412e27b473e49a029e86d21))

- Convert subnetIds to subnetId for HF and exclude nulls in defaults ([`6e78c69`](https://github.com/awslabs/open-resource-broker/commit/6e78c69de15f6509764d304a0932b0b27300ed68))

- Correct ASG filter format for describe_auto_scaling_groups ([`1793f08`](https://github.com/awslabs/open-resource-broker/commit/1793f0816a826c8d1b04335b0b5df814295fa2d6))

- Correct available_strategies property access in health check ([`eb02b3d`](https://github.com/awslabs/open-resource-broker/commit/eb02b3d6bad49abba4b610425c7b4f560346ea44))

- Correct CLI bypass logic and missing import ([`67d0efa`](https://github.com/awslabs/open-resource-broker/commit/67d0efaa2742d48becc96d79f3654375b8758f79))

- Correct config validation timestamp and source detection ([`cc53dfc`](https://github.com/awslabs/open-resource-broker/commit/cc53dfc384c60452cd2bd5d6ffbbf01b40b09fef))

- Correct configuration source detection to show actual files ([`36720d7`](https://github.com/awslabs/open-resource-broker/commit/36720d7d042b79523ccf55815d3e993b9474aebd))

- Correct default scheduler template generation field mapping ([`dc36fd2`](https://github.com/awslabs/open-resource-broker/commit/dc36fd2f6bc4b2624bb64f605ce42466b8f91cd9))

- Correct env var names and remove stale config fields ([`db62190`](https://github.com/awslabs/open-resource-broker/commit/db62190bccf8916a8de9a155b2c91805d52011d2))

- Correct import paths and variant names in package variant CI tests ([`035f000`](https://github.com/awslabs/open-resource-broker/commit/035f0000e33d5f7e5b1342e72105ea59bcc36fc7))

- Correct machine_id access in _get_machines_for_request ([`da3bb98`](https://github.com/awslabs/open-resource-broker/commit/da3bb98ebd9ec17f3e6f289249c49dc9fd747a9e))

- Correct method vs property access in providers ([`3d0a0aa`](https://github.com/awslabs/open-resource-broker/commit/3d0a0aabacf3fea9536d3eea768163f00f2006d1))

- Correct package variant import guard tests in CI matrix ([`0436209`](https://github.com/awslabs/open-resource-broker/commit/043620972a7bd26d5baaa8d4852c2c096a806605))

- Correct provider commands architecture ([`92a2811`](https://github.com/awslabs/open-resource-broker/commit/92a2811fa7790e2471e2156a0130ff17b19195ae))

- Correct provider registry service method signature in machine sync ([`8289592`](https://github.com/awslabs/open-resource-broker/commit/8289592727fcd4dcf5cdb544cf71b13f489ba292))

- Correct provisioning retry loop for async fleet handlers ([`20d468d`](https://github.com/awslabs/open-resource-broker/commit/20d468db70eda476e3f8cfac917527ce289c61ca))

- Correct quickstart.md — remove non-existent methods and false claims ([`efa68d6`](https://github.com/awslabs/open-resource-broker/commit/efa68d67c086f6c47716660c13d4a5732f985e78))

- Correct README config examples and documentation ([`b8c9c3b`](https://github.com/awslabs/open-resource-broker/commit/b8c9c3bd4136c01c8002d92625330f5ec5f37ae0))

- Correct request cache service config path ([`4fe2d9a`](https://github.com/awslabs/open-resource-broker/commit/4fe2d9a00f34a667996997529c417c1ac3a60089))

- Correct request status cache config field name and wire into DI ([`8c401c1`](https://github.com/awslabs/open-resource-broker/commit/8c401c12ca522295c00eae59e413ea1a7f27c21f))

- Correct request status determination for return and acquire requests ([`f6a97d6`](https://github.com/awslabs/open-resource-broker/commit/f6a97d637b17c28fe1b382858a3034e1e75fdfa7))

- Correct return request status and remove AWS internals from DI container ([`c4bfd5f`](https://github.com/awslabs/open-resource-broker/commit/c4bfd5f9647c567638541fcafc1ef48cdf37a17a))

- Correct return request sync and status reporting ([`8b5b68c`](https://github.com/awslabs/open-resource-broker/commit/8b5b68c1d6ec877f3863ef858b23d18a47cb45aa))

- Correct SDK docs, exports, and API consistency issues ([`1afe2dc`](https://github.com/awslabs/open-resource-broker/commit/1afe2dcad590e691f53267bb7f8c329c1fe5e71d))

- Correct service interfaces ([`9b30160`](https://github.com/awslabs/open-resource-broker/commit/9b301609ce0c3d0de807ea655b251911ca6ad945))

- Correct stale mock attribute path in request caching tests ([`a724478`](https://github.com/awslabs/open-resource-broker/commit/a724478e2098678ffdcb447467fa8d3c022bc6f8))

- Correct template loading, scheduler format detection, and machines request routing ([`37e88a8`](https://github.com/awslabs/open-resource-broker/commit/37e88a81a2a1374011916c0fab835e386107ddc0))

- Correct template loading, scheduler format detection, and machines request routing ([`f845760`](https://github.com/awslabs/open-resource-broker/commit/f8457603134258fe71eae3a6e7963229a72b77eb))

- Correct template loading, scheduler format detection, and machines request routing ([`365b9a9`](https://github.com/awslabs/open-resource-broker/commit/365b9a93a3364ab0115c77c66fc6e7e9385de6ff))

- Correct type annotations in onaws test infrastructure ([`d8d5355`](https://github.com/awslabs/open-resource-broker/commit/d8d535516871a6b959800647ed9b74cfd90bb6c5))

- Correct venv config location for symlink venvs ([`5969d4e`](https://github.com/awslabs/open-resource-broker/commit/5969d4eb42d82bb2ca34edd8354ce728c5a64752))

- CQRS routing for commands and queries ([`726ccc5`](https://github.com/awslabs/open-resource-broker/commit/726ccc523cb5e532c3bf9c6db67e4ca04abe858c))

- Credential error reporting and prevent KeyError in init command ([`802de1c`](https://github.com/awslabs/open-resource-broker/commit/802de1c2278f2c769e1148a0dfaed7878d3d463a))

- Decouple bootstrap from concrete ConfigurationManager ([`04562be`](https://github.com/awslabs/open-resource-broker/commit/04562be7ec4dabb2c906b26eb10489bbd280a5aa))

- Delete dead GetRequestHandler methods, fix ASG machine_types spec, fix capacity hint ([`5181477`](https://github.com/awslabs/open-resource-broker/commit/518147760b39163210e6cc8d82112826a691acf7))

- Detect PROJECT_ROOT by walking up to src/run.py instead of hardcoded dirname depth ([`aa0910e`](https://github.com/awslabs/open-resource-broker/commit/aa0910e51ab1d1709ebd341cc179c64544237e73))

- Detect synchronous fleet completion when capacity partially fulfilled ([`152012c`](https://github.com/awslabs/open-resource-broker/commit/152012caf2acce98c32f1da6270a8deb4d76201b))

- DIContainer import issues for Clean Architecture CQRS pattern ([`d722037`](https://github.com/awslabs/open-resource-broker/commit/d7220376a3f82bd4c556abbe4ee2900e2bc7df7c))

- Discover and terminate instant EC2 fleet instances via instance tags ([`c2a42dc`](https://github.com/awslabs/open-resource-broker/commit/c2a42dc0861444dc6899a61669f2b55d0f048fb3))

- Domain field population: move provider_api from metadata to domain field ([`2ae8c09`](https://github.com/awslabs/open-resource-broker/commit/2ae8c09b66b374b63d118664f17dc901f7752804))

- DRY scheduler template paths, logger fallback, reset_container, template format per scheduler ([`bbd518a`](https://github.com/awslabs/open-resource-broker/commit/bbd518a9d10b5156a015dca05a290abe16958ded))

- Eliminate instance_ids duplication and fix machine_ids population ([`13b642e`](https://github.com/awslabs/open-resource-broker/commit/13b642ea57e4716510cf0da7a8e06cb97e77b2e4))

- Eliminate null field pollution in template display ([`dc77de7`](https://github.com/awslabs/open-resource-broker/commit/dc77de74329d2ca78fac9696885c67db24809f97))

- Enable multi-provider AWS client support using existing patterns ([`df8624a`](https://github.com/awslabs/open-resource-broker/commit/df8624abf182055ba315879869c1ab0041ce3d22))

- Ensure AWS credential check runs in xdist workers before tests ([`69eafb2`](https://github.com/awslabs/open-resource-broker/commit/69eafb2b3fcc7de98d9de717a3be9ef4cd4b3670))

- Ensure machine creation sets provider_api and resource_id fields ([`72c9d84`](https://github.com/awslabs/open-resource-broker/commit/72c9d841c31f6288843fbecc006c71aa31318b09))

- Ensure provider registered in templates generate handler ([`c437b28`](https://github.com/awslabs/open-resource-broker/commit/c437b28158d045fef76379b883cb487fc20a99ac))

- Exempt werkzeug from dependency review license check ([`a357538`](https://github.com/awslabs/open-resource-broker/commit/a357538b54cc0fca1019628fd8049b899e9bda7c))

- Expose get_cache_dir via ConfigurationPort and fix AMI resolution error surfacing ([`7484655`](https://github.com/awslabs/open-resource-broker/commit/7484655cf29d6357a1ad44ccd25fc5f9a8151fab))

- Fail fast on credential verification failure ([`5f001bd`](https://github.com/awslabs/open-resource-broker/commit/5f001bd5cb653c588194541bd133e524ddcdd84a))

- Fail fast on terminal request statuses in onaws polling loops ([`e4b238e`](https://github.com/awslabs/open-resource-broker/commit/e4b238e8838bb2dea4e0e8356048ec98a989e6e8))

- Fetch ConfigurationPort from DI container in _get_handler_factory ([`b3df8e1`](https://github.com/awslabs/open-resource-broker/commit/b3df8e1a642bd2ad1203ad2dc6651e8f9b7e5f3c))

- Filter None from machine_ids in RequestDTO ([`b139b12`](https://github.com/awslabs/open-resource-broker/commit/b139b1270ac2710f6839f145b2a427febf0f2d99))

- Filter None values from machine_ids ([`9b5697e`](https://github.com/awslabs/open-resource-broker/commit/9b5697ec376d3013ee4be1e7a31e98d92c99772b))

- Fix all test suite failures - 2094 passing, 0 failures ([`d4301f0`](https://github.com/awslabs/open-resource-broker/commit/d4301f00322a9c8c6eb36f447dccbae7a6bb081a))

- Fix onaws integration test suite for dual-scheduler support ([`9466369`](https://github.com/awslabs/open-resource-broker/commit/946636987f88a7625b95b3f638284901c6e9d7f9))

- Fleet/ASG handler correctness fixes ([`9f34ed0`](https://github.com/awslabs/open-resource-broker/commit/9f34ed044df2956eef5f4622ec0975535f4a6b83))

- Fleet_role now follows same template_defaults injection pattern as ([`a2d6479`](https://github.com/awslabs/open-resource-broker/commit/a2d64794be45ddae5cd1b05350638df06b80c240))

- Format return machines response in HF wire format ([`16cb6f0`](https://github.com/awslabs/open-resource-broker/commit/16cb6f0e165f7284d1b14306d42f0148fbd15f64))

- Generate cleaner templates without null fields ([`dbca8ea`](https://github.com/awslabs/open-resource-broker/commit/dbca8ea7d0571d8b931b2e6fe1410ea8b208ed70))

- Generate request_id before void CQRS command execution ([`f417641`](https://github.com/awslabs/open-resource-broker/commit/f4176412eb7374f28de78741e136d171cba3a499))

- Generate templates programmatically in TemplateProcessor ([`52b73d9`](https://github.com/awslabs/open-resource-broker/commit/52b73d90a2783c4a393e068f97ccf0d3b298d75f))

- Generate templates programmatically in TemplateProcessor ([`d1502f7`](https://github.com/awslabs/open-resource-broker/commit/d1502f79bc6bbb52697f5060feb97d411d6974cf))

- Generate templates programmatically in TemplateProcessor ([`9e473d1`](https://github.com/awslabs/open-resource-broker/commit/9e473d176af525e3caed0a1ca654fa54e7bfc2ee))

- Global --timeout argument conflict ([`f7fc7e9`](https://github.com/awslabs/open-resource-broker/commit/f7fc7e90b39e3635d5605b977fabf79831250182))

- Gracefully handle partial instance data in handlers ([`a70a21e`](https://github.com/awslabs/open-resource-broker/commit/a70a21e95b1e0638f906e433fa81b0f988b93c95))

- Handle None handler registry in capability service ([`d1741f6`](https://github.com/awslabs/open-resource-broker/commit/d1741f6bf2222b41b3da0b9ce1d2fa9b8696e575))

- Handle null provider name in provider health query ([`6f02784`](https://github.com/awslabs/open-resource-broker/commit/6f027844b7af2a272cd2fd18951f12c548d8d2ea))

- Handler discovery cache path resolution ([`88b88c1`](https://github.com/awslabs/open-resource-broker/commit/88b88c1719abdb34d6660fbf01d6ff364b6442ff))

- Harden pre-commit hooks and move slow checks to pre-push ([`fc1cd42`](https://github.com/awslabs/open-resource-broker/commit/fc1cd423ec86c6c201116cebd0eb8215c1d2efcc))

- HostFactory output format - use field mapper for camelCase conversion ([`d3b8a3c`](https://github.com/awslabs/open-resource-broker/commit/d3b8a3c0d54b2940a45ad48832366e9ebaa6d45b))

- HostFactory scheduler transformation for unified machine types ([`a8e2b9f`](https://github.com/awslabs/open-resource-broker/commit/a8e2b9fa5661a61e81dbb52fd0ef8903672e4197))

- Implement all 16 broken CLI commands ([`c697dbc`](https://github.com/awslabs/open-resource-broker/commit/c697dbc93d83d962ca20a12d2de4d86ac9d45d0f))

- Implement bidirectional field mapping and scheduler-specific template generation ([`4b19204`](https://github.com/awslabs/open-resource-broker/commit/4b192041381256261bc4417cbe7d65d6038545fb))

- Implement consistent DTO architecture for templates ([`554f568`](https://github.com/awslabs/open-resource-broker/commit/554f568454d481030a4e99f1edef3082459c5e7e))

- Implement HostFactory-compliant templates list output ([`28151a6`](https://github.com/awslabs/open-resource-broker/commit/28151a6b76d57b585b925889de3cf1b5e81cb42d))

- Implement lazy imports in DI service registration ([`e972f3f`](https://github.com/awslabs/open-resource-broker/commit/e972f3f51321503066790b692c9e5fee09435cda))

- Implement lazy initialization in BaseRegistry to break circular dependency ([`0ffce9d`](https://github.com/awslabs/open-resource-broker/commit/0ffce9da2802a20b9f8122af086ce163513e4bdf))

- Implement multiple ID support for CLI commands ([`09eaae7`](https://github.com/awslabs/open-resource-broker/commit/09eaae7a538e9c5321bc3b885adef206f3ca168c))

- Implement proper config file structure for init command ([`466f148`](https://github.com/awslabs/open-resource-broker/commit/466f1487f7bb61cc93263c2c3b79939cb9188ad0))

- Implement proper infrastructure discovery delegation in ProviderContextAdapter ([`0c5bd08`](https://github.com/awslabs/open-resource-broker/commit/0c5bd08ff3147b5296db4d37eb01a07d43f9e7dd))

- Implement proper machine sync logic in MachineSyncService ([`7ad66d9`](https://github.com/awslabs/open-resource-broker/commit/7ad66d99154b19d57bad828f679ba466f3806489))

- Implement proper provider health checking ([`879722e`](https://github.com/awslabs/open-resource-broker/commit/879722e71e6fe65304ff46206462bdb59769bdc3))

- Import scoping issue for AWS overrides ([`e0946a1`](https://github.com/awslabs/open-resource-broker/commit/e0946a18a70a9e88898684d42a0b4b91f41ced93))

- Improve credential error messages and eliminate duplication ([`61e36a0`](https://github.com/awslabs/open-resource-broker/commit/61e36a07d8a391be5d404d4d3067acd918dbfd21))

- Improve orb init - remove fallback config, fix scripts location ([`1a5a1eb`](https://github.com/awslabs/open-resource-broker/commit/1a5a1ebf72ac46727ff39a7b975342f13a79eba8))

- Improve RequestId handling in query handlers ([`b88f301`](https://github.com/awslabs/open-resource-broker/commit/b88f301383d90b5f25eb051481c5c39988afe522))

- Improve template generation and subnet handling ([`4f435e1`](https://github.com/awslabs/open-resource-broker/commit/4f435e193580f582956167e6da2169a7048562ba))

- Improve type correctness in bus ports and concurrency control ([`1488178`](https://github.com/awslabs/open-resource-broker/commit/148817876fd501781a77a25b074adba9afd741bf))

- Improve venv detection for symlink-based venvs (uv/mise) ([`4d771a7`](https://github.com/awslabs/open-resource-broker/commit/4d771a7254dc01d45a04b1b41fcbf12855fbd977))

- Include providerApi in request status response ([`34a8f98`](https://github.com/awslabs/open-resource-broker/commit/34a8f98dcb3a5e08dc7856d38d1363e2a3cb2595))

- Include run_instances in cleanup config serialization ([`b1ac408`](https://github.com/awslabs/open-resource-broker/commit/b1ac4080f8b98b8f4f92bd85b3d2fd9a2e879deb))

- Incorrect subnet validation in tests when more than 1 subnets are possible ([`8f31bfe`](https://github.com/awslabs/open-resource-broker/commit/8f31bfe4bb9f6a0aebc0d6c4bd58d4a2eedde54c))

- Infrastructure command factory duplicate action parameter ([`102bcc8`](https://github.com/awslabs/open-resource-broker/commit/102bcc8801f489afdfbff9fc1a0d18a96af5ac23))

- Infrastructure commands by routing directly to handlers ([`2e9c291`](https://github.com/awslabs/open-resource-broker/commit/2e9c291898595cf6b6e5aa1a7c630241cd17d573))

- Infrastructure discovery region override ([`cf01124`](https://github.com/awslabs/open-resource-broker/commit/cf011240982f7c9e371d854e3df6542373a95d74))

- Inject template_defaults_service in scheduler registration ([`e90e6f6`](https://github.com/awslabs/open-resource-broker/commit/e90e6f647c8afe13da48fe444058b4bad4c9f32f))

- Injectable decorator typo and Docker test skip condition ([`80827c8`](https://github.com/awslabs/open-resource-broker/commit/80827c8c4ad122b9ca0509151126198ae134c0ce))

- Invoke_provider.sh use src/orb/run.py directly, not -m orb ([`f99389d`](https://github.com/awslabs/open-resource-broker/commit/f99389d268b68c0a23ddbb90fed0db517aaf82a5))

- Invoke_provider.sh — extract only -f <file>, pass everything else verbatim ([`bbc81fb`](https://github.com/awslabs/open-resource-broker/commit/bbc81fb7ae5fccbc0b7552987efebd8188a3a998))

- Keep request IN_PROGRESS while instances still pending/starting ([`d6bb835`](https://github.com/awslabs/open-resource-broker/commit/d6bb835381bdb52c1c5783d829a3d0f88173dd0a))

- Load full default_config.json in orb init ([`7d749ea`](https://github.com/awslabs/open-resource-broker/commit/7d749ead1edbfabd6515963700c271f3491edc8b))

- Machine provisioning DI container issue ([`785b123`](https://github.com/awslabs/open-resource-broker/commit/785b123d242ef5dc285e4afd64aa089724381fa0))

- Machines list scheduler formatting ([`db8b2ae`](https://github.com/awslabs/open-resource-broker/commit/db8b2aee4417ce6c67b20cc6b05c2b2a1355ab8c))

- Machines request missing requested_count ([`7471f23`](https://github.com/awslabs/open-resource-broker/commit/7471f237a4e8b154b8b8f79f26be0e4e16e868ef))

- Machines return finds pending machines correctly ([`8ce5f8f`](https://github.com/awslabs/open-resource-broker/commit/8ce5f8fb2c70f0bb92c23f57561e306237d99c23))

- Machines return validation filters invalid machines instead of blocking all ([`cf97ced`](https://github.com/awslabs/open-resource-broker/commit/cf97cedc54e6980409ebbcaad599ff091c93fa0f))

- Machines status handles dict and object DTOs ([`b4f6d2c`](https://github.com/awslabs/open-resource-broker/commit/b4f6d2c0a475a027ef6888e4747a60d00089fc16))

- Make generic templates the default for generation ([`f5290e0`](https://github.com/awslabs/open-resource-broker/commit/f5290e0bb98397bdf0e1c952a33f07681e436c52))

- Make get_scripts_location() scheduler-strategy-aware ([`e54ea1d`](https://github.com/awslabs/open-resource-broker/commit/e54ea1d03c01c3a4a1b68fa59c2e14e6bd34c412))

- Make GetRequestStatusQueryHandler include machine information ([`cad4bb2`](https://github.com/awslabs/open-resource-broker/commit/cad4bb2675041ca606af28b83e0074f549f77e82))

- Make GetRequestStatusQueryHandler return RequestDTO for CQRS consistency ([`67bc517`](https://github.com/awslabs/open-resource-broker/commit/67bc517363af0c33aea4c32d67b3d962bbdb27f7))

- Make orb init use provided command-line arguments ([`85dcd43`](https://github.com/awslabs/open-resource-broker/commit/85dcd43e17a177512c2a8ac339204babbd382794))

- Make template generation respect CLI scheduler flag ([`b3e44c0`](https://github.com/awslabs/open-resource-broker/commit/b3e44c0f6b4a1832e1e9777ec42aaf46990f199b))

- Map RequestStatus.COMPLETED value 'complete' to HF 'complete' status ([`b379c35`](https://github.com/awslabs/open-resource-broker/commit/b379c35da96279054945c35530f129a5627ba866))

- Match HostFactory output format specification exactly ([`560ed2f`](https://github.com/awslabs/open-resource-broker/commit/560ed2faa0961056ebd415a560fb917456bdcfdb))

- Message bus wiring, remove Azure/GCP references ([`f890cb9`](https://github.com/awslabs/open-resource-broker/commit/f890cb9d677456954139190ed786b88baca67bc7))

- Move --long field filtering from interface layer to scheduler strategy ([`ccab0d4`](https://github.com/awslabs/open-resource-broker/commit/ccab0d468718c48e773fd644d2a5e298835ee87e))

- Move inline domain imports to module level in provider_command_factory ([`eadf7a1`](https://github.com/awslabs/open-resource-broker/commit/eadf7a11f0d3094927358e07821feaf302e5925c))

- Move inline json_utils imports to module level in loader and provider_command_factory ([`e76ce86`](https://github.com/awslabs/open-resource-broker/commit/e76ce862fd052c24f8bddc337569f024c3887e73))

- Move provider selection logic back to registry (infrastructure layer) ([`c8fadc3`](https://github.com/awslabs/open-resource-broker/commit/c8fadc39b1ce4b46f9e90a30eb8e870ac17f4a3e))

- Move ProviderSelectionResult to domain layer for architecture compliance ([`248e7ab`](https://github.com/awslabs/open-resource-broker/commit/248e7abb093647a14938f90342689a0490940384))

- Move scheduler and provider overrides before special case handling ([`5240724`](https://github.com/awslabs/open-resource-broker/commit/5240724f966afe04e4677964035a3e19feb27ed3))

- Onaws test bugs and remove request_id alias from HF router response ([`2b25dee`](https://github.com/awslabs/open-resource-broker/commit/2b25deee8d331a85033bf4940bc36075a42a6446))

- Pagination in ListMachinesHandler ([`406ad50`](https://github.com/awslabs/open-resource-broker/commit/406ad50a15f956747cd3a5c1c66a7b09b368fa85))

- Parse_request_data returns list for status requests, fixing request_id extraction ([`77fc2fc`](https://github.com/awslabs/open-resource-broker/commit/77fc2fc70661d376bd797559ad08d55198a7631f))

- Pass request_type through machine status formatter for return requests ([`da01070`](https://github.com/awslabs/open-resource-broker/commit/da01070c363d1c89e799cf655c9131f1babab4d2))

- Pass through instance_ids from handler to command handler ([`420d900`](https://github.com/awslabs/open-resource-broker/commit/420d900ed668676b3d1b64a807726892d58dd7b9))

- Path_resolver base_dir and handler_discovery cache path ([`7c17e36`](https://github.com/awslabs/open-resource-broker/commit/7c17e367605178d36cbc0ba0c364b256a78d46e1))

- Pin trivy-action to 0.33.1 (0.34.0 references non-existent v0.69.1 binary) ([`728511a`](https://github.com/awslabs/open-resource-broker/commit/728511aa5c61080016ac6698cd6097b32718af7f))

- Populate resource_id and provider_api in RequestDTO.from_domain ([`d180125`](https://github.com/awslabs/open-resource-broker/commit/d180125be0906617d493997d0cf092e4f37a0ac3))

- Preserve explicit storage base_path when scheduler work dir is set ([`61b15c1`](https://github.com/awslabs/open-resource-broker/commit/61b15c1d4bb861c5baceb0ed63218ea748c3cf5c))

- Preserve fleet_type through TemplateDTO to fix SpotFleet Maintain capacity reduction ([`d9ebcf7`](https://github.com/awslabs/open-resource-broker/commit/d9ebcf7088c11416714a11e19d540d35e76ba4de))

- Proper Clean Architecture solution for value object serialization ([`3a88b27`](https://github.com/awslabs/open-resource-broker/commit/3a88b27b1f4c6734a31504677f45540a8daca138))

- Proper CQRS implementation for ListAvailableProvidersHandler ([`b468bb6`](https://github.com/awslabs/open-resource-broker/commit/b468bb66143f29303a829fc03d68a2ae0a52c4d4))

- Provider capability service uses actual configuration ([`840f024`](https://github.com/awslabs/open-resource-broker/commit/840f0248d6fdc6a7d8467021af7c27a7af01e2d7))

- Provider command routing for singular form ([`1a1c628`](https://github.com/awslabs/open-resource-broker/commit/1a1c628858be3b402d9b6733f79949df0aef2bb0))

- Provider override for template defaults ([`e6896c1`](https://github.com/awslabs/open-resource-broker/commit/e6896c17d08f7f0dbd8e810c388fbba94c0a3057))

- Provider registry dependencies and handler registry pattern compliance ([`5cebc01`](https://github.com/awslabs/open-resource-broker/commit/5cebc01cd5b576cfd550f672d999d1df32db6a0f))

- Provider registry validation errors ([`4c4439c`](https://github.com/awslabs/open-resource-broker/commit/4c4439c746d79c57306ee7fd49151f29ee23e353))

- Provider selection and multi-provider return requests ([`e30ca2c`](https://github.com/awslabs/open-resource-broker/commit/e30ca2c2ad55f64da90fcc62f651f6db69df1a00))

- Provider strategy resolution in ProviderRegistryService ([`ec046ef`](https://github.com/awslabs/open-resource-broker/commit/ec046eff1e5a026ff48c27d6e6b4b80bc6d85ea7))

- ProviderRegistry configuration access ([`e438c04`](https://github.com/awslabs/open-resource-broker/commit/e438c041c6325b327cc3b26bce434a7acef92435))

- Read provider_data from correct location and make AlreadyExists non-retryable ([`e59747e`](https://github.com/awslabs/open-resource-broker/commit/e59747e37703a4b363cf2a7cf87ab0e1c5ea7d89))

- Refine Advanced Metrics test selection to avoid dependency issues ([`2ba0f41`](https://github.com/awslabs/open-resource-broker/commit/2ba0f41a19379cf822fc1b4d966c0cdb7ac5f358))

- Register CacheServicePort in DI container via InMemoryCacheService ([`1088eda`](https://github.com/awslabs/open-resource-broker/commit/1088eda89ef591b811b42aa95c5853f29ee156f2))

- Register ListMachinesQuery handler ([`62e796f`](https://github.com/awslabs/open-resource-broker/commit/62e796f8175a65cea0ab8fefd82660553fc0b01d))

- Register providers in lazy loading mode ([`a0cff3a`](https://github.com/awslabs/open-resource-broker/commit/a0cff3a68267f2ca27ac43ec1fa441b0806bc311))

- Register storage types before DI container initialization ([`ed532f3`](https://github.com/awslabs/open-resource-broker/commit/ed532f365db6a1239d6c5c2bb08b380331d92fbd))

- Registry dependency initialization circular dependency ([`dd56fe4`](https://github.com/awslabs/open-resource-broker/commit/dd56fe498c3c979c1d8ae41708d1295d6d691081))

- Registry error handling and remove hardcoded scheduler types ([`4348402`](https://github.com/awslabs/open-resource-broker/commit/4348402c0d64679e1f2a2bb4f7c1ee0822812729))

- Registry pattern standardization ([`b67ee0f`](https://github.com/awslabs/open-resource-broker/commit/b67ee0fb2bfc1d9ca57992d3014791fd74f215df))

- Relax run.py line count assertion and remove stale config path ([`862683c`](https://github.com/awslabs/open-resource-broker/commit/862683c457f29a3769b2f9b53a7e1a08c5b99f0c))

- Remaining common CLI arguments implementation ([`35fb14c`](https://github.com/awslabs/open-resource-broker/commit/35fb14c36b82d5c5abd57184281a453439dc132e))

- Remove --wait from CLI reference — flag exists but is not implemented ([`6d9b69f`](https://github.com/awslabs/open-resource-broker/commit/6d9b69f4b1bb03bc06af2752bab07c87e18a48fd))

- Remove 18 dead test files and fix stale import paths ([`ebc4aac`](https://github.com/awslabs/open-resource-broker/commit/ebc4aac70233cab47b217760e5218e7511c521f4))

- Remove 4 more dead test files and fix ruff import ordering ([`83a0a1b`](https://github.com/awslabs/open-resource-broker/commit/83a0a1be72dffa75fafbd72939855d7ab8d9c7e2))

- Remove all HF_* variables from outside HostFactory scheduler ([`6dc69f6`](https://github.com/awslabs/open-resource-broker/commit/6dc69f67b5efa2517879c4478061013b1930bb66))

- Remove all remaining CQRS violations from query handlers ([`4bac1dd`](https://github.com/awslabs/open-resource-broker/commit/4bac1dda401f2544fca73fa43c4d61c1358e46c6))

- Remove all service locator patterns ([`5d41c55`](https://github.com/awslabs/open-resource-broker/commit/5d41c5582351cdfe26a37e2a6d173e1a43d1d936))

- Remove automatic status query from machine request handler ([`74ff1ff`](https://github.com/awslabs/open-resource-broker/commit/74ff1ff93d8febe8174859978edb15884ba0598e))

- Remove AWS-specific fleet type from application layer status logic ([`7534038`](https://github.com/awslabs/open-resource-broker/commit/7534038ddeb2268049250858941137ef082e84e2))

- Remove botocore layer violation and fix pre-existing test failures ([`f8c2792`](https://github.com/awslabs/open-resource-broker/commit/f8c279274a9bc62874be96303d33fd0935bf85ff))

- Remove dead create_launch_template method with hardcoded naming ([`0fe9bf1`](https://github.com/awslabs/open-resource-broker/commit/0fe9bf1f72c2af6647bdf6c8bf6639bcfb0a7516))

- Remove duplicate method definitions in BaseRegistry ([`e916050`](https://github.com/awslabs/open-resource-broker/commit/e916050c86db87d25f68f3cfd1b7c2c6d255fe68))

- Remove duplicate strategy cache causing reuse failure ([`f23aec6`](https://github.com/awslabs/open-resource-broker/commit/f23aec6ee04b50db49b89ac7280db47636388985))

- Remove emojis from package-testing workflow ([`683ffc1`](https://github.com/awslabs/open-resource-broker/commit/683ffc1de4f105f8ee9b3f41b754a5e408ebb0d0))

- Remove hardcoded schedulers and providers from init command ([`b264827`](https://github.com/awslabs/open-resource-broker/commit/b26482742e7f883ad7bd73b85ce3b121e91916e1))

- Remove incorrect await from infrastructure discovery ([`43a082f`](https://github.com/awslabs/open-resource-broker/commit/43a082f988cec3788f325207c152e02acd98f7a6))

- Remove incorrect await from infrastructure validate command ([`c3c3ceb`](https://github.com/awslabs/open-resource-broker/commit/c3c3ceba67370a951e7abcc33b531b76a7d9969b))

- Remove infrastructure dependency from domain enum _missing_ methods ([`c6d85b5`](https://github.com/awslabs/open-resource-broker/commit/c6d85b5a57ae690a5c2911aa65c28e34b3dfb0ee))

- Remove internal auth reference from credential check docstring ([`8b580a0`](https://github.com/awslabs/open-resource-broker/commit/8b580a0689d874e2626d9c16ae5fd41f9d11b61b))

- Remove invalid instance ResourceType from SpotFleet TagSpecifications ([`83cfb7a`](https://github.com/awslabs/open-resource-broker/commit/83cfb7ac0e035f797aa6b310d2b022b22daee2d2))

- Remove ManagedBy system tag from example templates ([`987824d`](https://github.com/awslabs/open-resource-broker/commit/987824d381a96c6462c1ecdff6cdb286ed0d5976))

- Remove manual idempotency checks, rely on BaseRegistry ([`2a4bf90`](https://github.com/awslabs/open-resource-broker/commit/2a4bf90db72498f627fd19005c47b1bd9c526c43))

- Remove missing nav entry and fix broken relative link in quick start ([`da2b77c`](https://github.com/awslabs/open-resource-broker/commit/da2b77cf2f16a40b4b3f66618bc5f05d63c822d7))

- Remove obsolete CachingAMIResolver and TemplateResolverPort registrations ([`8a0c77d`](https://github.com/awslabs/open-resource-broker/commit/8a0c77d71cf382c43a34c580ae90c37a4041b351))

- Remove redundant json import causing UnboundLocalError ([`6fd8e57`](https://github.com/awslabs/open-resource-broker/commit/6fd8e5705cbecbc9b541182db855b90864e78b7d))

- Remove scheduler-specific envelope unwrapping from CLI handler ([`043c4f6`](https://github.com/awslabs/open-resource-broker/commit/043c4f688a7ba930b304ab9a4a32c01eef7186de))

- Remove scheduler-specific envelope unwrapping from CLI handler ([`9db1a84`](https://github.com/awslabs/open-resource-broker/commit/9db1a84a1eb7f75c8920348e97c8a9f0f2257ee0))

- Remove service-locator from domain enums and align config schemas ([`0318d5f`](https://github.com/awslabs/open-resource-broker/commit/0318d5f39cb88101aec61d86fd3dc05b02b6d67c))

- Remove spurious fleet_type defaulting to instant in template adapter ([`1ba08ce`](https://github.com/awslabs/open-resource-broker/commit/1ba08ce1c00a84e273633d1d0e5b2bec1626460e))

- Remove void CQRS return value usage in templates router ([`f6a3cda`](https://github.com/awslabs/open-resource-broker/commit/f6a3cdace54a62607efe42eb50f3aa9f2b4a54d5))

- Remove wrong provider_api fallback and fix handler capabilities source ([`3a4842b`](https://github.com/awslabs/open-resource-broker/commit/3a4842b90625af9e901c041ad0cfc57d13cc5dbf))

- Remove wrong provider_api_map from resolve_template_id ([`a447dd1`](https://github.com/awslabs/open-resource-broker/commit/a447dd1327a4dcc64ef14c7f59fbdee6c11042b1))

- Rename force cancel helper and improve wording ([`e0a806d`](https://github.com/awslabs/open-resource-broker/commit/e0a806dd90850cf48e5dbd2316116633035d71e2))

- Rename InstanceId to MachineId for consistency ([`39935f3`](https://github.com/awslabs/open-resource-broker/commit/39935f34f34070d4bb63ffd6a506ab8bf177e915))

- Repair 7 test files with stale class names, imports, and dead code ([`f9f836f`](https://github.com/awslabs/open-resource-broker/commit/f9f836fdc78cf0a2ebcf5298174955f998e7c7db))

- Replace get_app_config() dict method with typed access ([`290f03f`](https://github.com/awslabs/open-resource-broker/commit/290f03f52cb634e3069d171edb3cef9e95f31000))

- Replace pytest.exit with pytest.skip in AWS credential check ([`3f1becf`](https://github.com/awslabs/open-resource-broker/commit/3f1becf9bf55219484bc697d7b55ffa33b831eea))

- Replace template_dto.configuration with model_dump() in GetTemplateHandler ([`676d028`](https://github.com/awslabs/open-resource-broker/commit/676d028954fa1f8bfccda12186d3d175915afae5))

- Replace TemplateDTOPort with Any in BulkTemplateResponse ([`0ed34eb`](https://github.com/awslabs/open-resource-broker/commit/0ed34ebe8878e35a117a9138b8e665fbc10517a7))

- Repository DI wiring, docs cleanup, gitignore ([`c8baae0`](https://github.com/awslabs/open-resource-broker/commit/c8baae09f3a4f771d580d8b90dd92cb522be1ef4))

- Request show routing returns GetRequestQuery for single request ([`3927661`](https://github.com/awslabs/open-resource-broker/commit/3927661db166d5310f3c57579132ee1d6952aa33))

- Requests list --limit parameter ([`e5b0aa7`](https://github.com/awslabs/open-resource-broker/commit/e5b0aa778c9e46d4093f2ecaab9d7cb3f587c4c6))

- Requests show --all helpful error ([`4cd4be5`](https://github.com/awslabs/open-resource-broker/commit/4cd4be5359edfa571feb8b7637112d74f0514b0c))

- Requests status --all syncs and shows all requests ([`7119666`](https://github.com/awslabs/open-resource-broker/commit/71196669d2079684173138aa366c77daee6a7ba7))

- Resolve 'argument of type method is not iterable' error ([`fca35f4`](https://github.com/awslabs/open-resource-broker/commit/fca35f45fb3d6f653264fa58b207773b9e52cc68))

- Resolve --all flag routing issues ([`fc354f6`](https://github.com/awslabs/open-resource-broker/commit/fc354f66f11fb0737ff644e142aa06952a03b0a8))

- Resolve 10 security, test, and quality issues from PR review ([`7dc4f5e`](https://github.com/awslabs/open-resource-broker/commit/7dc4f5e87ff3303bdbbf5e7ab41766035c3a2590))

- Resolve 3 P0 security vulnerabilities in auth layer ([`ee6d1de`](https://github.com/awslabs/open-resource-broker/commit/ee6d1debd6d74a47359e1e1551e8d5f1434e335d))

- Resolve 3 pre-existing API handler bugs ([`b5c5018`](https://github.com/awslabs/open-resource-broker/commit/b5c50188b39838864a4a5c0b51ceca7bb3f55936))

- Resolve 4 API consistency bugs across REST and CLI interfaces ([`35eaafe`](https://github.com/awslabs/open-resource-broker/commit/35eaafecdba2159f7138a9fe6bf038f4d980d3a0))

- Resolve 4 integration test failure root causes ([`731f004`](https://github.com/awslabs/open-resource-broker/commit/731f004ecb140968abfe67be2cba1bcd9333877f))

- Resolve 5 integration test failure groups ([`7941e5d`](https://github.com/awslabs/open-resource-broker/commit/7941e5d11139423ecbec7ae7e7bb47303753ca7e))

- Resolve 6 onaws integration test failure groups ([`44532a3`](https://github.com/awslabs/open-resource-broker/commit/44532a3e9159e4f90ea220f7771271fcbcfbdd25))

- Resolve 6 test failure groups across scheduler, provider, and API layers ([`fecda8c`](https://github.com/awslabs/open-resource-broker/commit/fecda8c804246abbc5d53c63d534c89bd2a2f191))

- Resolve 7 merge-readiness issues from PR review ([`2dc364b`](https://github.com/awslabs/open-resource-broker/commit/2dc364bd6b04443cdabebf6f26b3a9a5a38bad03))

- Resolve 7 onaws integration test failure groups ([`b96f287`](https://github.com/awslabs/open-resource-broker/commit/b96f287a158038e4473d8dbf63e8a9ff1e2a57fb))

- Resolve 7 pre-existing test failures across handler and validation tests ([`d035159`](https://github.com/awslabs/open-resource-broker/commit/d035159fb8c8b55fd072830cf5b4580c6541bc3e))

- Resolve all 24 Pyright warnings - 0 errors, 0 warnings ([`5617fa1`](https://github.com/awslabs/open-resource-broker/commit/5617fa19e06e75a5504d85745f2f6fb01d30cfc0))

- Resolve all CI failures - ruff, bandit, semgrep, and security findings ([`2950132`](https://github.com/awslabs/open-resource-broker/commit/29501328f96b883b60bc6e2c93d7de2181ab736e))

- Resolve all PR #132 workflow failures ([`aa182a2`](https://github.com/awslabs/open-resource-broker/commit/aa182a24d277542612f45a20b0e3b12b6796211d))

- Resolve all pyright basic mode type errors across codebase ([`0fabe72`](https://github.com/awslabs/open-resource-broker/commit/0fabe720cdacb148d605052947d7d18b05bbcdb1))

- Resolve all Pyright type errors across codebase ([`abfc031`](https://github.com/awslabs/open-resource-broker/commit/abfc031036bb0d01fd9b8f870a1f5a243f21e98a))

- Resolve all ruff import sorting issues using uv run ([`670cd0f`](https://github.com/awslabs/open-resource-broker/commit/670cd0fafd188cda9ddf57f5a000cf9feda738c2))

- Resolve AMI resolution pipeline ([`b8a3a7f`](https://github.com/awslabs/open-resource-broker/commit/b8a3a7fbaa16a2926bac6fe7ec705900bbff637f))

- Resolve bandit security issues ([`c2df870`](https://github.com/awslabs/open-resource-broker/commit/c2df87055ac1a891a117b5f3ecbbdfae61ca02f9))

- Resolve CI failures - ruff formatting, import guards, and bandit issues ([`0dcb64b`](https://github.com/awslabs/open-resource-broker/commit/0dcb64b2fedd790c2a3c0f66bb36246c003597c0))

- Resolve CI quality and security scan failures in PR #132 ([`a6f05b4`](https://github.com/awslabs/open-resource-broker/commit/a6f05b418c198bc7fa1d07d85ef23defbaf145c9))

- Resolve circular dependency in MachineSyncService and double service registration ([`31b0e5f`](https://github.com/awslabs/open-resource-broker/commit/31b0e5f252964013610b94a33eaea2c6a0209266))

- Resolve ConfigurationPort at handler construction time and register TemplateExampleGeneratorPort ([`a67e8a4`](https://github.com/awslabs/open-resource-broker/commit/a67e8a45f60c00c4a9041de9e2085dced338726e))

- Resolve CQRS handler registration in lazy loading mode ([`9012b0b`](https://github.com/awslabs/open-resource-broker/commit/9012b0b89ea936d049ad1557443f8b3a0eb7566e))

- Resolve CQRS violation in GetRequestHandler ([`6092dc8`](https://github.com/awslabs/open-resource-broker/commit/6092dc85d3e3e89fa84948d9c803751b10155160))

- Resolve critical linting errors (undefined names, deprecated patterns) ([`eca4421`](https://github.com/awslabs/open-resource-broker/commit/eca44215ebca4145097979e2f88e1395b3613b28))

- Resolve critical PR blocking issues ([`8bd16a4`](https://github.com/awslabs/open-resource-broker/commit/8bd16a4c5cbfa53a4157fed1a3a27f9364c15c45))

- Resolve critical test failures ([`36a2310`](https://github.com/awslabs/open-resource-broker/commit/36a2310c67425e299e1a8d2d78804fa04052331c))

- Resolve DI circular dependency and scheduler strategy issues ([`f1d2a6b`](https://github.com/awslabs/open-resource-broker/commit/f1d2a6bf9bb70b9c91ba3d555e84cf6076c4d6c2))

- Resolve DI container import issues in GetRequestHandler ([`eff13a3`](https://github.com/awslabs/open-resource-broker/commit/eff13a3d8608482e0795e5d0915e4bab063d3fea))

- Resolve DI registration issues and restore core functionality ([`34f703d`](https://github.com/awslabs/open-resource-broker/commit/34f703dba9fb8bf8281f20b7857b6850ab4a6cda))

- Resolve enum handling issues in request repository ([`2d63f12`](https://github.com/awslabs/open-resource-broker/commit/2d63f126bd5a3e55a44160962419d1ff93367dc1))

- Resolve false success response and architectural violations ([`ff2699d`](https://github.com/awslabs/open-resource-broker/commit/ff2699d531dd5347d54e5d93b24f212581166c00))

- Resolve final QA issues - return operations and template CRUD ([`4cc2ca4`](https://github.com/awslabs/open-resource-broker/commit/4cc2ca43ca3c92ffd85fc76b585ad5ade52346e4))

- Resolve five regressions in template loading, HF protocol, and SpotFleet provisioning ([`3c65f81`](https://github.com/awslabs/open-resource-broker/commit/3c65f81a01a79abec761ddf25335a01c82dcb87e))

- Resolve fleet_role null and allocation_strategy_on_demand coercion in SpotFleet ([`49a3659`](https://github.com/awslabs/open-resource-broker/commit/49a3659fca1c611da905d211e13cb81ab00cd6f4))

- Resolve four critical SDK bugs blocking programmatic usage ([`f06c1ac`](https://github.com/awslabs/open-resource-broker/commit/f06c1ac05c96ad406fb267f84dd14ac870530b20))

- Resolve image_id unknown issue and template validation warnings ([`308bf01`](https://github.com/awslabs/open-resource-broker/commit/308bf013f522628a0de5789dccc886a892aa2f5f))

- Resolve import and type annotation issues ([`5ddf38b`](https://github.com/awslabs/open-resource-broker/commit/5ddf38b521f04da5a8f8ca9b0a0d0a4c92bcf8f0))

- Resolve import conflicts and duplicate handlers ([`15c3f4c`](https://github.com/awslabs/open-resource-broker/commit/15c3f4c4228177ae82e36e44dca910dc55ff37bc))

- Resolve layer violations, remove dead code and test-mode production behaviour ([`1494dec`](https://github.com/awslabs/open-resource-broker/commit/1494dec61abd3d51324a00930dd0cbf7fac8dbfc))

- Resolve main branch workflow failures ([`b15187a`](https://github.com/awslabs/open-resource-broker/commit/b15187a06cd9e2af6b00193959d792ae4292addf))

- Resolve main branch workflow failures after merge ([`950c6e3`](https://github.com/awslabs/open-resource-broker/commit/950c6e35f5ead26b9a3e933e02c37a5013acf6e1))

- Resolve merge conflicts in factory, CLI, DI services, and template adapter ([`6f92bec`](https://github.com/awslabs/open-resource-broker/commit/6f92becf7345fa182cb25faf4bbac6cb0e7c2aff))

- Resolve mypy double-discovery of src-layout packages ([`4b08191`](https://github.com/awslabs/open-resource-broker/commit/4b081915afe097dcee6fc7aab4f1c00549aa198e))

- Resolve mypy duplicate module error in src layout ([`add7a39`](https://github.com/awslabs/open-resource-broker/commit/add7a394a446486bc7a2acad2f74c88052a3146b))

- Resolve onaws integration test failures across 5 failure groups ([`a2d6479`](https://github.com/awslabs/open-resource-broker/commit/a2d64794be45ddae5cd1b05350638df06b80c240))

- Resolve onaws test failures across default and hostfactory schedulers ([`d36d626`](https://github.com/awslabs/open-resource-broker/commit/d36d6267047e2ecc87dd1660ee3b1e0df39c6613))

- Resolve provider commands issues ([`cd66adc`](https://github.com/awslabs/open-resource-broker/commit/cd66adca2d318ae0dd4c63ad06ace91ac4b92f28))

- Resolve provider registry dependency violations ([`01327ec`](https://github.com/awslabs/open-resource-broker/commit/01327ecff6daf8d6264cc98d43e050624666ab14))

- Resolve Pyright type errors from CQRS migration and pagination ([`d72ff56`](https://github.com/awslabs/open-resource-broker/commit/d72ff56c0fbd8191ec6bdf0007671ad6b6e91826))

- Resolve pyright/pydantic config conflict and alias false positives ([`ed14b70`](https://github.com/awslabs/open-resource-broker/commit/ed14b702c31358187bb2cfd1dc6afa72b1a0da3d))

- Resolve quality gate false positives and enable pyright basic mode ([`f64dab9`](https://github.com/awslabs/open-resource-broker/commit/f64dab9634c919874dbb371b328fb683ddd0750e))

- Resolve remaining ruff issues ([`9656d90`](https://github.com/awslabs/open-resource-broker/commit/9656d9039dca8f521d46f410dd8f3a4d84cc586b))

- Resolve RequestId serialization issue in repository ([`c9c7266`](https://github.com/awslabs/open-resource-broker/commit/c9c726613a860786361cb9171200d814d73e9afc))

- Resolve ruff formatting and linting issues ([`4947dda`](https://github.com/awslabs/open-resource-broker/commit/4947dda64c75fb31c1032f17b247aed396ebb475))

- Resolve ruff violations across src — remove stale noqa directives, unused imports, and naming issues ([`cd937d7`](https://github.com/awslabs/open-resource-broker/commit/cd937d78d435c91e98d056ce0db9ec3ef97edac5))

- Resolve ruff violations introduced by recent changes ([`2f09bd6`](https://github.com/awslabs/open-resource-broker/commit/2f09bd6f6f609fa1bf3dc8ef649b2e623767e261))

- Resolve SSM AMI paths to real AMI IDs before provisioning ([`1548a42`](https://github.com/awslabs/open-resource-broker/commit/1548a429d5bf272fb3abd6718ad20f99d96e2b17))

- Resolve status query and return request machine tracking issues ([`87616a0`](https://github.com/awslabs/open-resource-broker/commit/87616a0d79a6a20f10a221001e236a577374d88d))

- Resolve template loading synchronization issues ([`d544c12`](https://github.com/awslabs/open-resource-broker/commit/d544c126323800817a4778ac68c3c7b34bd161f8))

- Resolve template validation and request cancel issues ([`bc7c668`](https://github.com/awslabs/open-resource-broker/commit/bc7c6682cb35ba066c79c467558b17f281911f18))

- Resolve three regression groups and fix ASG early return ([`0327648`](https://github.com/awslabs/open-resource-broker/commit/03276485bbf76f087be6fb116dc83cd3454a335f))

- Resolve three regressions in provisioning and status query paths ([`a5e4fdf`](https://github.com/awslabs/open-resource-broker/commit/a5e4fdf2b02a19cee89108ddba474c275e6520fb))

- Resolve three regressions in provisioning and status query paths ([`1625e36`](https://github.com/awslabs/open-resource-broker/commit/1625e360844f43b181a9c0bd35d87af5be005864))

- Resolve type and import errors ([`8608798`](https://github.com/awslabs/open-resource-broker/commit/8608798943f6db4642748e2b9078ac548ffe3c11))

- Resolve type errors from storage events migration ([`5a33906`](https://github.com/awslabs/open-resource-broker/commit/5a339068e7d8bab8ffed0eb97288833f8248ae5c))

- Resolve TYPE_CHECKING and LoggingPort import inconsistencies ([`29801a4`](https://github.com/awslabs/open-resource-broker/commit/29801a412ff4d1fae64338109dedbdf0f812d7fe))

- Resolve workflow and documentation issues ([`d5bf2bf`](https://github.com/awslabs/open-resource-broker/commit/d5bf2bf45a05f6ed821c500787c0005465f2f2eb))

- Resolve workflow validation issues ([`ba0e267`](https://github.com/awslabs/open-resource-broker/commit/ba0e2676a45483684503082a62a5ec2f5a7d6d58))

- Response formatter receives formatted json instead of DTO ([`e5b0044`](https://github.com/awslabs/open-resource-broker/commit/e5b00449b904fef4ce4d267f0b9595535cf4e6dc))

- Restore ASG metadata logic in SyncRequestCommand handler ([`3826c89`](https://github.com/awslabs/open-resource-broker/commit/3826c89435b1bb70e20a9609f5f2a5b2a9ee6572))

- Restore aws_templates.json with all 20 hostfactory-format templates ([`f090972`](https://github.com/awslabs/open-resource-broker/commit/f090972b3c19b13409603c2d3c0034775dc0acdc))

- Restore CQRS pattern and correct scheduler strategy format ([`764bf79`](https://github.com/awslabs/open-resource-broker/commit/764bf79229af07f14616f91ceac5a51c32ac9f33))

- Restore cross-scheduler template loading via registry delegation ([`722fe8d`](https://github.com/awslabs/open-resource-broker/commit/722fe8d4774a7394e7eff6731d24b228cb98d622))

- Restore deleted dev-tools scripts and guard AWS credential check ([`94cac6a`](https://github.com/awslabs/open-resource-broker/commit/94cac6a617456da870feb551e315c56bcd0e762d))

- Restore handler-based instance discovery and remove double-conversion ([`90a41e1`](https://github.com/awslabs/open-resource-broker/commit/90a41e190af43a7bea7674ac0b7aafb436fa4295))

- Restore help display for resources without actions with fast performance and clean code ([`68d0faf`](https://github.com/awslabs/open-resource-broker/commit/68d0faf8b8ba0729dadc5b099ec6c407a936e810))

- Restore live machine status sync in GetRequestHandler and ListActiveRequestsHandler ([`d35efd2`](https://github.com/awslabs/open-resource-broker/commit/d35efd2f5ac086970311b66015592c0daa6d570e))

- Restore malformed JSON repair in hfmock raw_decode extraction ([`aec3e4c`](https://github.com/awslabs/open-resource-broker/commit/aec3e4c816ec7612ec7e4bd880d75d226be47674))

- Restore missing _is_ami_resolution_enabled method ([`9c5dd58`](https://github.com/awslabs/open-resource-broker/commit/9c5dd58888c785f87c8ee898c573799a0986fac2))

- Restore missing config file write logic in init command ([`a44314c`](https://github.com/awslabs/open-resource-broker/commit/a44314cbffcf61fcd7933a2e7460e455f4638ef0))

- Restore persistent AMI cache with registry-based resolver ([`a5d93c7`](https://github.com/awslabs/open-resource-broker/commit/a5d93c7520652b058245e6da49935c3fd8a8b092))

- Restore proper field mapper with copy_unmapped support ([`4285668`](https://github.com/awslabs/open-resource-broker/commit/42856685c9c6df4d51403cafa42a80ceb7cb78bb))

- Restore proper two-step machine sync process ([`1bfd4c0`](https://github.com/awslabs/open-resource-broker/commit/1bfd4c026f819aa494cd263ff39b31bb9f8b3436))

- Restore ProviderSelectionService with 5-strategy hierarchy ([`cde71de`](https://github.com/awslabs/open-resource-broker/commit/cde71de3e2901aaf2ca967f6537d487f1d6d8b06))

- Restore request object return from handler ([`5c16b1d`](https://github.com/awslabs/open-resource-broker/commit/5c16b1d06fcc395a4378758e396c602612c72070))

- Restore request status detailed formatting ([`62634be`](https://github.com/awslabs/open-resource-broker/commit/62634becab21f7220ab8880836da5cfb4a02fce3))

- Restore retry wrappers, fleet role resolution, and release_hosts signature ([`2ed97c8`](https://github.com/awslabs/open-resource-broker/commit/2ed97c891b830e9356d9c48d52c87a0c8dae065b))

- Restore venv precedence and bidirectional field mapping ([`79496ba`](https://github.com/awslabs/open-resource-broker/commit/79496ba9330f0e54363821732b2a98ed173466bb))

- Restrict EC2Fleet instance tagging to instant fleets only and clean up example tags ([`0e40d19`](https://github.com/awslabs/open-resource-broker/commit/0e40d1942b0fce55366c2623995cee3d4bd3f192))

- Return full template config instead of hardcoded fields ([`7b9bd63`](https://github.com/awslabs/open-resource-broker/commit/7b9bd631e4a4bde5293e370917e0aba2e53d1000))

- Return request machine association and response format ([`8ce3114`](https://github.com/awslabs/open-resource-broker/commit/8ce3114b3918bfd1026587c7120750e66053a946))

- Return request status transitions to complete when instances terminate ([`656f81a`](https://github.com/awslabs/open-resource-broker/commit/656f81a61d6e6fca5d6f2b88da160604809dd4da))

- Return request validation, status messages, and result mapping ([`566ba4f`](https://github.com/awslabs/open-resource-broker/commit/566ba4f9b6aa20a033a952f95c3080cd538d1dd9))

- Route templates/requests create/update/delete/cancel/return through dedicated handlers ([`562b7db`](https://github.com/awslabs/open-resource-broker/commit/562b7db585095f5d0137ed90b1ff499911f8add0))

- Route unknown flags to command_args in invoke_provider.sh ([`683f97e`](https://github.com/awslabs/open-resource-broker/commit/683f97ec8d18b59da0640067da6401938a6dfee1))

- Ruff format and lint issues ([`2c2d931`](https://github.com/awslabs/open-resource-broker/commit/2c2d931e9fcd65a09abbbc905e0fefa417abc496))

- Run AWS resource cleanup before config teardown in onaws fixtures ([`4844ca6`](https://github.com/awslabs/open-resource-broker/commit/4844ca6cbde3371761724dd6caa9fdd045b7aa15))

- Scheduler discovery in orb init ([`050a43c`](https://github.com/awslabs/open-resource-broker/commit/050a43cf0b316335937b8be8b34964d10a2355c6))

- Scheduler load_templates_from_path ignoring input parameter ([`a30c424`](https://github.com/awslabs/open-resource-broker/commit/a30c42444716524e9c0bd3f06a06224e4fca2499))

- Scheduler override functionality ([`6b268dc`](https://github.com/awslabs/open-resource-broker/commit/6b268dc785d3d34e910e28fe3ea7f0cd53b6af1f))

- Scheduler strategy template path resolution ([`b7021a3`](https://github.com/awslabs/open-resource-broker/commit/b7021a31e57e60f3ca6f842a988a78fcbd3f9a57))

- Scope instant fleet early-exit to EC2Fleet instant type only ([`a12fe75`](https://github.com/awslabs/open-resource-broker/commit/a12fe75e9a71509d70d3c399c5d1f0a0a745736a))

- Security groups mapping in query handler ([`f9148cb`](https://github.com/awslabs/open-resource-broker/commit/f9148cbfe7b710c07f3ff494fa9cc712356a07a6))

- Serialize instanceTags dict to JSON string per HF schema requirement ([`241818b`](https://github.com/awslabs/open-resource-broker/commit/241818b7b05700749086fdd8b28feee01832783b))

- Serialize instanceTags dict to string in format_templates_response ([`b048d3e`](https://github.com/awslabs/open-resource-broker/commit/b048d3e010ae157021ad41526d03d27ec45a13d4))

- Set correct allocation strategy defaults (spot=price_capacity_optimized, ondemand=lowest_price) ([`e125d18`](https://github.com/awslabs/open-resource-broker/commit/e125d1865d4c77eba113c5c3aa8a9fa25e77c3c7))

- Set ORB_CONFIG_DIR in onaws test fixtures ([`6d67ba9`](https://github.com/awslabs/open-resource-broker/commit/6d67ba9265366d466094f287ec8a9fd321a13c74))

- Show actual config and template file paths in orb config show ([`0b7edf7`](https://github.com/awslabs/open-resource-broker/commit/0b7edf7a94ccfbd3a5ffd32561abfa9be296ed45))

- Show actual error messages instead of 'Unknown error' ([`512cf89`](https://github.com/awslabs/open-resource-broker/commit/512cf8954aba1956e3973ee78fbf1b0f19a5384f))

- Show commands require IDs and reject --all flag ([`b87e729`](https://github.com/awslabs/open-resource-broker/commit/b87e729c5a8d47f9d3e19d301abd96d7264461d4))

- Show default_config.json first in missing files list ([`f603f14`](https://github.com/awslabs/open-resource-broker/commit/f603f14ed47b68b09d47885d4426fd429a243272))

- Show default_config.json first in missing files list ([`21215e1`](https://github.com/awslabs/open-resource-broker/commit/21215e12d318753ba6376d7af48f76c79d613ad5))

- Show default_provider in config show ([`2befc2e`](https://github.com/awslabs/open-resource-broker/commit/2befc2ec1241ea252cfb78d192b036415b343e67))

- Show last_updated timestamp in config show ([`9514450`](https://github.com/awslabs/open-resource-broker/commit/9514450c3db391a332e434b5f497d50fd2605567))

- Singular command aliases ([`bd71536`](https://github.com/awslabs/open-resource-broker/commit/bd71536a3c9526ed65b82bcf7677dfb8912317e2))

- Sort imports in ec2_fleet handler and test file ([`589e540`](https://github.com/awslabs/open-resource-broker/commit/589e5405f9299a9984fb7788dc6511e9414c7136))

- Split comma-delimited subnet IDs in HostFactory transformation ([`26ecf06`](https://github.com/awslabs/open-resource-broker/commit/26ecf065d35572313c8d39c47cc61f1ef87ae8a9))

- SpotFleet fleet_role injection, scheduler_type stamp, fast-fail on error, test speed, cache path cleanup ([`8309816`](https://github.com/awslabs/open-resource-broker/commit/8309816bf492c7dca9d770d00f8e8af1134c3923))

- SpotFleet role discovery, validation, and template injection ([`bc4e60c`](https://github.com/awslabs/open-resource-broker/commit/bc4e60ca188c7491e15b516318f3505ac7120931))

- SSM to AMI ID resolution ([`4099d93`](https://github.com/awslabs/open-resource-broker/commit/4099d93b5978aae015a140bb540ca9cc3f9bb80e))

- SStandardize all timestamps to Z format for non-scheduler outputs ([`b1251d3`](https://github.com/awslabs/open-resource-broker/commit/b1251d3af3d2dd5689c3c3f40d024636ee08e2e9))

- Standardise all timestamps to ISO format with UTC timezone ([`940f2b5`](https://github.com/awslabs/open-resource-broker/commit/940f2b51c17c62a22eacc831f632c3f88d559b66))

- Standardize scheduler discovery pattern ([`957bd38`](https://github.com/awslabs/open-resource-broker/commit/957bd38d97facb409424a0ee851c97fd372da357))

- Startup validator detects missing templates correctly ([`b17cdec`](https://github.com/awslabs/open-resource-broker/commit/b17cdec637301d90379728bb78dc2536b51b074d))

- Storage and provider parity corrections ([`be6e7b6`](https://github.com/awslabs/open-resource-broker/commit/be6e7b60b6982c4db0df0a5aa513e48127ac9efb))

- Store fleet_role in provider instance config, not template_defaults ([`2e4706a`](https://github.com/awslabs/open-resource-broker/commit/2e4706a2104c597f80dc779a0da3a34f76b52583))

- Strategy cache reset and template cache methods ([`0011507`](https://github.com/awslabs/open-resource-broker/commit/00115077831de1e33dd6912a4ee679813444833a))

- Strip empty and irrelevant fields from HF template output ([`6f5c391`](https://github.com/awslabs/open-resource-broker/commit/6f5c39130acd4a953bdd2c2329ffdcab8345d2d2))

- Suppress B027 on intentional no-op hook methods in abstract base classes ([`1e426a6`](https://github.com/awslabs/open-resource-broker/commit/1e426a66e0c76d59dce0570acc796d501cf3428c))

- Syntax error in health_command_handler.py ([`b78103c`](https://github.com/awslabs/open-resource-broker/commit/b78103c31e60dc0f46c2e76f0b5d3900b666d45f))

- Tag spot-instances-request resources in RunInstances handler ([`55ae8c5`](https://github.com/awslabs/open-resource-broker/commit/55ae8c5e4c8b89df0e1319f70690c0d6a09d8882))

- Template adapter DI registration and contract creation ([`0a275d8`](https://github.com/awslabs/open-resource-broker/commit/0a275d84e59c6508b9a8b84f25b7b000b9cd2185))

- Template deduplication with minimal infrastructure solution ([`5c77a94`](https://github.com/awslabs/open-resource-broker/commit/5c77a94964ad1917cb425effcbebeb6ade4c8d42))

- Template generate command argument conflict ([`6e65932`](https://github.com/awslabs/open-resource-broker/commit/6e6593217c76fcab919ef4a4122fd663368af2f4))

- Template generation and remove --long flag technical debt ([`3cee8e5`](https://github.com/awslabs/open-resource-broker/commit/3cee8e52414a22ec4e5bb44e7dfda9a6e79b9332))

- Template generation architecture - separate generation from defaults application ([`53577e6`](https://github.com/awslabs/open-resource-broker/commit/53577e62594773abaed25e82acce164a7b7b613c))

- Template generation field mapper initialization ([`541a2ae`](https://github.com/awslabs/open-resource-broker/commit/541a2aef133140d6ac90390627c6d7d8211e574e))

- Template generation filename collisions in generic mode ([`8854679`](https://github.com/awslabs/open-resource-broker/commit/88546796898550663144cfa1525af2977310ea24))

- Template generation service to use clean architecture ([`7517f5a`](https://github.com/awslabs/open-resource-broker/commit/7517f5aeac10afc65b1a4c7870bf55a01ec30a8c))

- Template generation to use correct bulk operation flow ([`3f39206`](https://github.com/awslabs/open-resource-broker/commit/3f392063cbcf5b40088317159fede650ef150d70))

- Template generation: implement proper generic vs provider-specific modes ([`7b69b37`](https://github.com/awslabs/open-resource-broker/commit/7b69b37c6ba1ee2e85191cb0d9cd49ecc2a56245))

- Template query handlers to follow Clean Architecture ([`88f9716`](https://github.com/awslabs/open-resource-broker/commit/88f97162172a6d43d63d7b8f1d84bb8122f42c30))

- Template utility commands use CQRS pattern ([`3c4d042`](https://github.com/awslabs/open-resource-broker/commit/3c4d04229fc07a0e4ee2185bf792b2dc100b7b7c))

- Template_processor scheduler_type param + hfmock default scheduler orb CLI routing ([`b4dd1b3`](https://github.com/awslabs/open-resource-broker/commit/b4dd1b308ab0c96bf5c6c61485d1a7a32c32d221))

- TemplateGenerationService DI registration ([`cd1e7a0`](https://github.com/awslabs/open-resource-broker/commit/cd1e7a078739ec8ec7cff51082a278d9eb2d1a91))

- Templates list command factory to use correct query structure ([`c15ce79`](https://github.com/awslabs/open-resource-broker/commit/c15ce7902b82400ec517f1c107e52e1405fedca7))

- Templates validate shows specific error details ([`7f4a077`](https://github.com/awslabs/open-resource-broker/commit/7f4a077a4d1cc19dee2a9010d007ff6799d44dba))

- Test isolation - unique dirs, yield+cleanup, per-test logs ([`ba865e0`](https://github.com/awslabs/open-resource-broker/commit/ba865e06d0eeba4a70e2d3f1c160ffbb334d42ea))

- Thread request_id through release path and trigger LT cleanup for all fleet types ([`703f9aa`](https://github.com/awslabs/open-resource-broker/commit/703f9aa0bba96399ce13f1d05ef582032c8a05fa))

- Transition return request through IN_PROGRESS before COMPLETED, filter ASG to InService only ([`023bb1e`](https://github.com/awslabs/open-resource-broker/commit/023bb1e5260ed316bed6b279bd15c76d3e8de370))

- Treat InvalidInstanceID.NotFound as idempotent success in terminate ([`d0a0f7d`](https://github.com/awslabs/open-resource-broker/commit/d0a0f7d51b9120668641bbf61bbc6278bf9b53fc))

- Unify registry dependency initialization ([`cd11cc4`](https://github.com/awslabs/open-resource-broker/commit/cd11cc40a968177f5a9ffc9fb263c92e427f3831))

- Unwrap HF JSON envelope in request handler ([`5420037`](https://github.com/awslabs/open-resource-broker/commit/542003701ef138addd9cb53a19ed77825cf2256f))

- Update AWS client initialization to use correct constructor signature ([`1a9172c`](https://github.com/awslabs/open-resource-broker/commit/1a9172c7784bd1af62241b51dcdce2f228786041))

- Update CLI description, prog name, and hfmock scripts path ([`0e51bae`](https://github.com/awslabs/open-resource-broker/commit/0e51bae1cf7bcdff0568d487ad0c2f8abffd03f1))

- Update CLI help text and filtering documentation for machine_types field ([`68b09ba`](https://github.com/awslabs/open-resource-broker/commit/68b09ba40b6d011c146b37dd726d221ebcf0c98d))

- Update config loader to use correct default config location ([`4781d5c`](https://github.com/awslabs/open-resource-broker/commit/4781d5c5be6b24e157acd1caea49b3a6e0bb701a))

- Update default AMI to use SSM parameter for latest Amazon Linux 2023 ([`e69cd35`](https://github.com/awslabs/open-resource-broker/commit/e69cd35fe2b398dc8dd8c0f92648d66ccd44604a))

- Update docs, examples, CI workflows for orb namespace migration ([`0335b32`](https://github.com/awslabs/open-resource-broker/commit/0335b32bae0bf4e2a658cd7912c7e9d90770441d))

- Update e2e tests for templates router DI migration ([`4b564b9`](https://github.com/awslabs/open-resource-broker/commit/4b564b91467818abaea7ea73394c8aa27c65c6e7))

- Update GetRequestHandler test fixtures to match restored constructor signature ([`f4bf606`](https://github.com/awslabs/open-resource-broker/commit/f4bf606ed698f5b3feac9df1e488a513a23f33b5))

- Update init handler to use Provider Registry for infrastructure discovery ([`126ea14`](https://github.com/awslabs/open-resource-broker/commit/126ea1484e52f354e906d6cf5d7b29db1def95ed))

- Update invoke_provider.sh PROJECT_ROOT to account for new scripts depth ([`e1aac9a`](https://github.com/awslabs/open-resource-broker/commit/e1aac9ac2165fc4e2ef4aa7cee410e1f4359daa2))

- Update mock.patch path in onmoto test for orb namespace ([`65560a1`](https://github.com/awslabs/open-resource-broker/commit/65560a1ab0a0fd7c58ffaa5636da6fab0fad8589))

- Update mock.patch paths and workflow imports for orb namespace ([`a4a09ce`](https://github.com/awslabs/open-resource-broker/commit/a4a09ce6ec1112f1f6c4749cd53588620e9fc105))

- Update package-testing workflow for orb namespace ([`70ffd0b`](https://github.com/awslabs/open-resource-broker/commit/70ffd0b10ae6ac3ed4042f070af7e00ea081c79c))

- Update patch targets in platform_dirs tests to match actual module path ([`146722d`](https://github.com/awslabs/open-resource-broker/commit/146722d3c73f628666f6b562334696aca06e2cc5))

- Update remaining bare module paths to orb namespace ([`0bc10fc`](https://github.com/awslabs/open-resource-broker/commit/0bc10fca7f204e65216a2e503c008882ad435ec9))

- Update remaining src.* and bare module paths to orb namespace ([`079dc4b`](https://github.com/awslabs/open-resource-broker/commit/079dc4b50b48531b7dee8e7d349a7799a83750b6))

- Update reset_singletons module paths for orb namespace ([`21e022e`](https://github.com/awslabs/open-resource-broker/commit/21e022ec9d5700376320219072cb94080a22ce3b))

- Update scheduler handlers to use SchedulerRegistryService DI injection ([`eadf74c`](https://github.com/awslabs/open-resource-broker/commit/eadf74c2b73c531183f64b4f2e5424d0f0f83334))

- Update scheduler to use DTOs and fix return request parameter ([`a36988b`](https://github.com/awslabs/open-resource-broker/commit/a36988b87810f3a94e53ed90d10fdd4c0ec3090a))

- Update stale src.* imports and fix lazy loading tests ([`3abf07a`](https://github.com/awslabs/open-resource-broker/commit/3abf07a8cef3b97d1daed7e11418ff5ef41fbf03))

- Update stale src/ paths for namespace migration ([`38eb246`](https://github.com/awslabs/open-resource-broker/commit/38eb2461bb7aa57c56c218880552cb62c25df9ed))

- Update startup validator to use template hierarchy ([`912261a`](https://github.com/awslabs/open-resource-broker/commit/912261a6690b8b8ce36544b8ba84d47a70b6e059))

- Update template generation to use strategy handler factory ([`77478df`](https://github.com/awslabs/open-resource-broker/commit/77478df504c3f2d3c24c5aaff8ee9abca80d7e28))

- Update test paths for orb namespace migration ([`71764bf`](https://github.com/awslabs/open-resource-broker/commit/71764bfa89a135305e0a053eebc0fe8c867f08be))

- Updating onaws tests for the new template formats ([`ae913c6`](https://github.com/awslabs/open-resource-broker/commit/ae913c673f069b83bb871aa0183caef5aa00e3c9))

- Upgrade trivy-action from 0.33.1 to 0.34.2 ([`e027e29`](https://github.com/awslabs/open-resource-broker/commit/e027e29b684fc8e5e25e023747d42bf324357cf3))

- Use canonical PascalCase comparisons for provider_api in fleet instance tagging ([`8eccc2e`](https://github.com/awslabs/open-resource-broker/commit/8eccc2e1a5713b5ffa2d6dad4d18419fd1068e2c))

- Use config.get_cache_dir() as single source of truth for AMI cache dir ([`e095ef6`](https://github.com/awslabs/open-resource-broker/commit/e095ef6a49275ad3119f2262f7d3f97f0823d801))

- Use explicit field mappings to control HF template display output ([`addda95`](https://github.com/awslabs/open-resource-broker/commit/addda9528c63a88b4603b2338ea650bc201eb7a8))

- Use get_request_status to poll return request completion ([`3adb559`](https://github.com/awslabs/open-resource-broker/commit/3adb55953e3777bbcc331385ac95d02936300a0a))

- Use Optional[AWSOperations] instead of type: ignore in SpotFleetValidator ([`0b79547`](https://github.com/awslabs/open-resource-broker/commit/0b79547ba5d1738f02d4dddc0e71b850e4350dc3))

- Use per-client container for region/profile overrides in SDK ([`5514c20`](https://github.com/awslabs/open-resource-broker/commit/5514c200191c04bf2d98b34503c1a769c357e59c))

- Use per-test AWS credentials in test_onaws.py cleanup helpers ([`81ac308`](https://github.com/awslabs/open-resource-broker/commit/81ac308023111876349d4446fd0a8e1015900014))

- Use platform dirs for default config discovery ([`613a93c`](https://github.com/awslabs/open-resource-broker/commit/613a93c2785c4340e3fe282ece22d2c444415ae4))

- Use pre-generated request_id in REST handler (CQRS command returns None) ([`c5aab9d`](https://github.com/awslabs/open-resource-broker/commit/c5aab9d3bb8fe9b077a7d46afeaee05c3d07c73c))

- Use provider machines when available in query response ([`446a67b`](https://github.com/awslabs/open-resource-broker/commit/446a67b26df30e8898256ab621e611eecb4d9c9f))

- Use repository name for container cleanup package-name ([`bbdb1c8`](https://github.com/awslabs/open-resource-broker/commit/bbdb1c825e55afc393b716e80380ae1d90d98a79))

- Use RequestDTO.from_domain instead of manual DTO creation ([`f978d7a`](https://github.com/awslabs/open-resource-broker/commit/f978d7ab0223cb00725343f63f589ba7591d4053))

- Use resource_ids from status response for backing resource lookup in tests ([`a22bd8d`](https://github.com/awslabs/open-resource-broker/commit/a22bd8db8ed3665a92b1455a177fc6e9474c5623))

- Use short_name for PYTHON_MODULE instead of deriving from pypi_name ([`93855ef`](https://github.com/awslabs/open-resource-broker/commit/93855ef992078cf621be97f5411908d2ed5ec9fe))

- Use standard RequestDTO.from_domain for complete field mapping ([`fc41c88`](https://github.com/awslabs/open-resource-broker/commit/fc41c88f398c936317c98502c2848f2b0fc6ac26))

- Use storage registry to create strategies in machine and request repository factories ([`347f8a0`](https://github.com/awslabs/open-resource-broker/commit/347f8a045f4df1e3e0686943f30bd400f08813c8))

- Use typed allocation strategy values in EC2Fleet example templates ([`de85481`](https://github.com/awslabs/open-resource-broker/commit/de85481a8f061dd97bc14604884fe23e9b7ed08d))

- Use typed ConfigurationPort lookup for AMI cache dir resolution ([`2b4737a`](https://github.com/awslabs/open-resource-broker/commit/2b4737a071665f265c5dae5b5e38d95595ec0073))

- Use Unit of Work pattern for metrics repository access ([`daf2b88`](https://github.com/awslabs/open-resource-broker/commit/daf2b88e5d58094f19541079bfa1323b09bf0daa))

- Validate nested State.Name field in AWS instance data ([`1071c58`](https://github.com/awslabs/open-resource-broker/commit/1071c58cbf674b1662de9dd93026654cc14a0b42))

- Wait for all requested instances before declaring request complete ([`234bcca`](https://github.com/awslabs/open-resource-broker/commit/234bcca1b3a4a77b4e3576024ee0f940241bb1e2))

- Wire AWSProvisioningAdapter via strategy and remove handler fallback ([`a834f02`](https://github.com/awslabs/open-resource-broker/commit/a834f0280afa897114fe894121ceaf8cfa5cf79b))

- Wire handler capabilities into validation and surface sync errors ([`734ee39`](https://github.com/awslabs/open-resource-broker/commit/734ee39c3a4c733a8274e404e131d4a88e606d7a))

- Wrap command.request_id with RequestId in PopulateMachineIdsHandler ([`f5b2b7f`](https://github.com/awslabs/open-resource-broker/commit/f5b2b7fe3b3f167f84d7ae049ceecfbda2d776f5))

- Write aws_templates.json to config/ subdir so ORB can find it ([`61f1f84`](https://github.com/awslabs/open-resource-broker/commit/61f1f8458d74b8d74839015d3d21654207be2e9b))

- **architecture**: Move storage events from domain to infrastructure layer ([`c7931f9`](https://github.com/awslabs/open-resource-broker/commit/c7931f90a212c37f0dff6ae653bb64f80e7d607e))

- **tests**: Align handler tests with current production behaviour ([`631d6a2`](https://github.com/awslabs/open-resource-broker/commit/631d6a2e71373034947f9d5817fc4ec64671312e))

- **tests**: Align tests with current production behaviour ([`0303fba`](https://github.com/awslabs/open-resource-broker/commit/0303fba1058b58d6a1539aedd2ed3eebe34011eb))

- **tests**: Enable metrics and add missing mock method to fix stale test failures ([`1b879e6`](https://github.com/awslabs/open-resource-broker/commit/1b879e67998f9d6c3ab468fbab519538d540d2f3))

- **tests**: Update field mapping keys and fix broken storage import ([`ac3e9e2`](https://github.com/awslabs/open-resource-broker/commit/ac3e9e2ed800df67cc45cc2484e1b7033667a46c))

### Build System

- Add pyright to ci dependency group ([`1eafc7a`](https://github.com/awslabs/open-resource-broker/commit/1eafc7a4956a02ecf50afb58ef2012225f176e48))

- **deps**: Bump aquasecurity/trivy-action ([`3d6d473`](https://github.com/awslabs/open-resource-broker/commit/3d6d473ab7b4ebf235bf83b48b4576f2b89fd02c))

- **deps**: Bump the uv group across 1 directory with 3 updates ([`ce69992`](https://github.com/awslabs/open-resource-broker/commit/ce6999260ab4a6bd3e553f8342d3c32255735a13))

### Documentation

- Add commit message format guidelines ([`0a49e6f`](https://github.com/awslabs/open-resource-broker/commit/0a49e6f9495f05cb7b4289bb4bdb66887efebf3c))

- Add comprehensive --all flag audit report ([`9dac6a9`](https://github.com/awslabs/open-resource-broker/commit/9dac6a99175cc080670765c094d312b25cb60278))

- Add comprehensive regression analysis ([`89aebe9`](https://github.com/awslabs/open-resource-broker/commit/89aebe92c895b90629b660e064cef9ca119304a2))

- Add init command improvements next steps ([`8555a69`](https://github.com/awslabs/open-resource-broker/commit/8555a69866f6061d92fb6db82e41a4ade288d1e3))

- Correct --all flag audit report ([`daac6df`](https://github.com/awslabs/open-resource-broker/commit/daac6df60d45b8861ba670168ddb0c8118241d73))

- Expand SDK config loading docs and fix method names ([`a7f6b9c`](https://github.com/awslabs/open-resource-broker/commit/a7f6b9cff225023419441bfea446f7216ca3c012))

- Fix docs structure, add missing nav entries, update README with provider/scheduler info ([`305b513`](https://github.com/awslabs/open-resource-broker/commit/305b5135de794b73fc1a5d149daf4dd14443faae))

- Fix stale and inaccurate documentation ([`ab83d23`](https://github.com/awslabs/open-resource-broker/commit/ab83d23e29f21cd55bdd7d988c2a686c5efe8b19))

- Move sdk_usage.py to docs/root/examples, wire up examples in docs index ([`8125e25`](https://github.com/awslabs/open-resource-broker/commit/8125e252faafdfa49bd0f44bc38be3c52b391bf4))

- Overhaul README with collapsible sections for quick onboarding ([`fda2174`](https://github.com/awslabs/open-resource-broker/commit/fda21743ccd3d60646a68cd7343c11843847de43))

- Remove non-aws deployment examples from cloud platforms guide ([`51a4b9a`](https://github.com/awslabs/open-resource-broker/commit/51a4b9ae01dfc020095b71c46a1b05dfbccc97b3))

- Remove openstack reference from naming guide ([`5869c5d`](https://github.com/awslabs/open-resource-broker/commit/5869c5d48774af599ec1e91d2210150adc340e7e))

- Restructure README with grouped sections and visual hierarchy ([`34da600`](https://github.com/awslabs/open-resource-broker/commit/34da600810dc87e27ade9be796190ff4c664e819))

- Rewrite and modernise user-facing documentation ([`313cab5`](https://github.com/awslabs/open-resource-broker/commit/313cab59412547542107eac8d60d12b5aff758ab))

- Rewrite README with foolproof getting-started guide ([`e633421`](https://github.com/awslabs/open-resource-broker/commit/e633421d3145df10b5d3c5ceb506c9dc1796bcb3))

- Simplify AWS and config sections in README, move details to docs ([`184b92e`](https://github.com/awslabs/open-resource-broker/commit/184b92e88784a96be9e778333f2cadabc46337cc))

- Update architecture diagrams with comprehensive system views ([`3eb2388`](https://github.com/awslabs/open-resource-broker/commit/3eb238899cfc8cdfb60fee287d015b1c0a6418d9))

- Update documentation and config ([`731f8ad`](https://github.com/awslabs/open-resource-broker/commit/731f8ad73c515817e166d0a0f946e0575a2b49b2))

- Update documentation for Clean Architecture refactoring ([`a419e39`](https://github.com/awslabs/open-resource-broker/commit/a419e398492f2b8af684cc22e82daf5ac01f2032))

- Update documentation with optional dependencies ([`abe5856`](https://github.com/awslabs/open-resource-broker/commit/abe585679a3c402f0ae47ef292df49c061a659cd))

### Features

- Add 'infra' as shortcut for 'infrastructure' commands ([`6317f66`](https://github.com/awslabs/open-resource-broker/commit/6317f661d56c55326976a1a5cdef692f19fd8bb5))

- Add --force flag to hfmock requestReturnMachines ([`69076cd`](https://github.com/awslabs/open-resource-broker/commit/69076cdc8fbdbf8cbc55e44033233f69e28cd7a2))

- Add --force flag to orb machines return for stuck terminations ([`a3987ff`](https://github.com/awslabs/open-resource-broker/commit/a3987ff2b4194db35da192731edd8e6cd5726af0))

- Add --subnet-ids, --security-group-ids, --fleet-role flags to orb init ([`65d6bb5`](https://github.com/awslabs/open-resource-broker/commit/65d6bb58b437192cc6cfc89d4f3d0526752fcd51))

- Add --tag-key/--tag-value flags to override resource filter tag ([`717f1cc`](https://github.com/awslabs/open-resource-broker/commit/717f1cce781e006a1b650f43efe9b8d5ffc9dbf9))

- Add --timestamp-format flag for machine list command ([`31dbb38`](https://github.com/awslabs/open-resource-broker/commit/31dbb38fddcaa830b881110e504e58ad71e9fe40))

- Add __main__.py so python -m orb works as entrypoint ([`28b2b9a`](https://github.com/awslabs/open-resource-broker/commit/28b2b9ab26b190511144e56e30ed783be164578a))

- Add application service interfaces ([`23c28f5`](https://github.com/awslabs/open-resource-broker/commit/23c28f51c58d871b73cf5e8458b6ab1f3254d122))

- Add AWS implementation of generic image resolution service ([`32d94c7`](https://github.com/awslabs/open-resource-broker/commit/32d94c79db022eb2848d6aafbfb8d6a9c942b81c))

- Add BaseSettings documentation and test coverage ([`1b8986c`](https://github.com/awslabs/open-resource-broker/commit/1b8986c14c830c45c7e44d7a45e5a8818f93e2b0))

- Add BaseSettings schemas for automatic environment variable mapping ([`3f24f03`](https://github.com/awslabs/open-resource-broker/commit/3f24f03994742a33c013798b6303dc6481408e0a))

- Add camelCase API, stub endpoints, security tests, and E2E tests ([`7c6a06e`](https://github.com/awslabs/open-resource-broker/commit/7c6a06ec0b4aa55b754d3cdcf9ff8bba210fe197))

- Add capacity top-up retry loop to provisioning orchestration ([`2d686b5`](https://github.com/awslabs/open-resource-broker/commit/2d686b5800f7626c565d4b638207b2fb0d96b076))

- Add CLI-style SDK convenience methods and parameter mapping ([`fdef7f8`](https://github.com/awslabs/open-resource-broker/commit/fdef7f8fc6182f06282695cb966a7c03600f894a))

- Add comprehensive ORB resource cleanup script ([`5eb68b3`](https://github.com/awslabs/open-resource-broker/commit/5eb68b3fab5697b25d6ea67cdd8b01dd9a68a285))

- Add DRY scheduler field mapper architecture ([`4b69180`](https://github.com/awslabs/open-resource-broker/commit/4b691801fbc790e9d692ef9b6a8db3d01f2de56c))

- Add example template generation to handlers ([`3797752`](https://github.com/awslabs/open-resource-broker/commit/3797752aefef8ab99362efa51aaaa89706af48a4))

- Add fail-fast startup validation ([`40339b6`](https://github.com/awslabs/open-resource-broker/commit/40339b61ab0ed787b2a80c6f97e4d189561cb053))

- Add final newline to generated template files ([`ee3afd5`](https://github.com/awslabs/open-resource-broker/commit/ee3afd53e548c1e0197ae8ffd598ce7ec17444d2))

- Add fleet_role to provider instance template_defaults ([`bfa97c2`](https://github.com/awslabs/open-resource-broker/commit/bfa97c264e1f57afc30eca4f86fb2e44304a9fe9))

- Add fulfilled_count/is_terminal to ProvisioningResult and BatchingPolicy value object ([`137a431`](https://github.com/awslabs/open-resource-broker/commit/137a4314dda9e19c1157ae3385fbe4f2ab179f5e))

- Add generic image resolution operation handler to AWS strategy ([`bdbea55`](https://github.com/awslabs/open-resource-broker/commit/bdbea555e13f79a5075c5f3d1be5cf4f78af28dd))

- Add generic ImageResolutionService domain interface ([`e2bf759`](https://github.com/awslabs/open-resource-broker/commit/e2bf759a688e1d23133814e6d3e5b33101abe289))

- Add HF attributes object and fix REST API response wrapper fields ([`f6b9a3c`](https://github.com/awslabs/open-resource-broker/commit/f6b9a3cd59da18bdd3a2cd62e1b15d4d02219004))

- Add LAUNCHING state to machine lifecycle ([`5bd6822`](https://github.com/awslabs/open-resource-broker/commit/5bd682291e41a3bdf7c74fc658b6085b15a72bd8))

- Add machine_ids field and domain methods to Request aggregate ([`fb7fc53`](https://github.com/awslabs/open-resource-broker/commit/fb7fc539a17560fd62e168c0cd8d968373d0c679))

- Add machines stop command ([`057e7ce`](https://github.com/awslabs/open-resource-broker/commit/057e7ce334ab06e723a94183ec6c1146a91ae7b2))

- Add machines terminate alias ([`cb7b683`](https://github.com/awslabs/open-resource-broker/commit/cb7b683d8846feb308636e64055e88a3010f43cc))

- Add missing fields and Pydantic migration validators to Request domain model ([`f5519da`](https://github.com/awslabs/open-resource-broker/commit/f5519dabcf4c21c114cea80de965a37e67ced146))

- Add missing global CLI arguments ([`abd469f`](https://github.com/awslabs/open-resource-broker/commit/abd469fd7e1df02b7ad2cdb1eff9287bd6395c77))

- Add moto-based SDK E2E tests and expand quickstart docs ([`a8e8ffe`](https://github.com/awslabs/open-resource-broker/commit/a8e8ffe63f28a0a06015c638bc9d06ac7c6ae329))

- Add network timeouts, remove debug code, split handler ([`3413450`](https://github.com/awslabs/open-resource-broker/commit/341345042fda95b01772d50142b980a12de4d1a9))

- Add orb system health command ([`66c9083`](https://github.com/awslabs/open-resource-broker/commit/66c90833f6bc408a669ee59e5fe79cd2bb9204d1))

- Add overwrite protection to template generation ([`1f2152b`](https://github.com/awslabs/open-resource-broker/commit/1f2152b2758ee7d539c5d7e8bc9bbaac906bde43))

- Add platform-aware config location detection ([`b130ff0`](https://github.com/awslabs/open-resource-broker/commit/b130ff0e442593dedd2161082f636ef0769239b9))

- Add project logos, update README branding, add favicon to REST API ([`ab51d71`](https://github.com/awslabs/open-resource-broker/commit/ab51d718ef9e2450624b86fe832402212f36032b))

- Add provider selection methods to registry for Clean Architecture compliance ([`5744dc3`](https://github.com/awslabs/open-resource-broker/commit/5744dc36d0715dcab15a1f5eff0019bf269c9fa8))

- Add Rich console helpers for CLI output ([`964d31a`](https://github.com/awslabs/open-resource-broker/commit/964d31ab1dd984fa660eb31ea4f3604eb1e7494f))

- Add scheduler-aware error handling and health checks ([`de4cd30`](https://github.com/awslabs/open-resource-broker/commit/de4cd308a2b8d4d494ccac2df2cb603618b78629))

- Add SDK, REST async support, moto tests, SRP extraction, and repository migration ([`345a1fc`](https://github.com/awslabs/open-resource-broker/commit/345a1fc9eac433642fe1a06d2ea38a9cffb4d5da))

- Add SDK-based onaws integration tests ([`3874539`](https://github.com/awslabs/open-resource-broker/commit/38745395e042b20776fb901cb0082b76111c5c32))

- Add simple centralized help system for getting started workflow ([`9b2db2e`](https://github.com/awslabs/open-resource-broker/commit/9b2db2e9ea5e40d9124850b07b1840f1509a86af))

- Add subnet and security group to sync service ([`801b918`](https://github.com/awslabs/open-resource-broker/commit/801b9184f7592c5f6ad6351ca0a5baf3b2aa4027))

- Add templates validate command for loaded templates ([`a8241fc`](https://github.com/awslabs/open-resource-broker/commit/a8241fc25589ec114ba2ec46cb83b417a79d1a5e))

- Add typed Protocol for SDK business methods ([`c436db6`](https://github.com/awslabs/open-resource-broker/commit/c436db6b31c275297c8fe2de7990669df8284d99))

- Add universal --all flag to global arguments ([`01b1111`](https://github.com/awslabs/open-resource-broker/commit/01b1111751e055e5db15632018673fb556b638ee))

- Add version-controlled git hooks with beads integration ([`4dcf191`](https://github.com/awslabs/open-resource-broker/commit/4dcf191349832e081d0265fb6300330b72c457ab))

- Auto-cleanup empty ASG/Fleet resources and launch templates after full return ([`32407b6`](https://github.com/awslabs/open-resource-broker/commit/32407b678ced75cb5046c23e70226d942f241504))

- Centralise package_root, support EC2 instance profiles, improve dev deps and onaws tests ([`bedb8a3`](https://github.com/awslabs/open-resource-broker/commit/bedb8a3b88f369f646712c885b48fd7c21f05378))

- Code quality improvements - file splits, domain purity, exception handling ([`5f4fc5d`](https://github.com/awslabs/open-resource-broker/commit/5f4fc5d3f10ada9dabe1c9e91cfe39a82d40e1c9))

- Complete BaseSettings integration with environment variable precedence ([`6f6b322`](https://github.com/awslabs/open-resource-broker/commit/6f6b3229b77a3e81151fd64012e1dbf4e276d53b))

- Complete DTO implementations with all domain fields ([`169f5ef`](https://github.com/awslabs/open-resource-broker/commit/169f5ef13e2b7bd0f8e7ba02479f794e419e54a5))

- Complete multi-provider architecture with machine context ([`1ccf27f`](https://github.com/awslabs/open-resource-broker/commit/1ccf27fb1c47ecc18de6f95ce468f73a7796b76e))

- Consolidate instance ID handling across AWS handlers ([`c5fdb85`](https://github.com/awslabs/open-resource-broker/commit/c5fdb8577271d1a46b15987d5229162743b174a3))

- Consolidate provider naming to use provider_name consistently ([`6a63a79`](https://github.com/awslabs/open-resource-broker/commit/6a63a7988b54526adaa072186e8c7e362a6092ad))

- Eliminate configuration global singleton ([`daef7c3`](https://github.com/awslabs/open-resource-broker/commit/daef7c302d4c7c57eac563311565b54e5c5c9c69))

- Enable SDK programmatic config without filesystem dependencies ([`185edc5`](https://github.com/awslabs/open-resource-broker/commit/185edc515b8ecb70e72651aadc4bdbe1b363d5f9))

- Enforce orb: tag namespace reservation at domain and infrastructure layers ([`d61f4ca`](https://github.com/awslabs/open-resource-broker/commit/d61f4ca7edfb4e55e85a94ece3b55c6d6c1f0bf1))

- Enhance AWS resolver with caching capabilities ([`0e02229`](https://github.com/awslabs/open-resource-broker/commit/0e02229fce4da7016b1c1cfcba62221deec8b309))

- Exception types, test coverage, variable naming, error propagation ([`d4b16ad`](https://github.com/awslabs/open-resource-broker/commit/d4b16ad9eb341c7c9dfab9bd3f11b19fc95cb883))

- Extract common pattern abstraction services ([`59853a4`](https://github.com/awslabs/open-resource-broker/commit/59853a4fd561e0849551224abe276e8744d10206))

- Extract EC2FleetConfigurationService from EC2FleetHandler ([`2821bd1`](https://github.com/awslabs/open-resource-broker/commit/2821bd1330400f127a5e2eef1904979cfa18a4cf))

- Extract EC2FleetManagementService from EC2FleetHandler ([`5d81c96`](https://github.com/awslabs/open-resource-broker/commit/5d81c968de16126ceb0f7bb3b6ceac181218fb0e))

- Implement AMI resolution via provider strategy ([`3189328`](https://github.com/awslabs/open-resource-broker/commit/3189328040c0f26d63976e3ecc07e3deea23fa4b))

- Implement architecturally compliant global AWS overrides ([`353f1b8`](https://github.com/awslabs/open-resource-broker/commit/353f1b8538d82793224ff5dc13f4854197f12ecc))

- Implement Clean Architecture CQRS pattern for CLI ([`cab7c33`](https://github.com/awslabs/open-resource-broker/commit/cab7c331911ed307ecd9e46ddaeca1344e418eaf))

- Implement Clean Architecture timestamp and filtering services ([`2971963`](https://github.com/awslabs/open-resource-broker/commit/297196360bc6d8f3d07c291e3243c6bf4f209f60))

- Implement clean async template cache service ([`44060e1`](https://github.com/awslabs/open-resource-broker/commit/44060e11d7d43d3e409b177721e131f6f1edbee3))

- Implement common CLI arguments system ([`c292a67`](https://github.com/awslabs/open-resource-broker/commit/c292a67301b2c1ac22612b6e68c6a789bb7c47d1))

- Implement CQRS bulk operations architecture ([`20089d5`](https://github.com/awslabs/open-resource-broker/commit/20089d556afbb87e658aabe0dce10e10c47bbaa3))

- Implement CQRS pattern in CLI execute_command function ([`88ae1a7`](https://github.com/awslabs/open-resource-broker/commit/88ae1a70b4b265bb7aefcea03e00b48a9b3e1123))

- Implement generic provider credential discovery system ([`3b3cc8d`](https://github.com/awslabs/open-resource-broker/commit/3b3cc8dc6740a4c54996898bc813d85c21c7763e))

- Implement global filter system across all list commands ([`ece177d`](https://github.com/awslabs/open-resource-broker/commit/ece177d563a8d02b122dd0d2ea0a0e8726213d30))

- Implement handler improvements across all 4 AWS fleet handlers ([`afe4d19`](https://github.com/awslabs/open-resource-broker/commit/afe4d19b9ff2423f54fc2faabc909d031e646eb2))

- Implement machine_ids field with command-driven population ([`1e52134`](https://github.com/awslabs/open-resource-broker/commit/1e521348aeeb387abbf8de897676c0d34ce2edb9))

- Implement multi-provider handler factory with metadata-driven selection ([`fe2e997`](https://github.com/awslabs/open-resource-broker/commit/fe2e997c5c9dd81fac7af1f56abeeda0516919b7))

- Implement orb init command ([`d111b55`](https://github.com/awslabs/open-resource-broker/commit/d111b55fda0f780150a6ecb4ba9cc11502c36441))

- Implement orb templates generate command ([`1645645`](https://github.com/awslabs/open-resource-broker/commit/1645645a90deec51b10f0ea197106c27bf7284fd))

- Implement ORB_* environment variables with clean architecture ([`e5e5169`](https://github.com/awslabs/open-resource-broker/commit/e5e516909a8e6b6c43e6eedb70419d5a7c3fe76f))

- Implement proper installation mode detection using modern Python APIs ([`3bb732e`](https://github.com/awslabs/open-resource-broker/commit/3bb732e43652de335197611174bffbc92a61efab))

- Implement provider configuration management ([`e75034d`](https://github.com/awslabs/open-resource-broker/commit/e75034db72366b2f3397f236acc9f2cecfd6991d))

- Implement provider management enhancements ([`38a6b06`](https://github.com/awslabs/open-resource-broker/commit/38a6b06d8aa60bc75672672a61a47ec452cf8598))

- Implement SDK middleware, batch operations, and custom serialization ([`1134283`](https://github.com/awslabs/open-resource-broker/commit/11342839a518d7571148848e9e84cb7d340b1269))

- Implement shared CLI arguments ([`73f5d85`](https://github.com/awslabs/open-resource-broker/commit/73f5d853455179f0db53705f9435850c03837894))

- Implement storage lazy loading with configuration compliance ([`64c3915`](https://github.com/awslabs/open-resource-broker/commit/64c39155db87eec7507286316e5545d9ef18db2f))

- Implement systemic registry dependency initialization ([`a666f21`](https://github.com/awslabs/open-resource-broker/commit/a666f214615a1783a1052a3d6df7e83935e31188))

- Implement template hierarchy with configurable filename patterns ([`4aecfd3`](https://github.com/awslabs/open-resource-broker/commit/4aecfd3895410aa0319a87e3d6eef71cdaa6a851))

- Implement template multi-provider architecture with provider strategy pattern ([`cdf911c`](https://github.com/awslabs/open-resource-broker/commit/cdf911c3186d32ada7a1869633e5266d514d97a2))

- Implement unified machine types cleanup ([`3826675`](https://github.com/awslabs/open-resource-broker/commit/382667556ee383367abb1e2f8046ac9b1627d363))

- Implement universal --all flag for bulk operations ([`8c66769`](https://github.com/awslabs/open-resource-broker/commit/8c66769ff4c5ecc666ea62bc85683c1d2aa40595))

- Improve formatting for init command sections ([`07048cc`](https://github.com/awslabs/open-resource-broker/commit/07048ccecc7d2fb0166955d56956aa2b5ef5e395))

- Improve installation mode detection and remove config warnings ([`df1b2b1`](https://github.com/awslabs/open-resource-broker/commit/df1b2b1aa255a8d50b3faaedf7f10bde0463fae7))

- Integrate BaseSettings with AWS provider configuration ([`0ad243f`](https://github.com/awslabs/open-resource-broker/commit/0ad243fb03c952d2dafe1f02f26439b463d63199))

- Integrate BaseSettings with core configuration system ([`3d5df3e`](https://github.com/awslabs/open-resource-broker/commit/3d5df3e95bb970c14f425fb2af5746ff89231348))

- Integrate field mappers with scheduler strategies ([`f01e3b0`](https://github.com/awslabs/open-resource-broker/commit/f01e3b0a2e6f56e8866cb66cd48a4ffaff7142b9))

- Make CLI colors optional and remove unused dependencies ([`2dadcfd`](https://github.com/awslabs/open-resource-broker/commit/2dadcfd4185f911d8276ade147b724b5513e5b71))

- Make infrastructure commands more helpful with actionable guidance ([`c70b555`](https://github.com/awslabs/open-resource-broker/commit/c70b5555b7fc0823ffab005e58d98ecb30cf61d6))

- Move HF scripts to hostfactory dir and update pyproject.toml packaging ([`822e958`](https://github.com/awslabs/open-resource-broker/commit/822e9586610314552271796e85a0e1c5280432ff))

- Multi-provider template generation and UX improvements ([`66b0416`](https://github.com/awslabs/open-resource-broker/commit/66b0416123f186c5292149e296e9b9bdae529f3e))

- Orb init improvements and HF machine formatting consolidation ([`a5413c5`](https://github.com/awslabs/open-resource-broker/commit/a5413c517dc93e4c81fa188ac53ad94562e80a62))

- Overhaul README and docs — punchy intro, full lifecycle Quick Start, SDK section ([`dd5f51b`](https://github.com/awslabs/open-resource-broker/commit/dd5f51b3af12052acefe1ec99a20f06f18e6a90a))

- Per-client DI container isolation for ORBClient ([`f7e48f1`](https://github.com/awslabs/open-resource-broker/commit/f7e48f1c9f3d816fedf109cf8756d3debedd143c))

- Replace --tag-key/--tag-value with repeatable --tag key=value flag ([`24ddaaa`](https://github.com/awslabs/open-resource-broker/commit/24ddaaa2a7af613c95c8dbd4e0581f51b2da3793))

- Reserve orb: tag namespace on all AWS resources ([`156a7ab`](https://github.com/awslabs/open-resource-broker/commit/156a7abcc13bb6d40591745d86fc9693dba3b11c))

- Restructure package layout under orb namespace ([`4931736`](https://github.com/awslabs/open-resource-broker/commit/4931736d75266074ba09b89d119e2de7ba3023ae))

- Simplify MachineSerializer and TemplateSerializer ([`b28bc53`](https://github.com/awslabs/open-resource-broker/commit/b28bc53f3a19571c5db5d42909f3811d9d8554b1))

- Simplify RequestSerializer to use domain model_dump() + process_value_objects() ([`0c89c8f`](https://github.com/awslabs/open-resource-broker/commit/0c89c8ff6bc93b41b4cd2c3913c5ad3e5391f30d))

- Skip onaws tests when AWS credentials are missing or expired ([`a9e56c5`](https://github.com/awslabs/open-resource-broker/commit/a9e56c50b2522153c19d3aaadb5154cee35459f0))

- SOLID, domain purity, code duplication, bounded context fixes ([`a91319d`](https://github.com/awslabs/open-resource-broker/commit/a91319d4094ed82f8f967111729b81f36a651e1b))

- Standardise API response fields to camelCase ([`9ca366a`](https://github.com/awslabs/open-resource-broker/commit/9ca366aedfe28c5a72c0e04b32e1bce55eeca725))

- Standardize response fields, strengthen E2E tests, add API reference docs ([`9242bc3`](https://github.com/awslabs/open-resource-broker/commit/9242bc3c0854ef922cb0067f29259799bdf8d743))

- Store instance IDs in request for tracking ([`097076d`](https://github.com/awslabs/open-resource-broker/commit/097076dda554f5c3b2887bec0abcd674826323f2))

- Unify template discovery across schedulers ([`336f052`](https://github.com/awslabs/open-resource-broker/commit/336f052eddb8f252558f24f1903ccbd07611f703))

- Update _get_machines_for_request method for performance ([`f94c6e6`](https://github.com/awslabs/open-resource-broker/commit/f94c6e6062c49dd8178155662facf10769e74752))

- Update AWS templates configuration for BaseSettings integration ([`f5a5486`](https://github.com/awslabs/open-resource-broker/commit/f5a548639b4e2ffe36044e3a9668f9e852b2d96d))

- Update interface layer for BaseSettings compatibility ([`d60d4aa`](https://github.com/awslabs/open-resource-broker/commit/d60d4aa35a4976d436f398f7142ab0c08f988f90))

- Update provider factory to use BaseSettings configuration ([`5b0410f`](https://github.com/awslabs/open-resource-broker/commit/5b0410fdbc349c4b2e968526646239b42823e561))

- Update provider query logic and DTO for machine_ids ([`d63dbf5`](https://github.com/awslabs/open-resource-broker/commit/d63dbf574b0c451372df69eb4f1e0e3638b002b3))

- Use handler factory for template generation ([`f7fe90b`](https://github.com/awslabs/open-resource-broker/commit/f7fe90b9f41bff8329e83f4df45b30f560f0f45d))

- Wire AWSValidationAdapter and validate_template_requirements into provisioning path ([`9f2d2e3`](https://github.com/awslabs/open-resource-broker/commit/9f2d2e370931dc227bb1aa973c076ec23a889ff6))

- Wire remaining REST endpoints — cancel, machines, sync param ([`9a276ba`](https://github.com/awslabs/open-resource-broker/commit/9a276bae219b9954eaa2a802bdf10155d105fb67))

### Performance Improvements

- Cache provider selection during batch processing ([`b4cba79`](https://github.com/awslabs/open-resource-broker/commit/b4cba7929cf033598720ccf0bd436573c25f50a1))

- Skip AWS client activation when all image specs are already resolved ([`0ca098a`](https://github.com/awslabs/open-resource-broker/commit/0ca098ae888f7d49e99d63e888048145a47eb5bd))

---

**Detailed Changes**: [v1.1.2...v1.2.0](https://github.com/awslabs/open-resource-broker/compare/v1.1.2...v1.2.0)

## v1.1.2 (2026-01-28)

### Bug Fixes

- Adding documentation on the history retrieval for individual EC2 instances. ([`c605fcd`](https://github.com/awslabs/open-resource-broker/commit/c605fcddb136a00c70e5b19aa201f07075fc675a))

- Adding terminate_req_instances.py to quickly terminate all relevant EC2s by name ([`12198e1`](https://github.com/awslabs/open-resource-broker/commit/12198e1ccf6c99fc21392928e2f3f0237a88cf52))

- Bandit errors and ruff errors ([`eca087c`](https://github.com/awslabs/open-resource-broker/commit/eca087ceaa50032bb4c27b760d0c9cd97c3cea02))

- Botocore_metrics.py now uses correct call to set_gauge metric ([`2b49092`](https://github.com/awslabs/open-resource-broker/commit/2b4909227de40c8fb2f67a2ce69f7e25330b0fa2))

- Default config was missing in system tests ([`56baf97`](https://github.com/awslabs/open-resource-broker/commit/56baf9749b8d688abfa2665a1133057b26b76e71))

- EC2 Fleet Instant now checks for errors and checks if there are no instances returned. Such requests marked as failed. ([`4cefd23`](https://github.com/awslabs/open-resource-broker/commit/4cefd23e468bee48bbced32290ba5474fe671c49))

- Removing code duplication and improving performance in onaws tests ([`a915481`](https://github.com/awslabs/open-resource-broker/commit/a9154812380a790b6af63809411a863ac3887a0f))

- Ruff errors ([`188a0b8`](https://github.com/awslabs/open-resource-broker/commit/188a0b80f45f054bf8861a957b2b26baafa935bd))

- Self.config: dict[str, Any] = {} was used without initialisation. Refactoring it out ([`ce8ac9a`](https://github.com/awslabs/open-resource-broker/commit/ce8ac9a4908b63dcac761ba27cf7ebe3b001ecc1))

### Chores

- **ci)(deps**: Bump actions/checkout in the github-actions group ([`74a77f8`](https://github.com/awslabs/open-resource-broker/commit/74a77f8b68d01917e98eb61160ff59155c9b120b))

---

**Detailed Changes**: [v1.1.1...v1.1.2](https://github.com/awslabs/open-resource-broker/compare/v1.1.1...v1.1.2)

## v1.1.1 (2026-01-21)

### Bug Fixes

- Remove hardcoded src prefix from package imports ([`25a93e3`](https://github.com/awslabs/open-resource-broker/commit/25a93e3a6873d9b138dfe022d14df204006d0070))

- Resolve workflow failures and improve consistency ([`521bb89`](https://github.com/awslabs/open-resource-broker/commit/521bb89d72a493d00a3139c886ec716bb43e214e))

### Chores

- **ci)(deps**: Bump the github-actions group across 1 directory with 6 updates ([`c360b4f`](https://github.com/awslabs/open-resource-broker/commit/c360b4fc0a89f4da4324945c32f47a9f9aa045a0))

- **deps)(deps-dev**: Update mkdocstrings requirement ([`c35c993`](https://github.com/awslabs/open-resource-broker/commit/c35c99379d7a25cf9eefe3da48461a660ed345b8))

- **deps)(deps-dev**: Update pytest requirement ([`e7783a5`](https://github.com/awslabs/open-resource-broker/commit/e7783a52c15c6e7153be96de953afc325f8df999))

---

**Detailed Changes**: [v1.1.0...v1.1.1](https://github.com/awslabs/open-resource-broker/compare/v1.1.0...v1.1.1)

## v1.1.0 (2026-01-21)

### Bug Fixes

- Add concurrency controls and improve workflow naming ([`10e9b89`](https://github.com/awslabs/open-resource-broker/commit/10e9b897d22b402d447d9ed3d8e91af25650fd82))

- Add critical path filtering to prevent unnecessary workflow runs ([`217f3b3`](https://github.com/awslabs/open-resource-broker/commit/217f3b38f38c33c91e95116ce2ed0917bfb7e3ee))

- Add missing self-references to workflow path triggers ([`677573a`](https://github.com/awslabs/open-resource-broker/commit/677573a1d57954662266bf3274091704c5e2367a))

- Add security scanning to release dependencies ([`5784722`](https://github.com/awslabs/open-resource-broker/commit/5784722b37bf04fa21f02aec595c4a1a39b3fd54))

- Add self-reference to changelog-validation workflow ([`385f7ff`](https://github.com/awslabs/open-resource-broker/commit/385f7ff9869eddb6b6c65c54642a7bddcf7fcf3c))

- Centralize environment variables in shared-config ([`61525d5`](https://github.com/awslabs/open-resource-broker/commit/61525d528afb35dab7a3e5ad6d1aaf843faaa3af))

- Complete cache standardization and workflow consistency ([`ba7a3db`](https://github.com/awslabs/open-resource-broker/commit/ba7a3db279dd9914176c5094a7ef4fb249473eba))

- Complete environment variable centralization ([`f129cac`](https://github.com/awslabs/open-resource-broker/commit/f129cac0bbecf811d189a24f2eec07b974ce5b59))

- Configure dynamic badge gist URLs ([`d1b3eb0`](https://github.com/awslabs/open-resource-broker/commit/d1b3eb07664ea9246ed1c2ddc6e5a9f2ae331ef1))

- Derive Python module name from PyPI package name for test-install ([`2a9024e`](https://github.com/awslabs/open-resource-broker/commit/2a9024ec09680f980c4450f9addbd75a998e341e))

- Improve CI/CD workflow efficiency and validation ([`8c5e2c2`](https://github.com/awslabs/open-resource-broker/commit/8c5e2c2778d49b25801e1718ce2d18f23162c481))

- Improve workflow security and reliability ([`c7cdb3c`](https://github.com/awslabs/open-resource-broker/commit/c7cdb3c490054d36febfa8462d549a2eb3bf0dc9))

- Make architecture validation and mypy checks optional with clearer names ([`8a93c0e`](https://github.com/awslabs/open-resource-broker/commit/8a93c0eabf0e7af49879e83a944acc1a87fc26f1))

- Make test report generation optional to prevent PR blocking ([`5242efd`](https://github.com/awslabs/open-resource-broker/commit/5242efdcb2e080f049f0ab66dfe2d38c8e5a54dd))

- Remove hardcoded Python version from cache-management ([`bcd9bf4`](https://github.com/awslabs/open-resource-broker/commit/bcd9bf44eb1ce9bf455dba1593ebe159609d28b3))

- Remove PyPI publishing from dev workflow, only publish to TestPyPI ([`6fc542f`](https://github.com/awslabs/open-resource-broker/commit/6fc542f58e822db5e37b266d8e1c8062f162b3ca))

- Remove unnecessary changelog validation on main branch pushes ([`88e614e`](https://github.com/awslabs/open-resource-broker/commit/88e614e3e4635a0c6fe51a5c4ad701e0869251bc))

- Replace custom test aggregation with proven GitHub Action ([`d231e94`](https://github.com/awslabs/open-resource-broker/commit/d231e943b377d379fdf373b8d40b0a49787e45c1))

- Resolve all workflow issues and clean up obsolete files ([`8d3f526`](https://github.com/awslabs/open-resource-broker/commit/8d3f526592d0a08838a27b200639593414e3e20c))

- Resolve shellcheck warnings in health-monitoring workflow ([`544e4d1`](https://github.com/awslabs/open-resource-broker/commit/544e4d16c3df8f22398db31054a3ed45739ddd4f))

- Resolve workflow validation errors ([`7d93e48`](https://github.com/awslabs/open-resource-broker/commit/7d93e48c1795cabcca3977bb3e090ff9d308b82e))

- Standardize action versions to latest stable ([`ba45127`](https://github.com/awslabs/open-resource-broker/commit/ba451278142575841d1c9497e82c68c380d1c8b3))

- Standardize artifact management policies ([`365566b`](https://github.com/awslabs/open-resource-broker/commit/365566b5105423440503c12a1b10c403db4df24d))

- TestPyPI dev version numbering ([`43a9eb1`](https://github.com/awslabs/open-resource-broker/commit/43a9eb179a630bcfa334f37356df97121006201b))

- Upgrade filelock to 3.20.3 to fix CVE-2025-68146 TOCTOU vulnerability ([`c618626`](https://github.com/awslabs/open-resource-broker/commit/c618626775d9f7bad645de56d8e0e60481512311))

- Use GitHub App token for semantic-release cross-workflow triggers ([`203bdcd`](https://github.com/awslabs/open-resource-broker/commit/203bdcd5fd99f41f3ec79518b42467850154f0ca))

- Use make targets for Python versions in container tag calculation ([`a3c8451`](https://github.com/awslabs/open-resource-broker/commit/a3c84518872dda9290a0c4e779544fc923077a18))

### Documentation

- Update CI/CD optimization tracking with accurate completion status ([`ffd306e`](https://github.com/awslabs/open-resource-broker/commit/ffd306e3f3a824a6f9c275e8392a78fc73448648))

- Update existing documentation for new CI/CD pipeline ([`7599b4a`](https://github.com/awslabs/open-resource-broker/commit/7599b4a1853be58e7d798b322e8d1c13973bd041))

- Update PyPI URLs and badges to orb-py ([`c5c577b`](https://github.com/awslabs/open-resource-broker/commit/c5c577bcf7c7211b0faae184e1f97612621c9d80))

### Features

- Add basic workflow health monitoring ([`eb7e4f7`](https://github.com/awslabs/open-resource-broker/commit/eb7e4f71cbc992a96a7c8bbcc8faafad46557fe3))

- Add basic workflow health monitoring ([`955adb1`](https://github.com/awslabs/open-resource-broker/commit/955adb16d9de8d9f2b1714dff73dba9522d29b83))

- Add dynamic health and advanced metrics badges ([`7666bcb`](https://github.com/awslabs/open-resource-broker/commit/7666bcb4215cff31785e1a755e0b895a1f4d7cac))

- Add orb_py namespace package for standard imports ([`1e28303`](https://github.com/awslabs/open-resource-broker/commit/1e283034bf69b0028f028658d125a88c1db8aaa0))

- Add status badges to README ([`2c8bae3`](https://github.com/awslabs/open-resource-broker/commit/2c8bae3ffa1b4c671479b74595e8a7d1d064522b))

- Improve CI/CD workflow reliability and add production pipeline ([`434b0e1`](https://github.com/awslabs/open-resource-broker/commit/434b0e15be82b4d07a3811d95043a6a00fba2f9a))

- Rename PyPI package to orb-py and refactor class names ([`b64a354`](https://github.com/awslabs/open-resource-broker/commit/b64a3542dd5a22c4597d539dcecea7ae121b192c))

---

**Detailed Changes**: [v1.0.0...v1.1.0](https://github.com/awslabs/open-resource-broker/compare/v1.0.0...v1.1.0)

## v1.0.0 (2026-01-06)

### Bug Fixes

- Add missing workflow permissions to resolve CodeQL alerts ([`bd5b0c2`](https://github.com/awslabs/open-resource-broker/commit/bd5b0c24b27e49490571951ab579df35606e6f10))

- Add missing workflow permissions to resolve CodeQL alerts ([`b581d78`](https://github.com/awslabs/open-resource-broker/commit/b581d781a6d1d88e9084ff2ca094c6706a83b242))

- Add release branch support to semantic-release configuration ([`b056aec`](https://github.com/awslabs/open-resource-broker/commit/b056aecbf1bbeac87714858e278eba946a5cd778))

- Add SBOM workflow with proper triggers and remove duplicate RC suggestion workflow ([`481de5b`](https://github.com/awslabs/open-resource-broker/commit/481de5ba796ec9cd16024cc38af699af0c64aecf))

- Add system dependencies for Python 3.14 lxml build ([`900c278`](https://github.com/awslabs/open-resource-broker/commit/900c2784e01e01a1576c24157b4f964e6ca4c85b))

- Complete workflow optimization and fix broken container matrix ([`726ae93`](https://github.com/awslabs/open-resource-broker/commit/726ae93696dae2f903a73f0033b9e1d027ac1a1b))

- Correct container push target in release publisher ([`c592af7`](https://github.com/awslabs/open-resource-broker/commit/c592af766fdb5c51bce35ad4868358ceff96748b))

- Correct syft installation command to use shell piping instead of arguments ([`7479aff`](https://github.com/awslabs/open-resource-broker/commit/7479aff0e3c1e48e931a7e7d6b43cc4cb8199dee))

- Correct urllib3 version requirement to >=2.6.0 ([`eecbbe3`](https://github.com/awslabs/open-resource-broker/commit/eecbbe3e4b8def5ece1582147493684d0ba0b4ee))

- Eliminate all 'secret' references to resolve CodeQL clear-text logging alert ([`80b97f1`](https://github.com/awslabs/open-resource-broker/commit/80b97f1300c13eaac187564b0005f3162d699142))

- Implement container tag calculation using make pattern ([`ad0d134`](https://github.com/awslabs/open-resource-broker/commit/ad0d134efbf4eb28770b4b102fe8ac8c0307ff58))

- Remove circular dependency in reusable-security workflow ([`884c3b8`](https://github.com/awslabs/open-resource-broker/commit/884c3b823d1252c32a532eee157b1bf97e261516))

- Remove duplicate Ruff checks from Professional Quality Standards ([`fc90501`](https://github.com/awslabs/open-resource-broker/commit/fc9050150d7dee770011284d085a2edbbc24fa07))

- Resolve all critical code quality violations blocking CI pipeline ([`cd0d74c`](https://github.com/awslabs/open-resource-broker/commit/cd0d74cdf0f7324da21383935dc54af3a24290e1))

- Resolve all critical unit test failures ([`bafb30f`](https://github.com/awslabs/open-resource-broker/commit/bafb30f8c8e4615d247e7bb842ccc9bc62b4b39d))

- Resolve code quality issues in CQRS tests ([`2a58b07`](https://github.com/awslabs/open-resource-broker/commit/2a58b0787f819c4cf7953de7b936aa0750071b8a))

- Resolve code quality violations in visualise.py ([`c2d3fc5`](https://github.com/awslabs/open-resource-broker/commit/c2d3fc5f5c09e0a7894d1ccf1499034144303e51))

- Resolve CodeQL clear-text logging alert by avoiding sensitive words in log messages ([`f8a9336`](https://github.com/awslabs/open-resource-broker/commit/f8a93360f3edc9f1b138767ca3fc0b661840bce9))

- Resolve config path detection during bootstrap ([`72fc9f9`](https://github.com/awslabs/open-resource-broker/commit/72fc9f9049b52e1046570826142927457128c213))

- Resolve critical CI failures ([`6342e72`](https://github.com/awslabs/open-resource-broker/commit/6342e726d6a8f2ed997bf36d6ef36b1cb9c6def9))

- Resolve I001 import sorting violation in asg_handler.py ([`43adcb7`](https://github.com/awslabs/open-resource-broker/commit/43adcb7a59c953e4b3348f51030d72b68cace682))

- Resolve I001 import sorting violation in CQRS test ([`d571030`](https://github.com/awslabs/open-resource-broker/commit/d571030e8b367a1be134359abc8dd87539493864))

- Resolve remaining ruff violations ([`d038de9`](https://github.com/awslabs/open-resource-broker/commit/d038de9b76da852fcfe484f175c6e648bedf49f7))

- Resolve security workflow permissions and container build platform issues ([`8f0270c`](https://github.com/awslabs/open-resource-broker/commit/8f0270cecc72a9d8a211d1df4f75ae0a915e05fc))

- Resolve Unicode regex overlapping ranges in CodeQL ([`58d870f`](https://github.com/awslabs/open-resource-broker/commit/58d870fe35285bfa4be6ab542df2af62f744c675))

- Restore complete Excel plotting functionality with complexity reduction ([`06f968b`](https://github.com/awslabs/open-resource-broker/commit/06f968b47fd1ad90a9d3a1cc9dc529bb8f4e3466))

- Rewrite CQRS pattern tests to use actual functionality ([`3123712`](https://github.com/awslabs/open-resource-broker/commit/31237126d32f07008c5c0c834512bff8fd9bbf4b))

- Semantic release should only build PyPI packages, not containers ([`2524767`](https://github.com/awslabs/open-resource-broker/commit/2524767472695c6bd4e37a09476505c795099ba9))

- Separate release workflows - semantic release only creates versions, containers handled by dedicated workflow ([`5140b6e`](https://github.com/awslabs/open-resource-broker/commit/5140b6efec7057cc4f4147f8e27ae178587e8e12))

- Set GHCR registry for container builds in semantic release ([`de90fe8`](https://github.com/awslabs/open-resource-broker/commit/de90fe889c9c3fe2e7d1f7c757f3eceb327e5ee7))

- Update GitHub Actions to latest stable versions ([`17261b2`](https://github.com/awslabs/open-resource-broker/commit/17261b21dd63b7f22fcde0495f0092fe47f39581))

- Update workflow dependencies to use calculate-tags job ([`320c175`](https://github.com/awslabs/open-resource-broker/commit/320c1759fab77f98b425ae6f0a3a0ce61fd5fd2e))

- Use dynamic matrix for all Python versions in container build ([`2a33640`](https://github.com/awslabs/open-resource-broker/commit/2a3364069a4a97454a89b65c3a48ec10675918b3))

- Use dynamic project name from .project.yml in security container script ([`9dc5ffd`](https://github.com/awslabs/open-resource-broker/commit/9dc5ffd10d2aa3f4c1a80cac1d6d6b9f5f6952db))

- Use dynamic Python version in SBOM workflow instead of hardcoded 3.11 ([`64a327d`](https://github.com/awslabs/open-resource-broker/commit/64a327d197fab0b83a6e8bd5567c2f00bd9a1a33))

- Use dynamic registry config from .project.yml instead of hardcoded values ([`02e1236`](https://github.com/awslabs/open-resource-broker/commit/02e123662b74afe124c28025296f7274b9dedb48))

### Chores

- **ci)(deps**: Bump the github-actions group across 1 directory with 6 updates ([`0659dcd`](https://github.com/awslabs/open-resource-broker/commit/0659dcd6fb42c67856b987cc6b2e17cf14b447ce))

### Documentation

- Add container build optimization implementation plan ([`833b9af`](https://github.com/awslabs/open-resource-broker/commit/833b9af820b32c41ecf4208060336cdff8be5ff2))

### Features

- Add release branch support to semantic-release configuration ([`61e5388`](https://github.com/awslabs/open-resource-broker/commit/61e5388c2918c783c4f95078232968316c0399b4))

- Add workflow job dependencies for better orchestration ([`1556a3b`](https://github.com/awslabs/open-resource-broker/commit/1556a3bfc9be34c8e2d63f6c0daf18bf3bf516fd))

- Auto-compute container matrix and set Python 3.14 as default ([`dc28a86`](https://github.com/awslabs/open-resource-broker/commit/dc28a8610228dd5fb8b702eac15d3a44c4a175e6))

- Comprehensive release system preparation for v1.0 ([`bb23657`](https://github.com/awslabs/open-resource-broker/commit/bb2365745a703a952fc8acfee15c75b500890747))

- Consolidate installation system with consistent feedback ([`cc64915`](https://github.com/awslabs/open-resource-broker/commit/cc64915f57e985deb9682b8dacaff647b0531c10))

- Drop Python 3.9 support, add Python 3.14 support ([`0a2f990`](https://github.com/awslabs/open-resource-broker/commit/0a2f99047bedfaa9b3c2cfa23d8b44fde7e4c6ed))

- Implement complete container build optimization ([`8f092a6`](https://github.com/awslabs/open-resource-broker/commit/8f092a67b52477d7ed3d37aa6e2583470bf4bd41))

- Implement config path auto-detection in entry point ([`657f4bd`](https://github.com/awslabs/open-resource-broker/commit/657f4bd39f5f1e279b0c1c865930865a67dff207))

- Implement container matrix optimization and smart caching ([`0c4cc01`](https://github.com/awslabs/open-resource-broker/commit/0c4cc0181fda6af3a87a62123b88958a76f07080))

- Implement proper build-scan-push container workflow ([`a1865db`](https://github.com/awslabs/open-resource-broker/commit/a1865dbe3b95bde917ad244d6c7402adcc7456ed))

- Prepare for 1.0 stable release ([`e62abcc`](https://github.com/awslabs/open-resource-broker/commit/e62abcc823771f851f3a43627260e66252531f18))

- Prepare for v1.0.0 release ([`9d3577c`](https://github.com/awslabs/open-resource-broker/commit/9d3577c5aa9baba2cdefd3e8448196ef6348ca4e))

- Restructure CI/CD workflows with proper separation ([`568d1b1`](https://github.com/awslabs/open-resource-broker/commit/568d1b19ca4ce9fa4a8566126229053246f38de9))

---

**Detailed Changes**: [v0.2.3...v1.0.0](https://github.com/awslabs/open-resource-broker/compare/v0.2.3...v1.0.0)

## [v0.1.0](https://github.com/awslabs/open-resource-broker/releases/tag/v0.1.0) - 2025-09-04

<small>[Compare with v0.1.0rc0](https://github.com/awslabs/open-resource-broker/compare/v0.1.0rc0...v0.1.0)</small>

### Features

- integrate comprehensive release management and notes enhancements ([207203b](https://github.com/awslabs/open-resource-broker/commit/207203b414f2649e68a80711d281f656e723c2a1) by Flamur Gogolli).
- improve release notes with smart formatting ([41bd499](https://github.com/awslabs/open-resource-broker/commit/41bd499fe16beb58680c0d4c769b6a889a127158) by Flamur Gogolli).
- migrate to git-changelog with proper command-line integration ([87ee1b1](https://github.com/awslabs/open-resource-broker/commit/87ee1b160ae4c1c0e5f0751fdce8cee32fb7f00c) by Flamur Gogolli).
- reorganize specs for proper packaging and logical structure ([99d3b24](https://github.com/awslabs/open-resource-broker/commit/99d3b24e5b14a4d8872813d544c38d99b8a0ca2d) by Flamur Gogolli).
- parameterize all remaining hardcoded references ([29de0ed](https://github.com/awslabs/open-resource-broker/commit/29de0ed4443d0353335e89230f37af64a4489a14) by Flamur Gogolli).
- consolidate fallback system to single source of truth ([98545e6](https://github.com/awslabs/open-resource-broker/commit/98545e6fad06004f4ed2cb5d81b715ada752188e) by Flamur Gogolli).
- parameterize author/vendor using centralized .project.yml config ([c35882e](https://github.com/awslabs/open-resource-broker/commit/c35882eb10750ba73b70f35eef326b4b15e02f2f) by Flamur Gogolli).
- add SKIP_BUILD flag to release system ([4d8a19d](https://github.com/awslabs/open-resource-broker/commit/4d8a19de1ebc838297da746b78ad99dd7136ae50) by Flamur Gogolli).
- comprehensive version normalization and release system ([0b0006a](https://github.com/awslabs/open-resource-broker/commit/0b0006aed3310e242e440702844adaeae837b295) by Flamur Gogolli).
- add comprehensive version normalization system ([c426765](https://github.com/awslabs/open-resource-broker/commit/c426765872336052a67b294f6a95ba77772e21d0) by Flamur Gogolli).
- implement automated release system with scheduled workflows ([91eaa2d](https://github.com/awslabs/open-resource-broker/commit/91eaa2dee77ecbf60bdd5d5bcdf85cc4611da810) by Flamur Gogolli).
- implement comprehensive release management system ([3f4b61d](https://github.com/awslabs/open-resource-broker/commit/3f4b61d9d499f615e10a33f8084a44224a667863) by Flamur Gogolli).
- add automatic container registry cleanup ([0aaf62d](https://github.com/awslabs/open-resource-broker/commit/0aaf62d1d1eb80f709a37c4c010f7499521d34f9) by Flamur Gogolli).
- improve build process and fix CI test configuration ([73347c6](https://github.com/awslabs/open-resource-broker/commit/73347c6226411d1964ba09936bd1ca53660ad212) by Flamur Gogolli).
- Rename HF-specific function to be scheduler-agnostic ([b53161a](https://github.com/awslabs/open-resource-broker/commit/b53161a7becae871f4a40751eb913be1f1691e8c) by Flamur Gogolli).
- Implement clean dependency injection for scheduler directory resolution ([c7b94f1](https://github.com/awslabs/open-resource-broker/commit/c7b94f1e54b089668339296af1a073217c89e2e5) by Flamur Gogolli).
- Complete removal of HF_* environment variable hardcoding ([6cea8be](https://github.com/awslabs/open-resource-broker/commit/6cea8be55aa93eaf86e6479dfe3b312ccf9dd86c) by Flamur Gogolli).
- Complete removal of HF_* hardcoding from config loader ([8798bc9](https://github.com/awslabs/open-resource-broker/commit/8798bc93ad94085790d2acd93404279b570dabb1) by Flamur Gogolli).
- Remove remaining HF_* hardcoding from generic components ([d119adb](https://github.com/awslabs/open-resource-broker/commit/d119adb4d2c40c42680f4ef41e9bee2a7357bb79) by Flamur Gogolli).
- Add scheduler port methods for config/logs directories ([84ecf20](https://github.com/awslabs/open-resource-broker/commit/84ecf203d943378c47ea571686aa79d33d0c2ab3) by Flamur Gogolli).
- Replace hardcoded env vars with scheduler port pattern in config loader ([c39bd39](https://github.com/awslabs/open-resource-broker/commit/c39bd396253ab61034d46c8bf134505a0687b0cb) by Flamur Gogolli).
- make container health check fully configurable via environment variables ([1854817](https://github.com/awslabs/open-resource-broker/commit/18548170a80ba851035e826842a5548205eb02d9) by Flamur Gogolli).
- centralize version generation in get-config action ([6946400](https://github.com/awslabs/open-resource-broker/commit/6946400585b9d3cdf4e71411c6cbdc676fac27db) by Flamur Gogolli).
- enhance setup-uv-cached to install dependencies on cache miss ([06b3430](https://github.com/awslabs/open-resource-broker/commit/06b3430714c0116120bbc9df192490e3c17997ff) by Flamur Gogolli).
- complete systematic workflow standardization ([b6725bd](https://github.com/awslabs/open-resource-broker/commit/b6725bdec06ba1754535d4ea62e0977aa3ab3658) by Flamur Gogolli).
- complete workflow optimization implementation ([88f93e5](https://github.com/awslabs/open-resource-broker/commit/88f93e550eb9b6a081c3188c1df676788266ad2f) by Flamur Gogolli).
- add UV caching to ci.yml jobs ([3519d6e](https://github.com/awslabs/open-resource-broker/commit/3519d6eaa0c867ccca6a76b420008b97b679bee2) by Flamur Gogolli).
- implement unified versioning and optimize CI dependency caching ([4892a48](https://github.com/awslabs/open-resource-broker/commit/4892a4868cabc329e888f5dd77980005d2314d11) by Flamur Gogolli).
- optimize CI workflow with dependency caching and fix test dependencies ([a8b0335](https://github.com/awslabs/open-resource-broker/commit/a8b0335e6caa3a0027421003cff99f7a2f8f6802) by Flamur Gogolli).
- Add act support for local GitHub Actions execution ([5c6c886](https://github.com/awslabs/open-resource-broker/commit/5c6c88623711d6c92593b9adafb9fe62c93e4ef3) by Flamur Gogolli).
- Update actionlint validation for new GitHub Actions structure ([761d10b](https://github.com/awslabs/open-resource-broker/commit/761d10b8005067ac3dbfe8104ea479efb6c68f6e) by Flamur Gogolli).
- Expand workflow validation to cover all GitHub YAML files ([b43d54b](https://github.com/awslabs/open-resource-broker/commit/b43d54b2d93725f2836a2efaa677ed17e0b6d48a) by Flamur Gogolli).
- Add --quiet flags to reduce verbose output in Makefile targets ([49edb12](https://github.com/awslabs/open-resource-broker/commit/49edb121c9f40389279dbd48e5a542cd7f855a92) by Flamur Gogolli).
- Complete workflow consolidation and standardization ([14e1c05](https://github.com/awslabs/open-resource-broker/commit/14e1c05675be6ca24f2ab745a72b45a5363df8f5) by Flamur Gogolli).
- Complete Ruff migration and enhanced test dispatcher ([6f3ced1](https://github.com/awslabs/open-resource-broker/commit/6f3ced120c371f03b124aaa9b233e4c65d5dbeae) by Flamur Gogolli).
- implement two-mode merge system for native specifications ([c840aa6](https://github.com/awslabs/open-resource-broker/commit/c840aa622d3d3ae64d275a20d4a68a0fa9dc3f00) by Flamur Gogolli).
- standardize resource naming across all AWS handlers ([9159ec0](https://github.com/awslabs/open-resource-broker/commit/9159ec0cf4c86a9871044e4cf8a81e7726148744) by Flamur Gogolli).
- add post-creation tagging support to AWS handlers ([0c5e90b](https://github.com/awslabs/open-resource-broker/commit/0c5e90b2fb877535be97c9c7e284f573c72ffb01) by Flamur Gogolli).
- extend AWSOperations with comprehensive tagging capabilities ([b140f71](https://github.com/awslabs/open-resource-broker/commit/b140f71ae40df0b70f16975f13095c466b4fc04a) by Flamur Gogolli).
- add instance TagSpecifications to EC2Fleet and SpotFleet templates ([4ca0188](https://github.com/awslabs/open-resource-broker/commit/4ca01886c9b28925c7def2d3358f6f00ecc2d00d) by Flamur Gogolli).
- fix tests and documentation for standardized context preparation ([f0599e0](https://github.com/awslabs/open-resource-broker/commit/f0599e031905f64b74bf06d28080872b71338ee3) by Flamur Gogolli).
- standardize handler context preparation and fix data duplication ([b1c3559](https://github.com/awslabs/open-resource-broker/commit/b1c3559497b13e3f9bf1b856aaf2883c6bbb500e) by Flamur Gogolli).
- add native spec configuration foundation ([7204e16](https://github.com/awslabs/open-resource-broker/commit/7204e16b81dc78215df8dbffc7af4431addbd610) by Flamur Gogolli).
- add py.typed markers for mypy type checking ([be8349a](https://github.com/awslabs/open-resource-broker/commit/be8349a13b3d204b635b416c99f554c117b9c310) by Flamur Gogolli).
- optimize container build process ([3f868d2](https://github.com/awslabs/open-resource-broker/commit/3f868d2a712f258b9678432c03a7306fc73f0e29) by Flamur Gogolli).
- add container comment triggers with version alignment ([2f5bb66](https://github.com/awslabs/open-resource-broker/commit/2f5bb66eb3ddf4dbbb31a00812ed61c18edcfa07) by Flamur Gogolli).
- add PR comment triggers for CI/CD workflows ([96fb6bb](https://github.com/awslabs/open-resource-broker/commit/96fb6bbe6d93c1046bd6b3dafbd8e7adb549efa6) by Flamur Gogolli).
- update AWS Context field to use proper AWS format ([a97edf7](https://github.com/awslabs/open-resource-broker/commit/a97edf7d2cbc80b35834bd4593a00aa7d8767433) by Flamur Gogolli).
- add AWS Context field support for EC2 Fleet, ASG, and Spot Fleet ([685923f](https://github.com/awslabs/open-resource-broker/commit/685923f21769b89b7caa0680e9924e51cfc2352a) by Flamur Gogolli).
- add shellcheck validation to validate-workflows.yml ([492e088](https://github.com/awslabs/open-resource-broker/commit/492e0888e7e9d1361b54fcddbe681fe956867566) by Flamur Gogolli).
- create dedicated validation scripts for shell and actionlint ([aebd731](https://github.com/awslabs/open-resource-broker/commit/aebd731ce9be72ce86a4477f04a299afbb18de2f) by Flamur Gogolli).
- add actionlint and shellcheck validation tools ([3572107](https://github.com/awslabs/open-resource-broker/commit/35721070e6d82540b5740e0a878e8f4ba2d46853) by Flamur Gogolli).
- enhance workflow validation to catch YAML syntax issues ([cd6714c](https://github.com/awslabs/open-resource-broker/commit/cd6714ca9ffb4d642c438c89cdb6546c589e907b) by Flamur Gogolli).
- complete package structure refactoring ([44111a5](https://github.com/awslabs/open-resource-broker/commit/44111a5ffbcaea2eacecc95a47cc6ba86464c1e0) by Flamur Gogolli).
- complete metadata centralization to .project.yml ([c1588b0](https://github.com/awslabs/open-resource-broker/commit/c1588b0837fdfaf87dfc779d60eb1a7a47f56f2b) by Flamur Gogolli).
- optimize Dockerfile for wheel-based builds and multi-architecture support ([2087259](https://github.com/awslabs/open-resource-broker/commit/2087259c985d49390e8dc37c8073b29a71e35b4c) by Flamur Gogolli).
- consolidate Makefile and add comprehensive dev tools ([881fa9f](https://github.com/awslabs/open-resource-broker/commit/881fa9fb4cd224d24720e891aec56ef0f00bb238) by Flamur Gogolli).
- add alphabetical sorting within help sections ([a9a2811](https://github.com/awslabs/open-resource-broker/commit/a9a281173dc19a8ec1804cff2175db894dbbd30a) by Flamur Gogolli).
- implement dynamic section-based help system ([cdbdf57](https://github.com/awslabs/open-resource-broker/commit/cdbdf57bd7af752c5457bcc70621c511e4771597) by Flamur Gogolli).
- organize make help output with logical groups and sorting ([08e795a](https://github.com/awslabs/open-resource-broker/commit/08e795a6c2ce54e102eff51a64b9f429d04bbc41) by Flamur Gogolli).
- add multiple resource_ids handling to Spot Fleet and ASG handlers ([aca2428](https://github.com/awslabs/open-resource-broker/commit/aca2428c0e22050e9dd58ef1ecd87067b5056b46) by Flamur Gogolli).
- comprehensive architectural consistency and violation fixes ([44a35c6](https://github.com/awslabs/open-resource-broker/commit/44a35c6b859ba0b00c4b84b4d3bc0c92a963b3c0) by Flamur Gogolli).
- implement domain port consistency across all architectural patterns ([d6853b7](https://github.com/awslabs/open-resource-broker/commit/d6853b73bb95ac48ae22da74228f294663c07b77) by Flamur Gogolli).
- transform system to async-first architecture ([b0f69f3](https://github.com/awslabs/open-resource-broker/commit/b0f69f3434132c0b8ae032671ce91da579102249) by Flamur Gogolli).
- pure dynamic CLI formatters - eliminate all hardcoded field mappings ([9c50dbd](https://github.com/awslabs/open-resource-broker/commit/9c50dbd38a7ee3be160c5913184ddc81bd4a20a7) by Flamur Gogolli).
- clean camelCase architecture - scheduler strategies handle field mapping, CLI formatters are pure presentation ([598f315](https://github.com/awslabs/open-resource-broker/commit/598f3156a4f182d16f5da21c7614806866144bc7) by Flamur Gogolli).
- consistent strategy/registry/factory pattern across all components ([aeea7ca](https://github.com/awslabs/open-resource-broker/commit/aeea7ca3f59db3d5d79a9eb02ec27ac9fc365bb1) by Flamur Gogolli).
- add caching to ProviderSelectionService to reduce redundant calls ([4d96689](https://github.com/awslabs/open-resource-broker/commit/4d96689b53457fcaa29050437be4bc8ef5b13823) by Flamur Gogolli).
- update AWS client to use provider selection service for profile loading ([3acfc77](https://github.com/awslabs/open-resource-broker/commit/3acfc775e2124c2af9d30b8d5d12bc8257b5b1b8) by Flamur Gogolli).
- proper provider selection architecture to replace hardcoded [0] usage ([8920f5f](https://github.com/awslabs/open-resource-broker/commit/8920f5f6bbec89b773be2d6544d64ad550c6da97) by Flamur Gogolli).
- enhance quality check with noqa support and fix cloud provider references ([d3db683](https://github.com/awslabs/open-resource-broker/commit/d3db683916db98d275dc3919b495b2b1950cf787) by Flamur Gogolli).
- consolidate build/test pipeline with centralized environment handling (proper) ([6ccbe7f](https://github.com/awslabs/open-resource-broker/commit/6ccbe7faea44d86879081eca321456043e894d29) by Flamur Gogolli).
- comprehensive CI/pre-commit alignment ([5776ece](https://github.com/awslabs/open-resource-broker/commit/5776ece4ff3faa5ed33a3ebb59e620d0c2060cd2) by Flamur Gogolli).
- convert dev scripts to Python with progress feedback ([998ce72](https://github.com/awslabs/open-resource-broker/commit/998ce72a4394b1ff7b109d3e54d16db38e1ae153) by Flamur Gogolli).
- create flexible whitespace cleanup script ([aae53dd](https://github.com/awslabs/open-resource-broker/commit/aae53dd4a26acef25513bbd9c173c2f59a517e2d) by Flamur Gogolli).
- add auto-format hook to prevent formatting issues ([0556d70](https://github.com/awslabs/open-resource-broker/commit/0556d704b4cdcbe0bd0752904d394f580447f939) by Flamur Gogolli).
- align pre-commit warning-only with workflow continue-on-error settings ([ddb6cb5](https://github.com/awslabs/open-resource-broker/commit/ddb6cb5b32f1293bbef1ceee4f4c5d8162166a34) by Flamur Gogolli).
- add essential formatting checks to pre-commit and fix formatting ([0ac237b](https://github.com/awslabs/open-resource-broker/commit/0ac237b7db3fb19e9e64b17a3ea9d90b021709ed) by Flamur Gogolli).
- add standalone workflow YAML validation ([ab5a29a](https://github.com/awslabs/open-resource-broker/commit/ab5a29a4613900c674c40ea2b7125c28658d60c1) by Flamur Gogolli).
- create proper script and Makefile target for secrets detection ([0691c5f](https://github.com/awslabs/open-resource-broker/commit/0691c5ff151dd20c99d947170f058b1fc9af5520) by Flamur Gogolli).
- add debug and extended modes to pre-commit check script ([9c779bd](https://github.com/awslabs/open-resource-broker/commit/9c779bd588ad9c4d24739916a95f2f1e3f255cf0) by Flamur Gogolli).
- add warning-only support for pre-commit checks ([b32264f](https://github.com/awslabs/open-resource-broker/commit/b32264f19fa3d9fc6e56eae44d415ae49d680914) by Flamur Gogolli).
- consolidate pre-commit hooks to use Makefile targets as single entry point ([d1038a8](https://github.com/awslabs/open-resource-broker/commit/d1038a842c98d9ddbcb2101143a137cca80e9927) by Flamur Gogolli).
- add workflow validation and pre-commit check scripts ([b88af4e](https://github.com/awslabs/open-resource-broker/commit/b88af4e4eb5dc3157612810b409601b00deea4ce) by Flamur Gogolli).
- remove hardcoded Python versions from docs and test-matrix workflows ([2b04d50](https://github.com/awslabs/open-resource-broker/commit/2b04d5076e563be522fd5fc8543e29bb56fcb13d) by Flamur Gogolli).
- consolidate version management into single _package.py ([ed68700](https://github.com/awslabs/open-resource-broker/commit/ed68700ad500cbb3ca4ec506c709dec15d64f4c8) by Flamur Gogolli).
- centralize hardcoded values using Makefile as single source of truth ([c70062f](https://github.com/awslabs/open-resource-broker/commit/c70062fe7e1554f8c004d049462415cf51035835) by Flamur Gogolli).
- establish Makefile as single source of truth for Python version across all workflows ([680449a](https://github.com/awslabs/open-resource-broker/commit/680449a89d425e150e7b9f2a802ce1e578dede90) by Flamur Gogolli).
- fix Dockerfile and add container build/publish workflow ([92c3fa3](https://github.com/awslabs/open-resource-broker/commit/92c3fa3e8d22045114b1b924f42e0e8409019883) by Flamur Gogolli).
- make CI documentation targets work in both venv and system-wide environments ([d946e2f](https://github.com/awslabs/open-resource-broker/commit/d946e2f5511facd87320afd2f7a2d561b04c011d) by Flamur Gogolli).
- implement mike-based versioned documentation system ([5b7cb6f](https://github.com/awslabs/open-resource-broker/commit/5b7cb6ffb90b8428131cb4dc88581bbc9791abc9) by Flamur Gogolli).
- add continue-on-error flags to test-matrix.yml workflow ([01f06e1](https://github.com/awslabs/open-resource-broker/commit/01f06e152d1c365f50f7dd851cc35e0bdcd0d6cc) by Flamur Gogolli).
- add continue-on-error flags for quality checks and tests ([5450cf1](https://github.com/awslabs/open-resource-broker/commit/5450cf110edf77f49a1104d486d242afcdda0a84) by Flamur Gogolli).
- add Python 3.13 support across all workflows and documentation ([9b058c1](https://github.com/awslabs/open-resource-broker/commit/9b058c138b41b199caf475a02ff0b4440f1c6932) by Flamur Gogolli).
- comprehensive improvements to CI/CD and documentation ([100b1c4](https://github.com/awslabs/open-resource-broker/commit/100b1c478393b7711f9611d66da00c9d43e3d258) by Flamur Gogolli).
- add architecture compliance validation script ([a96aac6](https://github.com/awslabs/open-resource-broker/commit/a96aac6b7ca8d8c29f48c061ebefb25991852a48) by Flamur Gogolli).
- improve CI check script with temp file output and apply Black formatting ([0ab801d](https://github.com/awslabs/open-resource-broker/commit/0ab801d6a7273d5bc2fca03d9c3588559e6b29f0) by Flamur Gogolli).
- add complexity checking and update CI configuration ([2835368](https://github.com/awslabs/open-resource-broker/commit/2835368392f78faea92a05844206a7c3410c3a0e) by Flamur Gogolli).

### Bug Fixes

- use only Makefile targets in changelog workflow ([c2e2fc8](https://github.com/awslabs/open-resource-broker/commit/c2e2fc8cc78dbce3b4d043964538bb0cc3ea0b9c) by Flamur Gogolli).
- remove unsupported --output flag from changelog workflow ([1e41dfd](https://github.com/awslabs/open-resource-broker/commit/1e41dfdfd615c9211b2865c7b7f379529d804078) by Flamur Gogolli).
- resolve remaining shellcheck issues in release scripts ([0c49c9f](https://github.com/awslabs/open-resource-broker/commit/0c49c9fea8140071b57d58a173e2b4d66ccbe4e3) by Flamur Gogolli).
- resolve shellcheck issues in changelog.yml ([0d79d22](https://github.com/awslabs/open-resource-broker/commit/0d79d22c407c47999d6c4cb7e4b7716f6a6cbbc5) by Flamur Gogolli).
- exclude CHANGELOG.md from hyperbolic terms check and add missing docstrings ([76807bb](https://github.com/awslabs/open-resource-broker/commit/76807bb1c0ab2aed73da5dd5fe34e9ca999d0bb5) by Flamur Gogolli).
- resolve workflow configuration and quality issues ([8a4eb27](https://github.com/awslabs/open-resource-broker/commit/8a4eb278b272e62a72a6b1cb1498ced1b351d7b1) by Flamur Gogolli).
- resolve code quality and workflow issues ([bd8fc35](https://github.com/awslabs/open-resource-broker/commit/bd8fc352d375ee8d7571eb539f16df2ebddd557b) by Flamur Gogolli).
- auto-calculate Python min_version from versions array ([1dcd52f](https://github.com/awslabs/open-resource-broker/commit/1dcd52f73ade6179319bc1dd2afffba78c66df23) by Flamur Gogolli).
- use existing setup.py for historical builds instead of creating conflicts ([ac3f44e](https://github.com/awslabs/open-resource-broker/commit/ac3f44e7ef0d9568fe83d6c95eeb31dfe9c87b79) by Flamur Gogolli).
- add build cleanup and handle conflicting build systems ([56477a1](https://github.com/awslabs/open-resource-broker/commit/56477a134ff79f03f06c3f82222fe82220bf3089) by Flamur Gogolli).
- show full commit contents in release notes and handle historical project structures ([e26c6e6](https://github.com/awslabs/open-resource-broker/commit/e26c6e69de8706f172f3457498cce3faa4747c11) by Flamur Gogolli).
- generate proper incremental release notes ([9661718](https://github.com/awslabs/open-resource-broker/commit/966171832933b66a96a63015e20ab7bd499d102a) by Flamur Gogolli).
- prevent GitHub auto-generated release notes ([086e5ba](https://github.com/awslabs/open-resource-broker/commit/086e5ba4b5cee603ba43f8ee80a1858ce24a5449) by Flamur Gogolli).
- improve backfill and historical build systems ([701114a](https://github.com/awslabs/open-resource-broker/commit/701114a2e40dd8caca647a42625c0938ae482d21) by Flamur Gogolli).
- include changelog makefile and add delete release script ([efb49f4](https://github.com/awslabs/open-resource-broker/commit/efb49f464ed3eb54bfd2f22b33b2005432093229) by Flamur Gogolli).
- update config.example.json to match default_config.json structure ([7eb7161](https://github.com/awslabs/open-resource-broker/commit/7eb71617756617c0a926c8712ad53b7bc3cd5588) by Flamur Gogolli).
- use run-tool function consistently for Python execution ([a545ba5](https://github.com/awslabs/open-resource-broker/commit/a545ba5b4d8d072ed2d7843c3c0f1ea00a524bdc) by Flamur Gogolli).
- update .PHONY declaration to include all public targets ([872a5cf](https://github.com/awslabs/open-resource-broker/commit/872a5cf32a7dd3df4fe9d4f8fdbf30d9ec3715e6) by Flamur Gogolli).
- make _get_from_package_metadata() return complete config structure ([1cc0c6b](https://github.com/awslabs/open-resource-broker/commit/1cc0c6b3d045e5f931960b223e0818848d2ea072) by Flamur Gogolli).
- remove duplicate MIN_PYTHON_VERSION key in generate_pyproject.py ([5d583fe](https://github.com/awslabs/open-resource-broker/commit/5d583fec6ff43cf93a399ca42d8cf31c403e4aec) by Flamur Gogolli).
- make generate_pyproject.py independent of _package.py to resolve CI issue ([161d9f6](https://github.com/awslabs/open-resource-broker/commit/161d9f64a54d69482388f91fb517bc030a5c72d9) by Flamur Gogolli).
- update test assertion for improved fallback description ([e1ec4b9](https://github.com/awslabs/open-resource-broker/commit/e1ec4b9c954ebbd694b575342530edce61b0b26b) by Flamur Gogolli).
- parameterize remaining hardcoded license and improve fallbacks ([9332b59](https://github.com/awslabs/open-resource-broker/commit/9332b5933d3e375507cd1fefeaa1851f3c9ef468) by Flamur Gogolli).
- standardize license to Apache-2.0 in API documentation ([54232ec](https://github.com/awslabs/open-resource-broker/commit/54232ecda902e35d761edcf7d9a4d242cf360bef) by Flamur Gogolli).
- simplify container cleanup regex to keep all release types ([2a4f46b](https://github.com/awslabs/open-resource-broker/commit/2a4f46b323824883a78f26ce1d274ad0439a34ff) by Flamur Gogolli).
- add required OCI labels and fix container cleanup regex ([d506b5a](https://github.com/awslabs/open-resource-broker/commit/d506b5a166378c26425013f35311f29d68bcd913) by Flamur Gogolli).
- align container workflow with unified versioning system ([ab0e939](https://github.com/awslabs/open-resource-broker/commit/ab0e9399153547cbcdf2744889063cc693c38313) by Flamur Gogolli).
- replace hyperbolic term 'Unified' with descriptive version description ([ffbfaea](https://github.com/awslabs/open-resource-broker/commit/ffbfaea74dfa38d813290f41295bea2ab76781ee) by Flamur Gogolli).
- restore correct base version to 0.1.0 ([164dd81](https://github.com/awslabs/open-resource-broker/commit/164dd81a9acc4e6e4ab6a080292ac52ef935c35e) by Flamur Gogolli).
- remove redundant version conversion in container build script ([f397637](https://github.com/awslabs/open-resource-broker/commit/f3976378c7090f6b4391916d314b4278f82446fd) by Flamur Gogolli).
- implement PEP 440 compliant version normalization ([4061178](https://github.com/awslabs/open-resource-broker/commit/406117854e773ccca5253b47e86ba6afcf794fe2) by Flamur Gogolli).
- use existing VERSION environment variable in build target ([8a6a273](https://github.com/awslabs/open-resource-broker/commit/8a6a2730c1a338fd303bb8c9afba73a2d1f76535) by Flamur Gogolli).
- prevent VERSION environment variable override in generate-pyproject ([71c615e](https://github.com/awslabs/open-resource-broker/commit/71c615ea292cca609a2bd49e65d237241621583d) by Flamur Gogolli).
- show dependency installation output when not in quiet mode ([c930bc5](https://github.com/awslabs/open-resource-broker/commit/c930bc5c0d26080216b1b6f1f41ac296740c3552) by Flamur Gogolli).
- update container cleanup regex to preserve Python version tags ([eef49fe](https://github.com/awslabs/open-resource-broker/commit/eef49fe7da453b653ffdecb9e9a4bb0f60dbe297) by Flamur Gogolli).
- build packages from current commit for backfill releases ([174d573](https://github.com/awslabs/open-resource-broker/commit/174d57375008a640cc88019f0acff11cdc50e1e6) by Flamur Gogolli).
- remove duplicate code causing syntax error in release_creator.sh ([02eb196](https://github.com/awslabs/open-resource-broker/commit/02eb1966f3f26ce239155e8f23fe9f324ab06873) by Flamur Gogolli).
- improve overlap protection for backfill releases ([c757404](https://github.com/awslabs/open-resource-broker/commit/c757404c0d7fa7cfcc43f84b08c00bb83309fab2) by Flamur Gogolli).
- remove emoji from release notes generation ([05ffe01](https://github.com/awslabs/open-resource-broker/commit/05ffe016bd4d0285adbedf37998e518815d88221) by Flamur Gogolli).
- remove emoji from release success message ([439b153](https://github.com/awslabs/open-resource-broker/commit/439b153d6b04a7400e40a1bbb13cba5f37000f70) by Flamur Gogolli).
- skip final confirmation in backfill mode ([3b425d3](https://github.com/awslabs/open-resource-broker/commit/3b425d3c13cdd231869662220db528c9f8580422) by Flamur Gogolli).
- skip branch confirmation in backfill mode ([2dddaaa](https://github.com/awslabs/open-resource-broker/commit/2dddaaa7cd2f95945d2c9c59661a6576e4704e79) by Flamur Gogolli).
- add proper logging and force flag support to release scripts ([d086052](https://github.com/awslabs/open-resource-broker/commit/d0860528e7dd03823a8428dee149241839353e8e) by Flamur Gogolli).
- remove emojis from automated release workflows ([7ec04da](https://github.com/awslabs/open-resource-broker/commit/7ec04da475866881ee6d0f90c081810432873ee1) by Flamur Gogolli).
- resolve shellcheck issues in RC analysis script ([fa7cb37](https://github.com/awslabs/open-resource-broker/commit/fa7cb370e0268560b6190cbe609d1d103aef5ce9) by Flamur Gogolli).
- resolve workflow validation issues in automated release system ([15fc2a3](https://github.com/awslabs/open-resource-broker/commit/15fc2a3ad308ae050683b5839d5299b4f3302b5f) by Flamur Gogolli).
- replace hyperbolic language in releases documentation ([6e917d2](https://github.com/awslabs/open-resource-broker/commit/6e917d2b8f966596f8d5cc0dda5257a7e642927e) by Flamur Gogolli).
- add required permissions to security workflow jobs ([b3bd2a4](https://github.com/awslabs/open-resource-broker/commit/b3bd2a475f8ed90d67cc1d8c924380a5c51b1edf) by Flamur Gogolli).
- resolve shellcheck warnings in release scripts ([bb2838b](https://github.com/awslabs/open-resource-broker/commit/bb2838b6f368db8d38c87c40f5edd48b6fa0d023) by Flamur Gogolli).
- resolve hanging interactive prompts in release scripts ([395808f](https://github.com/awslabs/open-resource-broker/commit/395808f2a8035d95480f2719aa7e2bb5266c6247) by Flamur Gogolli).
- bulletproof continue-on-error for tests ([48668ef](https://github.com/awslabs/open-resource-broker/commit/48668ef7a6eef0a487d451b965bda8ed51bc8464) by Flamur Gogolli).
- correct import paths in test_native_spec_package_context.py ([0ae455d](https://github.com/awslabs/open-resource-broker/commit/0ae455d667e58b8c34978339eb927175122f800b) by Flamur Gogolli).
- correct CI continue-on-error and remove redundant VERSION env var ([376c3f8](https://github.com/awslabs/open-resource-broker/commit/376c3f8f2d39d3e7c69974e9565bf016307bb0ef) by Flamur Gogolli).
- Pass config_manager parameter through _load_config_file method chain ([aa9cac2](https://github.com/awslabs/open-resource-broker/commit/aa9cac20f58adf23c22159c29e385794274b1088) by Flamur Gogolli).
- Replace union type syntax (|) with Optional for Python 3.9 compatibility ([606018b](https://github.com/awslabs/open-resource-broker/commit/606018b1b2ca02d67d9b68ed8b73a9c8d1006220) by Flamur Gogolli).
- add missing conditional checks to security workflow jobs ([1c72400](https://github.com/awslabs/open-resource-broker/commit/1c724007b404b025e2d761120b3407b6931a64ce) by Flamur Gogolli).
- improve container health check script with better error handling and longer timeout ([3ec6aae](https://github.com/awslabs/open-resource-broker/commit/3ec6aaea19170d79d91dce45fa118d815f260db3) by Flamur Gogolli).
- consolidate version handling and eliminate container build failures ([987133e](https://github.com/awslabs/open-resource-broker/commit/987133e0d4a02ede34b5d5fb4f9d4c9f59216b09) by Flamur Gogolli).
- use correct version formats for package vs container builds ([d9dfd2d](https://github.com/awslabs/open-resource-broker/commit/d9dfd2d95f1495bda880c9e1d12c6d674c953668) by Flamur Gogolli).
- prevent version duplication in container builds ([6a07fd0](https://github.com/awslabs/open-resource-broker/commit/6a07fd0a83d3077a333765dca28294e8b25d7f55) by Flamur Gogolli).
- make comment trigger matching case-insensitive ([21c4fe7](https://github.com/awslabs/open-resource-broker/commit/21c4fe761aecb699093335b6142438bfa34a64b8) by Flamur Gogolli).
- add missing outputs to publish workflow get-config job ([a242075](https://github.com/awslabs/open-resource-broker/commit/a242075702f002a6b02df6e18f416346dd012a25) by Flamur Gogolli).
- update container workflow to use correct get-config outputs ([36d519e](https://github.com/awslabs/open-resource-broker/commit/36d519eb03fc93c8c2af8d311c9e9be4350fdad1) by Flamur Gogolli).
- make local container targets use dynamic version generation ([8d6b945](https://github.com/awslabs/open-resource-broker/commit/8d6b9451c64aa7c0dc9ced0ddd7c423a07074ce4) by Flamur Gogolli).
- ensure container workflow uses correct VERSION for package build ([c111e7e](https://github.com/awslabs/open-resource-broker/commit/c111e7e782305d22dd99d9cdc17abcc1b0111f6f) by Flamur Gogolli).
- resolve workflow issues and improve test parallelization ([b25edc3](https://github.com/awslabs/open-resource-broker/commit/b25edc3e124acd9a858d14ea6466c0dcf2942c31) by Flamur Gogolli).
- resolve shellcheck issues in publish workflow ([4b8a67d](https://github.com/awslabs/open-resource-broker/commit/4b8a67d64baf8f3584530ac3ebdd37f98f54c6a2) by Flamur Gogolli).
- consolidate version generation through Makefile infrastructure ([1d2d80f](https://github.com/awslabs/open-resource-broker/commit/1d2d80fef03a001d6739bdb1ae59a78e4b29531c) by Flamur Gogolli).
- add fail-on-cache-miss: false to auto-format and ruff jobs ([4c5ca11](https://github.com/awslabs/open-resource-broker/commit/4c5ca11883ab3a043aa6532154f58226edbeda8a) by Flamur Gogolli).
- set fail-on-cache-miss: false for all CI jobs ([79ba2ae](https://github.com/awslabs/open-resource-broker/commit/79ba2aeb17df6016d17af67ba281b85163a6515d) by Flamur Gogolli).
- resolve all workflow validation issues ([4245d04](https://github.com/awslabs/open-resource-broker/commit/4245d04d0efd623acae843f73b2622c2d36145c4) by Flamur Gogolli).
- standardize publish.yml to use setup-uv-cached ([1867066](https://github.com/awslabs/open-resource-broker/commit/18670665084167352e8633ec8a2e93282ed0c691) by Flamur Gogolli).
- correct setup-uv-cached parameters in docs.yml ([038459a](https://github.com/awslabs/open-resource-broker/commit/038459a80b4fb2246f635e5ceb3a12576f530b8b) by Flamur Gogolli).
- remove invalid shell directive from composite action ([4818a9e](https://github.com/awslabs/open-resource-broker/commit/4818a9e02a1420c53d3ee90457279140ad031ffa) by Flamur Gogolli).
- restore valid YAML syntax in ci.yml ([9a0c0d0](https://github.com/awslabs/open-resource-broker/commit/9a0c0d0103ac842b13c198a3295447aa890b843e) by Flamur Gogolli).
- add UV installation to jobs using cached dependencies ([2008881](https://github.com/awslabs/open-resource-broker/commit/20088815adee799e8f8f07e85a2a02569ed81e34) by Flamur Gogolli).
- resolve CI workflow issues ([7346646](https://github.com/awslabs/open-resource-broker/commit/7346646f3a12b0500dd4210d0d08965b28915e22) by Flamur Gogolli).
- resolve all enforced ruff violations (F821, F401, F403/F405, F823, F841, I001) ([2ab2f2d](https://github.com/awslabs/open-resource-broker/commit/2ab2f2da648e11ced7ffa80f87c9abb25c3af4f0) by Flamur Gogolli).
- resolve pathspec dependency issue in clean-whitespace target ([928a03f](https://github.com/awslabs/open-resource-broker/commit/928a03fcd0d1e7402da2e6ce151d83b60ebbb36e) by Flamur Gogolli).
- remove dev-install dependency from format-fix target ([80e68b9](https://github.com/awslabs/open-resource-broker/commit/80e68b99b10ef82a070eae8cd6ffe912f9b3219b) by Flamur Gogolli).
- restore two-tier Ruff configuration for CI pipeline ([d55053d](https://github.com/awslabs/open-resource-broker/commit/d55053d13b0be0a0997f60c5848c58a0a8260e91) by Flamur Gogolli).
- resolve CI workflow failures for UV dependencies and Ruff rules ([4593a89](https://github.com/awslabs/open-resource-broker/commit/4593a89e28cb4ae88aae82db95393807ab75c706) by Flamur Gogolli).
- Convert dev-tools print statements to proper logging and add pathspec dependency ([409de23](https://github.com/awslabs/open-resource-broker/commit/409de23fd9681ee245564bf515820aeb9049b905) by Flamur Gogolli).
- Add static matrix fallback for act dry-run validation ([4cb8dea](https://github.com/awslabs/open-resource-broker/commit/4cb8deabbb73a119ff2434b757e464f823aee366) by Flamur Gogolli).
- Fix local-dry-run matrix dependency resolution issue ([098354d](https://github.com/awslabs/open-resource-broker/commit/098354dbb2d2721f385bf46e0cb54f6a96c5bd7b) by Flamur Gogolli).
- Update pre-commit hooks to use format-fix target ([8a61208](https://github.com/awslabs/open-resource-broker/commit/8a61208a2fbf8e0e7934ae4e9b312b895377e4a5) by Flamur Gogolli).
- Complete Makefile consistency - eliminate all remaining bash logic ([87df18e](https://github.com/awslabs/open-resource-broker/commit/87df18e9a37092ed63aded8dc9d6141589365dc2) by Flamur Gogolli).
- Resolve Makefile naming inconsistencies and move complex logic ([3ccedd0](https://github.com/awslabs/open-resource-broker/commit/3ccedd0dd976d049537ec32e06121fd2d3ca6bec) by Flamur Gogolli).
- Standardize git bot identity across all workflows ([382038b](https://github.com/awslabs/open-resource-broker/commit/382038b63b87b57eccf500164eae7cbbdff9f61b) by Flamur Gogolli).
- Critical workflow fixes for Makefile consistency and PR comment triggers ([b0bde4c](https://github.com/awslabs/open-resource-broker/commit/b0bde4c3c6729b24c761ba281119a2eefc8c0c04) by Flamur Gogolli).
- Update invalid noqa directives to specify error codes ([3753a06](https://github.com/awslabs/open-resource-broker/commit/3753a06ed4b6506f24442922df57c86d7085126d) by Flamur Gogolli).
- container manifest creation for multi-architecture images ([664a9be](https://github.com/awslabs/open-resource-broker/commit/664a9be4285b5ba4d1ff28bcb7bf140c05a99e95) by Flamur Gogolli).
- use pyproject.toml.template consistently across ALL workflows ([414d537](https://github.com/awslabs/open-resource-broker/commit/414d537c83acba1a9d3a1b8b617a3b7fc048c4c4) by Flamur Gogolli).
- final UV cache consistency corrections ([56a88e3](https://github.com/awslabs/open-resource-broker/commit/56a88e39490d54621b4ed057513ddbcd121c9a2c) by Flamur Gogolli).
- standardize UV setup across all workflows ([4e02d62](https://github.com/awslabs/open-resource-broker/commit/4e02d625f7972eef93318015015fcb451a2e3755) by Flamur Gogolli).
- comprehensive workflow versioning and dependency issues ([4787f27](https://github.com/awslabs/open-resource-broker/commit/4787f27254c17dd7f0926432ae3577ea93f88e2d) by Flamur Gogolli).
- container workflow dynamic versioning ([2b3c2b5](https://github.com/awslabs/open-resource-broker/commit/2b3c2b5fd46c3305df084d012d3ebc45331d7811) by Flamur Gogolli).
- implement proper dynamic versioning for PyPI publishing ([41626c7](https://github.com/awslabs/open-resource-broker/commit/41626c703597dea7b6acd7c0a8d6f21b44d9ac2d) by Flamur Gogolli).
- ensure consistency with project patterns and fix test issues ([d3d90e4](https://github.com/awslabs/open-resource-broker/commit/d3d90e479fd4c10336e27216c0e74b1462c079b7) by Flamur Gogolli).
- repair broken AWS handler tests ([5f36521](https://github.com/awslabs/open-resource-broker/commit/5f365212916c79fb04ad74122271a7dea3479a98) by Flamur Gogolli).
- resolve shellcheck issues in run_tool.sh ([96f8317](https://github.com/awslabs/open-resource-broker/commit/96f831716c72c5c0070347d571c8008c7f984c35) by Flamur Gogolli).
- mypy now runs successfully from src directory ([89711bb](https://github.com/awslabs/open-resource-broker/commit/89711bb4440f15b475709c58f1af46e9fcfc1dcf) by Flamur Gogolli).
- improve mypy tooling execution ([023f780](https://github.com/awslabs/open-resource-broker/commit/023f78021ab7de0be469ce455beacc9edae33bf1) by Flamur Gogolli).
- resolve tooling and security issues ([cd7add5](https://github.com/awslabs/open-resource-broker/commit/cd7add5e7702cbf6038050dba918d336ad153f8f) by Flamur Gogolli).
- resolve flake8 undefined name errors ([8b9214c](https://github.com/awslabs/open-resource-broker/commit/8b9214cfe201003bcefe5f6e9e5778f4ff1d8548) by Flamur Gogolli).
- apply black formatting to resolve code style issues ([3534b91](https://github.com/awslabs/open-resource-broker/commit/3534b91171afa9a07389c62701b7cd860d01ac2a) by Flamur Gogolli).
- resolve easy mypy type issues ([08a2012](https://github.com/awslabs/open-resource-broker/commit/08a2012beaa37be83a85fc64cdcf2db85e824a2e) by Flamur Gogolli).
- resolve syntax errors in template and provider components ([6ab049f](https://github.com/awslabs/open-resource-broker/commit/6ab049fd50b6a61635036755588749cdee3eb031) by Flamur Gogolli).
- resolve syntax errors in persistence and resilience components ([3bbbf44](https://github.com/awslabs/open-resource-broker/commit/3bbbf44040b319dea8a136ab539b43389ce04bec) by Flamur Gogolli).
- resolve more syntax errors in infrastructure components ([5d72f62](https://github.com/awslabs/open-resource-broker/commit/5d72f624e5bc3d576b9796544532d60709cc236d) by Flamur Gogolli).
- resolve duration formatting syntax errors ([a861fae](https://github.com/awslabs/open-resource-broker/commit/a861faecbfa940092c28cdef9a6a442ba97f1295) by Flamur Gogolli).
- resolve additional syntax errors in event handlers and decorators ([8117273](https://github.com/awslabs/open-resource-broker/commit/8117273baeee287565bfdccf454165f876d95c4e) by Flamur Gogolli).
- resolve mypy configuration and black formatting issues ([494ce99](https://github.com/awslabs/open-resource-broker/commit/494ce9986acb413873d650bdb3b027b9ce7a5a8f) by Flamur Gogolli).
- resolve var-annotated mypy violations ([d9d2d7d](https://github.com/awslabs/open-resource-broker/commit/d9d2d7d6cc0bee62368976d45d2889823da6e2ab) by Flamur Gogolli).
- resolve misc mypy violations ([4336af0](https://github.com/awslabs/open-resource-broker/commit/4336af04ddcbcddc0e107c663d1cf8ee6a9e6a88) by Flamur Gogolli).
- resolve no-untyped-def violations with proper type annotations ([4d46a2f](https://github.com/awslabs/open-resource-broker/commit/4d46a2feab99837d00f74b5bd2b83962b1c1b21b) by Flamur Gogolli).
- resolve no-any-return violations with type casts ([e360760](https://github.com/awslabs/open-resource-broker/commit/e360760a90fb488facbdc8c655eb1fe59142ba12) by Flamur Gogolli).
- add type annotations for __all__ and variables ([e481e51](https://github.com/awslabs/open-resource-broker/commit/e481e51f9cfe70b2c0884561797acc3b785c4787) by Flamur Gogolli).
- correct decorator return type annotations ([88c2a50](https://github.com/awslabs/open-resource-broker/commit/88c2a50886abb2b2b6cd64ab61b3c4d925b74418) by Flamur Gogolli).
- add missing return type annotations (-> None) ([5745b6b](https://github.com/awslabs/open-resource-broker/commit/5745b6ba8852fe22ddb5bef5af3a3deb17402832) by Flamur Gogolli).
- add remaining 'from e' clauses to exception re-raising ([ec253cb](https://github.com/awslabs/open-resource-broker/commit/ec253cb8a1d251230e994bf7f92c1326f4bbb26a) by Flamur Gogolli).
- add 'from e' clause to raise statements for proper exception chaining ([851888a](https://github.com/awslabs/open-resource-broker/commit/851888abad0e12bb9f5142788ea42e0cbb06ce64) by Flamur Gogolli).
- replace f-strings with lazy formatting in logging calls ([e2a95b4](https://github.com/awslabs/open-resource-broker/commit/e2a95b46cefd272d43cd3d28ad5bae8585710d04) by Flamur Gogolli).
- enforce security scan failures in CI and pre-commit ([8e56ebb](https://github.com/awslabs/open-resource-broker/commit/8e56ebbef39744cf76f6c4c922dfe02e8fd75911) by Flamur Gogolli).
- improve container build reliability and security workflow ([fd4660b](https://github.com/awslabs/open-resource-broker/commit/fd4660bf67389d2daade3bd008d9c50230fc9612) by Flamur Gogolli).
- resolve comment trigger dependency issues across all workflows ([86a19f1](https://github.com/awslabs/open-resource-broker/commit/86a19f16809adf71da9f0c77fd510f3700cd9593) by Flamur Gogolli).
- resolve workflow validation errors ([c072059](https://github.com/awslabs/open-resource-broker/commit/c0720593f2f8c85c69c0543cd55a761b93a369b0) by Flamur Gogolli).
- add build info as environment variables in container ([48a5ad8](https://github.com/awslabs/open-resource-broker/commit/48a5ad8403e666744ba7acd77d25c986b01d90e7) by Flamur Gogolli).
- resolve storage list formatting error ([2f9ac20](https://github.com/awslabs/open-resource-broker/commit/2f9ac207fc7960d87c4db72e2358ff40958d9688) by Flamur Gogolli).
- add bootstrap module to py-modules for container packaging ([608889f](https://github.com/awslabs/open-resource-broker/commit/608889ff5537abf35f4799fb50876e12967d5234) by Flamur Gogolli).
- correct package structure for container build ([aec3480](https://github.com/awslabs/open-resource-broker/commit/aec34805e807a225d2d31711beaa6c6f96d8d534) by Flamur Gogolli).
- minimal container build fix with proper entry points ([0714913](https://github.com/awslabs/open-resource-broker/commit/07149134bfe849c96b709efc40c3ce2aca8ef285) by Flamur Gogolli).
- apply black formatting to resolve pipeline issues ([86a22f0](https://github.com/awslabs/open-resource-broker/commit/86a22f06e22cb9212b9c23f16c135824259792a6) by Flamur Gogolli).
- use makefile targets for dev tools installation in Dockerfile ([9c5e0ed](https://github.com/awslabs/open-resource-broker/commit/9c5e0ed431f8ff791ce145fe7804c0ec4dfb1c42) by Flamur Gogolli).
- remove unused variable in container build script ([ebfb71f](https://github.com/awslabs/open-resource-broker/commit/ebfb71fa776e73d8311f4ed29e53b4be47593231) by Flamur Gogolli).
- correct Python version default to 3.13 in dev-tools Dockerfile ([75db71f](https://github.com/awslabs/open-resource-broker/commit/75db71fbcc1ac12c67db6faa295c014dccfb4e88) by Flamur Gogolli).
- complete container security and build improvements ([c734bd4](https://github.com/awslabs/open-resource-broker/commit/c734bd43a33556e049561d32bd3fd8171e138929) by Flamur Gogolli).
- align container builds and security scanning ([e7125ab](https://github.com/awslabs/open-resource-broker/commit/e7125ab960e36b121bd6dd29d8d474671bf98c75) by Flamur Gogolli).
- add shellcheck disable for BUILD_ARGS word splitting ([f27cb45](https://github.com/awslabs/open-resource-broker/commit/f27cb45ccf723ffd5d1f5b539b1d250a08ebd739) by Flamur Gogolli).
- handle empty BUILD_ARGS in build script ([6f5287c](https://github.com/awslabs/open-resource-broker/commit/6f5287c5aaebcd8284378016f4d2483b999b462c) by Flamur Gogolli).
- resolve additional shellcheck issues found by GitHub Action ([94352cc](https://github.com/awslabs/open-resource-broker/commit/94352cce83fe8725a2a58e87e053fd2dfea3d303) by Flamur Gogolli).
- resolve all shellcheck issues across shell scripts ([05e3b18](https://github.com/awslabs/open-resource-broker/commit/05e3b18c72065ba92e518b3dcf0d0a270df47b36) by Flamur Gogolli).
- configure shellcheck action to exclude unwanted directories ([8bc670d](https://github.com/awslabs/open-resource-broker/commit/8bc670d723d4c8443843a1ca78d8ce5f217ab088) by Flamur Gogolli).
- actionlint installation and run through problem matchers ([ed965a7](https://github.com/awslabs/open-resource-broker/commit/ed965a74da0db744609ab0853a9e3663f338e36a) by Flamur Gogolli).
- use official actionlint download script for installation ([358f714](https://github.com/awslabs/open-resource-broker/commit/358f714e96487e677f9e58e58732843cc18f1d60) by Flamur Gogolli).
- use GitHub Action for actionlint in CI and fix local installation ([b62865a](https://github.com/awslabs/open-resource-broker/commit/b62865ab391b3fd0670b0624d564a83b2367fee8) by Flamur Gogolli).
- correct pre-commit target name and actionlint installation ([87fb217](https://github.com/awslabs/open-resource-broker/commit/87fb217d525882393edf45a0b4fd2c5158d1e15c) by Flamur Gogolli).
- explicitly install shellcheck before using it ([1744962](https://github.com/awslabs/open-resource-broker/commit/17449622bc2d143ccfa4682755f6e6a2558e442a) by Flamur Gogolli).
- explicitly install actionlint before using it ([ee2b11c](https://github.com/awslabs/open-resource-broker/commit/ee2b11c4f08e8ee3eeb51312e911e3f179af2f29) by Flamur Gogolli).
- use 'uv run' for validate_workflows.py script ([53945fd](https://github.com/awslabs/open-resource-broker/commit/53945fdf1793a8ae0de351a9f266c071b7f8346d) by Flamur Gogolli).
- use venv Python explicitly for validate_workflows.py ([b998f63](https://github.com/awslabs/open-resource-broker/commit/b998f63ba577812cc176a383f9e8907a2ee68362) by Flamur Gogolli).
- use run-tool pattern for validate_workflows.py ([6437996](https://github.com/awslabs/open-resource-broker/commit/643799615ac3c2abf6f5740eb5de9033098322a8) by Flamur Gogolli).
- use consistent config pattern in validate-workflows.yml ([0b868ec](https://github.com/awslabs/open-resource-broker/commit/0b868ec967b260234788694c48a6fad68f8a1475) by Flamur Gogolli).
- add missing Python and uv setup to validate-workflows.yml ([466a72e](https://github.com/awslabs/open-resource-broker/commit/466a72e7baad77c9de49aac40b125ec58465ace9) by Flamur Gogolli).
- resolve ALL remaining actionlint issues ([f0e941e](https://github.com/awslabs/open-resource-broker/commit/f0e941e70cf2591e1c55cb35720d273c03077bd4) by Flamur Gogolli).
- resolve actionlint security and shellcheck issues ([c23ca13](https://github.com/awslabs/open-resource-broker/commit/c23ca13f557df2260b5e3e143309f7bf55d26625) by Flamur Gogolli).
- resolve critical actionlint workflow dependency issues ([62e1a1d](https://github.com/awslabs/open-resource-broker/commit/62e1a1d60253f35ae294a0f669b686472bf2e1f0) by Flamur Gogolli).
- enforce pip-audit installation consistency ([0757ef5](https://github.com/awslabs/open-resource-broker/commit/0757ef549c334aee8e90c950263c7bf84ee863df) by Flamur Gogolli).
- enforce workflow consistency with Makefile targets ([ed4d61f](https://github.com/awslabs/open-resource-broker/commit/ed4d61fbbd3544b2eb5b01ee1ae143480d4d4ad2) by Flamur Gogolli).
- remove duplicate 'id: config' steps in container.yml ([076c65d](https://github.com/awslabs/open-resource-broker/commit/076c65da89e84291cf9d373d89f7421bde5d29d0) by Flamur Gogolli).
- systematically fix all workflow get-config jobs ([a03ab68](https://github.com/awslabs/open-resource-broker/commit/a03ab68ad304787e7e6fd092fead15b1e3c594c7) by Flamur Gogolli).
- restore missing steps.version in get-config jobs ([7359e55](https://github.com/awslabs/open-resource-broker/commit/7359e55b0d898ae52866f114f15f9a6232dc9650) by Flamur Gogolli).
- remove duplicate yq installations from workflows ([d63158d](https://github.com/awslabs/open-resource-broker/commit/d63158dfa3ac5d2b6151ba2de232ab78f88b202b) by Flamur Gogolli).
- remove duplicate 'uses' statements in workflow files ([a0e205b](https://github.com/awslabs/open-resource-broker/commit/a0e205b87e4979dd9d68d3802164e2e06c9ea569) by Flamur Gogolli).
- remove duplicate validate-workflows job from main CI ([6fa52e8](https://github.com/awslabs/open-resource-broker/commit/6fa52e884ba322cddb97242734098cedea187bc8) by Flamur Gogolli).
- use consistent uv pattern for PyYAML installation ([174eda9](https://github.com/awslabs/open-resource-broker/commit/174eda91a502c7062d67bff2dd79ee33ae1cd147) by Flamur Gogolli).
- add --system flag to PyYAML installation in CI ([235e7b4](https://github.com/awslabs/open-resource-broker/commit/235e7b45a0dd3b0b755de2d932e366aa50c1febf) by Flamur Gogolli).
- make all SQL queries multiline for black stability ([53ef423](https://github.com/awslabs/open-resource-broker/commit/53ef4238f94d216ea17071ac3a17efcb87e08af4) by Flamur Gogolli).
- resolve black formatting and CI issues ([2aa4d45](https://github.com/awslabs/open-resource-broker/commit/2aa4d459e5a609452949c4c49c264e7a33d503da) by Flamur Gogolli).
- add proper nosec comments for bandit security scan ([caf33b2](https://github.com/awslabs/open-resource-broker/commit/caf33b2eb48afbeb06ae0c3919316cda2c6929a2) by Flamur Gogolli).
- resolve emoji and bandit security issues ([fd133c8](https://github.com/awslabs/open-resource-broker/commit/fd133c899e38a31b2a773edf73a93666196998d1) by Flamur Gogolli).
- resolve actionlint and shellcheck issues ([d8c0510](https://github.com/awslabs/open-resource-broker/commit/d8c051052bc4772e695c1ed59fa639235416e382) by Flamur Gogolli).
- use dynamic URL from _package.py and resolve final YAML issue ([d944bd5](https://github.com/awslabs/open-resource-broker/commit/d944bd5d422095ff956e9734f66ad609644bf3cf) by Flamur Gogolli).
- resolve workflow YAML syntax errors and hardcoded URLs ([da87407](https://github.com/awslabs/open-resource-broker/commit/da87407d5c59ea18d4f91284fd20fab640ba3894) by Flamur Gogolli).
- update pyproject.toml.template for package refactoring ([5956215](https://github.com/awslabs/open-resource-broker/commit/59562155e38501d95a07be1431c6c720e595aabc) by Flamur Gogolli).
- resolve critical workflow and runtime issues ([020f909](https://github.com/awslabs/open-resource-broker/commit/020f90971721d173b33712f6775f25e145574e4a) by Flamur Gogolli).
- add remaining missing needs dependencies ([c1e6a38](https://github.com/awslabs/open-resource-broker/commit/c1e6a3815dd76e67b64e2138a8c8bd361975bb0b) by Flamur Gogolli).
- add missing needs dependencies for Python setup ([c9987c7](https://github.com/awslabs/open-resource-broker/commit/c9987c7577af41b7d01024d8ba49a8becef17d6e) by Flamur Gogolli).
- standardize workflow python version handling and remove hardcoded versions ([684058d](https://github.com/awslabs/open-resource-broker/commit/684058dc589b0dc5df7b7bf236e23d10f5cfda67) by Flamur Gogolli).
- use dynamic version from pyproject.toml instead of hardcoded 1.0.0 ([5bfa90a](https://github.com/awslabs/open-resource-broker/commit/5bfa90a3c8c6e8129977d62788c7cee3450ecc6f) by Flamur Gogolli).
- suppress Docker security warnings for auth config vars ([4c835bc](https://github.com/awslabs/open-resource-broker/commit/4c835bcd026700492646dc2719feed7a0a3df006) by Flamur Gogolli).
- Use DI pattern for configuration access in serve command handler ([f2eeb9c](https://github.com/awslabs/open-resource-broker/commit/f2eeb9c7db355babe9c88aeb89a2b5b4188b97fc) by Flamur Gogolli).
- Add missing system serve CLI parser and fix Docker entrypoint args ([01ccd89](https://github.com/awslabs/open-resource-broker/commit/01ccd891697518017128c135d3189424c64bf411) by Flamur Gogolli).
- use single platform for local container builds ([08fa6c0](https://github.com/awslabs/open-resource-broker/commit/08fa6c06a9565bc5c5056b1aff456424600c8d39) by Flamur Gogolli).
- make container test image tagging consistent with build ([8f74979](https://github.com/awslabs/open-resource-broker/commit/8f74979d5d991567fe891e4de54e6a686a740a00) by Flamur Gogolli).
- add missing FastAPI and uvicorn dependencies ([3c6a968](https://github.com/awslabs/open-resource-broker/commit/3c6a968ee0ff720d3f36a98606cfa048946a2b5d) by Flamur Gogolli).
- resolve console script and Docker optimization issues ([f491776](https://github.com/awslabs/open-resource-broker/commit/f4917769a044d08264085f1263c5436156793795) by Flamur Gogolli).
- replace yq with PyYAML/metadata hybrid approach in _package.py ([6c2d08a](https://github.com/awslabs/open-resource-broker/commit/6c2d08a90c5b6680031168b5e68cd70d6f5e9f27) by Flamur Gogolli).
- add missing PACKAGE_NAME_SHORT build arg to container build script ([0e1e011](https://github.com/awslabs/open-resource-broker/commit/0e1e0118c0d6fb6f309275f64024f7bf4d94e0e9) by Flamur Gogolli).
- pin packages to latest available versions for security scanning ([ef2a8e3](https://github.com/awslabs/open-resource-broker/commit/ef2a8e30ac3e73ea9082402c33a87eb2913c2f63) by Flamur Gogolli).
- remove hardcoded package versions in Dockerfile ([015351c](https://github.com/awslabs/open-resource-broker/commit/015351ccb28031eeda6210c0cdecbb35bab93611) by Flamur Gogolli).
- resolve container workflow issues ([7075a68](https://github.com/awslabs/open-resource-broker/commit/7075a687614c6a7b35f445ea5bfb81a763f73fdf) by Flamur Gogolli).
- use matrix python-version in setup-python action ([1140782](https://github.com/awslabs/open-resource-broker/commit/11407829445e13952e36ec2021413deab48b6502) by Flamur Gogolli).
- correct matrix variable references in container workflow ([c647fd5](https://github.com/awslabs/open-resource-broker/commit/c647fd5ae7f6012d583a8135dd5a3c578feb71b0) by Flamur Gogolli).
- remove emojis from dev tools scripts for professional code standards ([ebf210e](https://github.com/awslabs/open-resource-broker/commit/ebf210eda70bcb61bf0d09d9c556ca8ab121e2a7) by Flamur Gogolli).
- resolve all remaining flake8 issues ([b5b941b](https://github.com/awslabs/open-resource-broker/commit/b5b941b0ac33685b83eaa9c93f3e0b4758843164) by Flamur Gogolli).
- resolve flake8 linting issues ([0824992](https://github.com/awslabs/open-resource-broker/commit/0824992d1a966f278d18a12b5ef486bc03c82d46) by Flamur Gogolli).
- make help now shows ci-quality-flake8 target ([1daa525](https://github.com/awslabs/open-resource-broker/commit/1daa5256f83a9a5f9d643bc36a26f34ccaea2fb5) by Flamur Gogolli).
- replace 79 instances of hyperbolic term 'proper' with specific terms ([2836172](https://github.com/awslabs/open-resource-broker/commit/2836172ca6fcfbdeef4413cd7ced829117224090) by Flamur Gogolli).
- make EC2 Fleet check_hosts_status sync for consistency ([8a35fc5](https://github.com/awslabs/open-resource-broker/commit/8a35fc57ffda04f1decafcb8e7c2c45ee05e1f39) by Flamur Gogolli).
- remove hardcoded resource_ids[0] usage and eliminate 'proper' word ([7f624e0](https://github.com/awslabs/open-resource-broker/commit/7f624e01a707c44de410bf8c0c58d1ca4386343a) by Flamur Gogolli).
- resolve pytest fixture import issue ([2f68f59](https://github.com/awslabs/open-resource-broker/commit/2f68f591f7e0c0f36835d42739f1aec553564e24) by Flamur Gogolli).
- correct base scheduler strategy to match SchedulerPort interface ([9457f19](https://github.com/awslabs/open-resource-broker/commit/9457f19ae7bd32bf424941d569e9f54bdc8ac322) by Flamur Gogolli).
- major warnings and errors - ConfigurationAdapter and resource_id issues ([ddd568f](https://github.com/awslabs/open-resource-broker/commit/ddd568f6fa787eefb2516aad429eb26701f5020b) by Flamur Gogolli).
- ConfigurationPort import warning in query handlers ([e127a10](https://github.com/awslabs/open-resource-broker/commit/e127a105e99a07e44fa6e261f18ec091c8c5bbf2) by Flamur Gogolli).
- AWSProviderConfig import error in validator.py ([9280be9](https://github.com/awslabs/open-resource-broker/commit/9280be96b0233cdddadc0bc20de5a3d065ce8bf1) by Flamur Gogolli).
- strategy/registry/factory consistency and scheduler-agnostic interface ([44eb052](https://github.com/awslabs/open-resource-broker/commit/44eb05245bf6cb6b023a0553a56b9f8c89a90bb9) by Flamur Gogolli).
- AMI resolution now working - clear failed cache and retry ([d89d4d9](https://github.com/awslabs/open-resource-broker/commit/d89d4d991d32a1f2796127869a2553f095b18ad8) by Flamur Gogolli).
- use proper dependency injection instead of global cache hack ([74bf42d](https://github.com/awslabs/open-resource-broker/commit/74bf42d189432ef8e391c835ba085c7b76bd46ea) by Flamur Gogolli).
- Properly fix configuration loading and provider selection caching ([5da7c82](https://github.com/awslabs/open-resource-broker/commit/5da7c8228d57c5b77042c8608a5e7af8b7b9fb4a) by Flamur Gogolli).
- replace hardcoded active_provider access with proper get_active_providers() method ([7001df8](https://github.com/awslabs/open-resource-broker/commit/7001df88232ee86c638f20e31d2c9da9fdd803a5) by Flamur Gogolli).
- improve ConfigurationError messages to show actual error details ([e00c05b](https://github.com/awslabs/open-resource-broker/commit/e00c05bcbf34440539b4d0f2bfd767f58e546c7c) by Flamur Gogolli).
- add missing UnitOfWorkFactory import and fix AWS extension config imports ([b04b6df](https://github.com/awslabs/open-resource-broker/commit/b04b6dfdd9b9884bde513b4ff443cedcc1377c5b) by Flamur Gogolli).
- add noqa support for debug prints and suppress legitimate CLI/bootstrap prints ([33c4250](https://github.com/awslabs/open-resource-broker/commit/33c4250dff9998d9475bc40a45ae0fd0184467ff) by Flamur Gogolli).
- replace debug prints with proper logging in examples and tools ([34ceab0](https://github.com/awslabs/open-resource-broker/commit/34ceab042d2fdd6b5010797639f21a1423f08e8a) by Flamur Gogolli).
- improve quality check script performance and formatting ([127f9eb](https://github.com/awslabs/open-resource-broker/commit/127f9ebcfc26f12cb528157ac1626be7b1977acf) by Flamur Gogolli).
- replace print statements with proper logging in dev-tools scripts ([af3ce1f](https://github.com/awslabs/open-resource-broker/commit/af3ce1f06c65ec8b693335818ea8365fed874c2b) by Flamur Gogolli).
- remove all implementation detail references from codebase ([bf06a98](https://github.com/awslabs/open-resource-broker/commit/bf06a98a07660dcbb46079193247129fe1dc18f8) by Flamur Gogolli).
- remove implementation detail references from codebase ([e371d84](https://github.com/awslabs/open-resource-broker/commit/e371d8481dd2b65b311e356380d45a8539c56a9c) by Flamur Gogolli).
- remove all emojis from codebase for professional standards ([15f9819](https://github.com/awslabs/open-resource-broker/commit/15f98195a3ef4e05f054c92a29a84a06ba0953df) by Flamur Gogolli).
- complete workflow consolidation and Dockerfile issues ([732aef3](https://github.com/awslabs/open-resource-broker/commit/732aef358ccd2a6897c30e4bdb7762a1a7bb3303) by Flamur Gogolli).
- create virtual environment before installing build dependencies ([2d54826](https://github.com/awslabs/open-resource-broker/commit/2d5482681391d770ab6eaae7759cebbf3214671f) by Flamur Gogolli).
- use make targets instead of direct dev-tools script calls in workflows ([97ff163](https://github.com/awslabs/open-resource-broker/commit/97ff16397aa867d3eba20fb08b3497790aefb9b6) by Flamur Gogolli).
- standardize dev-tools filenames to use underscores ([25ca90e](https://github.com/awslabs/open-resource-broker/commit/25ca90eadb3467cb39d68946d875a6a1a28edaac) by Flamur Gogolli).
- critical quality check bug and build issues ([1e730e6](https://github.com/awslabs/open-resource-broker/commit/1e730e67a8e3b220464456f9918aac6311a1c65a) by Flamur Gogolli).
- consolidate formatting tools to use consistent run-tool function ([7e72ec3](https://github.com/awslabs/open-resource-broker/commit/7e72ec350e11eeb58e4c7fcd0cb9c0ba28db11e4) by Flamur Gogolli).
- black formatting consistency with CI configuration ([256af70](https://github.com/awslabs/open-resource-broker/commit/256af7017fd0f0774a7704793d60c90bc1b495b1) by Flamur Gogolli).
- container workflow output name mismatch ([bed0358](https://github.com/awslabs/open-resource-broker/commit/bed03580b2c7f24b2b74b10e0ec3bd0872485716) by Flamur Gogolli).
- standardize provider config variable naming and fix factory bug ([295d890](https://github.com/awslabs/open-resource-broker/commit/295d8906ef0d60bf186d0d802a40de174b7aa64b) by Flamur Gogolli).
- add None checks for provider config usage ([b55b4d6](https://github.com/awslabs/open-resource-broker/commit/b55b4d6d35058a4e7462cc5841aa115603f47aa9) by Flamur Gogolli).
- remove duplicate get_provider_config method caught by flake8 error ([8633c74](https://github.com/awslabs/open-resource-broker/commit/8633c741c58540effbf98d20b5e692b1f25eb792) by Flamur Gogolli).
- fix remaining quality issues and remove unprofessional language ([69f021f](https://github.com/awslabs/open-resource-broker/commit/69f021fb2c67f1052c5148e18cb5f517e7d97602) by Flamur Gogolli).
- remove hyperbolic terminology and fix quality issues ([ac6f194](https://github.com/awslabs/open-resource-broker/commit/ac6f194dc4180ffdd177df7ab380ad2c2a553a37) by Flamur Gogolli).
- remove emojis from codebase and improve quality check accuracy ([96e5b45](https://github.com/awslabs/open-resource-broker/commit/96e5b452e08a67fb1cf73ac4cf4fb427ea3ba4da) by Flamur Gogolli).
- repair make format command and apply comprehensive formatting ([920705a](https://github.com/awslabs/open-resource-broker/commit/920705ad9cf7dc78f96055140143dc5855c05540) by Flamur Gogolli).
- apply black formatting to resolve CI formatting issues ([c0b718a](https://github.com/awslabs/open-resource-broker/commit/c0b718a295ce4e00c9248ef6200ad9ad00d36c6d) by Flamur Gogolli).
- ensure consistent pyproject.toml generation in CI workflows ([17af2f1](https://github.com/awslabs/open-resource-broker/commit/17af2f15d0ff035356321a3cd3435ff4350de158) by Flamur Gogolli).
- correct GitHub workflow dependencies and formatting ([86f7c35](https://github.com/awslabs/open-resource-broker/commit/86f7c35d4c1f393c4bcbd6691ead6d455a5c6f8b) by Flamur Gogolli).
- add gitignore filtering to quality check ([83ae871](https://github.com/awslabs/open-resource-broker/commit/83ae871b82ac7604c2fee7bcbcb448485a7ff02b) by Flamur Gogolli).
- quality check alignment and self-exclusion ([0f250bc](https://github.com/awslabs/open-resource-broker/commit/0f250bc70d6ae8a9649e756cb3e79b438d460505) by Flamur Gogolli).
- complete quality check fixes ([185b7a2](https://github.com/awslabs/open-resource-broker/commit/185b7a2ea3db8156d78f0d2a922b969136a9a9bf) by Flamur Gogolli).
- resolve quality check issues ([595b8b8](https://github.com/awslabs/open-resource-broker/commit/595b8b851969f08ce6c969789f88d6a6edf4febf) by Flamur Gogolli).
- add execute permissions to all dev-tools scripts and fix package manager detection ([f00468c](https://github.com/awslabs/open-resource-broker/commit/f00468c973418cac5a96e71ae501c4c13dba235c) by Flamur Gogolli).
- resolve all hadolint Dockerfile issues ([d4d73cb](https://github.com/awslabs/open-resource-broker/commit/d4d73cb9ba5b4c142eb4453a717836e2ac39c252) by Flamur Gogolli).
- make format target DRY by using clean-whitespace dependency ([03e9a94](https://github.com/awslabs/open-resource-broker/commit/03e9a940023c2c412ff16af0609e5f92f2909a45) by Flamur Gogolli).
- simplify whitespace cleanup to use find patterns ([7f09dce](https://github.com/awslabs/open-resource-broker/commit/7f09dce67a298b3d2a453306a8bcac024f442daf) by Flamur Gogolli).
- remove redundant yq installation from workflow validation ([d21cc73](https://github.com/awslabs/open-resource-broker/commit/d21cc73aeefe4ad76fc16e457139a9e9e58e1c65) by Flamur Gogolli).
- make validate_workflows.py executable ([ed9905e](https://github.com/awslabs/open-resource-broker/commit/ed9905e83d20bda1834911730eadeb5293f81436) by Flamur Gogolli).
- clean up pre-commit config to remove duplicates and hardcoded commands ([3ccc2cc](https://github.com/awslabs/open-resource-broker/commit/3ccc2cc398ea51dbe89140a485005ccdcd0c1be5) by Flamur Gogolli).
- implement DRY principle by reading pre-commit config dynamically ([23711f7](https://github.com/awslabs/open-resource-broker/commit/23711f7cf5ba78fcc4269a36732865ca904be94d) by Flamur Gogolli).
- update pre-commit script to simulate actual .pre-commit-config.yaml hooks ([227cf60](https://github.com/awslabs/open-resource-broker/commit/227cf60f45bd2778e14da1b87e8e326b7f384e5f) by Flamur Gogolli).
- resolve YAML syntax errors in all workflows ([c14cb94](https://github.com/awslabs/open-resource-broker/commit/c14cb94b977cdfa27805a09428b0c9e69edb4be6) by Flamur Gogolli).
- output compact JSON for GitHub Actions and remove implementation comments ([5264767](https://github.com/awslabs/open-resource-broker/commit/5264767843fca77e603f1175ef40933925cce165) by Flamur Gogolli).
- resolve all centralized configuration inconsistencies ([62e258d](https://github.com/awslabs/open-resource-broker/commit/62e258dcb9265998a71364780dc97651b536e44b) by Flamur Gogolli).
- correct Makefile to use .python.default_version field name ([49f4d05](https://github.com/awslabs/open-resource-broker/commit/49f4d05719c04988dca8aa5d68c044286b95433f) by Flamur Gogolli).
- correct matrix workflows to use python-versions for dynamic version arrays ([b38552d](https://github.com/awslabs/open-resource-broker/commit/b38552d9790e104d2834c8841e8832e0894c022b) by Flamur Gogolli).
- standardize workflow job names and consolidate version-bump targets ([ffaeecb](https://github.com/awslabs/open-resource-broker/commit/ffaeecb92bc5cd6eeae87a81e23c150eaba83dd1) by Flamur Gogolli).
- correct setup-python action inputs to use python-version ([c527993](https://github.com/awslabs/open-resource-broker/commit/c527993fb21234f9bd7485d32ddc085ae2c2d842) by Flamur Gogolli).
- standardize ALL workflows to use default-python-version consistently ([635ba89](https://github.com/awslabs/open-resource-broker/commit/635ba893a52f6ff97fe89bba78ec6fd009c910e1) by Flamur Gogolli).
- standardize workflow variable naming to kebab-case ([f4d1ef3](https://github.com/awslabs/open-resource-broker/commit/f4d1ef383dfccc8340ae2aea772d295bd641dfda) by Flamur Gogolli).
- correct project version to 0.1.0 ([8ceddf3](https://github.com/awslabs/open-resource-broker/commit/8ceddf3c149b1642d11c682b7d2180b6adad9337) by Flamur Gogolli).
- repair Makefile variable broken by sed command ([653cc24](https://github.com/awslabs/open-resource-broker/commit/653cc243d63165771137476753d85358994935e9) by Flamur Gogolli).
- use print-DEFAULT_PYTHON target instead of grep in container workflow ([d3f4829](https://github.com/awslabs/open-resource-broker/commit/d3f4829bf197b7063932d642f0ca2e4c6f199247) by Flamur Gogolli).
- remove duplicate print-json-% targets in Makefile ([951ca22](https://github.com/awslabs/open-resource-broker/commit/951ca222ad30c664e64ed27c64b7aa525705abbf) by Flamur Gogolli).
- properly implement container workflow following CI patterns ([6525962](https://github.com/awslabs/open-resource-broker/commit/652596202db9f3e021e9df0b9265eedb0b0c3120) by Flamur Gogolli).
- Fix CODEOWNERS file with the corrent GH usernames ([5a1267a](https://github.com/awslabs/open-resource-broker/commit/5a1267a3e976d9562844d1c4217e190bd2b0eff8) by Flamur Gogolli).
- update safety command from deprecated check to scan ([963da30](https://github.com/awslabs/open-resource-broker/commit/963da306a5662340407ab298f3b94ed9fef2d579) by Flamur Gogolli).
- resolve TruffleHog BASE==HEAD issue on main branch ([eafa5e3](https://github.com/awslabs/open-resource-broker/commit/eafa5e3dc088b7c63e95118cbcf24ee6d335b7e3) by Flamur Gogolli).
- resolve main branch CI failures ([2ddee3c](https://github.com/awslabs/open-resource-broker/commit/2ddee3c14b53133072b1c82819dd1a61785043a4) by Flamur Gogolli).
- use mkdocs build instead of mike for GitHub Pages deployment ([8d3ae4e](https://github.com/awslabs/open-resource-broker/commit/8d3ae4ee406ea16615d75575b473310170a1084d) by Flamur Gogolli).
- implement proper GitHub Pages deployment using GitHub Actions ([2c85a5d](https://github.com/awslabs/open-resource-broker/commit/2c85a5d700d2e3196850303244b7abe1912a6c5e) by Flamur Gogolli).
- use system Python for CI documentation targets ([0637638](https://github.com/awslabs/open-resource-broker/commit/06376384e8b3abc393f550623339b27d448b8dc2) by Flamur Gogolli).
- resolve import validation script path calculation ([7b1a8f9](https://github.com/awslabs/open-resource-broker/commit/7b1a8f9ff6df58f70e8c4b89220bbb08d8d3ab5a) by Flamur Gogolli).
- resolve file size compliance check script location ([3728f7e](https://github.com/awslabs/open-resource-broker/commit/3728f7edcdfbdc3ceb8902cd03ce0ac706d94186) by Flamur Gogolli).
- resolve missing and duplicate Makefile targets ([2d72fd4](https://github.com/awslabs/open-resource-broker/commit/2d72fd465bdc9ff5ea4909b6d9e1880a4598afd4) by Flamur Gogolli).
- update docs workflow to build only on main branch and add CI testing ([8f8cab7](https://github.com/awslabs/open-resource-broker/commit/8f8cab76f124108913512b421cb7cb2e6c40a766) by Flamur Gogolli).
- resolve workflow dependency issues after granular job refactoring ([bd7c048](https://github.com/awslabs/open-resource-broker/commit/bd7c0488e1059f649e70f3565ec5e411927c9a93) by Flamur Gogolli).
- restore proper test flow and fix YAML syntax error ([76728bf](https://github.com/awslabs/open-resource-broker/commit/76728bfe7e8b3a1e10dbc2f157c461ed40187ced) by Flamur Gogolli).
- correct YAML syntax error in publish.yml SBOM generation ([14b2159](https://github.com/awslabs/open-resource-broker/commit/14b21595a4b8783734d05dd28cd9541a5af3cd58) by Flamur Gogolli).
- restore full architecture validation functionality ([e59da2b](https://github.com/awslabs/open-resource-broker/commit/e59da2b8239f1a67f496c0ce83ce144fdf7b7773) by Flamur Gogolli).
- resolve all identified CI/CD workflow failures ([673f265](https://github.com/awslabs/open-resource-broker/commit/673f26585dbe52d7a15cd8182a46e27563685ee6) by Flamur Gogolli).
- restore missing test coverage and security functionality ([b283bb9](https://github.com/awslabs/open-resource-broker/commit/b283bb9fc2b250b5864ca26bb95a802c9b657593) by Flamur Gogolli).
- update script paths in CI workflow ([a79ba0e](https://github.com/awslabs/open-resource-broker/commit/a79ba0ef1ad79b3d2ad1e3d00dfd3b2636a6f3ea) by Flamur Gogolli).
- remove emojis from import validation script ([68ee147](https://github.com/awslabs/open-resource-broker/commit/68ee1474bd403bc1aee669c2c00cd2ddd8353908) by Flamur Gogolli).
- remove emojis from workflow output messages ([673c659](https://github.com/awslabs/open-resource-broker/commit/673c659f04c90baa336ed945ebe1983fe3802984) by Flamur Gogolli).
- resolve unit test configuration issues in conftest.py ([4af446e](https://github.com/awslabs/open-resource-broker/commit/4af446e1514a79d59d451d72d5353474b963cea8) by Flamur Gogolli).
- remove unused pip cache from all GitHub Actions workflows ([95a6ecc](https://github.com/awslabs/open-resource-broker/commit/95a6eccf1f9dbea870df1feb52b210ecf11ccd3d) by Flamur Gogolli).
- make MyPy allow failure in local CI check script ([e2b0d1c](https://github.com/awslabs/open-resource-broker/commit/e2b0d1cd1b479e88eaaf2b435d1e3e2ea64bbfe8) by Flamur Gogolli).
- add continue-on-error to MyPy step in CI workflow ([b6a2e9b](https://github.com/awslabs/open-resource-broker/commit/b6a2e9bedcf5cc3a6e54e73773d6ee70f8edd599) by Flamur Gogolli).
- resolve isort import sorting issues ([6bd0629](https://github.com/awslabs/open-resource-broker/commit/6bd062964712c42b5265b32e40461be74d2d651a) by Flamur Gogolli).
- apply correct Black formatting with line-length 100 ([17303de](https://github.com/awslabs/open-resource-broker/commit/17303de5a815eb3c3f1b8a77f261f59d46599607) by Flamur Gogolli).
- resolve all unterminated string literals caused by autopep8 aggressive mode ([9601190](https://github.com/awslabs/open-resource-broker/commit/96011909021f75cd81bdb27a5f1697f2afc31cdc) by Flamur Gogolli).
- resolve final unterminated string literal in system_handlers.py ([7dde370](https://github.com/awslabs/open-resource-broker/commit/7dde3703f4ad93d4e0289fae3debcd1510c6ac85) by Flamur Gogolli).
- manually resolve remaining unterminated string literal syntax errors ([29e88fc](https://github.com/awslabs/open-resource-broker/commit/29e88fc0f555dfd1fb0601dc84defadd783cffa4) by Flamur Gogolli).
- resolve all unterminated string literal syntax errors across entire codebase ([7620852](https://github.com/awslabs/open-resource-broker/commit/76208523f811c610fdad957e8b92456c2c7d935a) by Flamur Gogolli).
- resolve mypy configuration issues and add comprehensive CI testing ([171f959](https://github.com/awslabs/open-resource-broker/commit/171f95919122b1bc1ff9bb075334f25e938254ea) by Flamur Gogolli).
- resolve additional mypy configuration and syntax issues ([c06fca3](https://github.com/awslabs/open-resource-broker/commit/c06fca3bebc4fedb78dec57bde737e527fa3b154) by Flamur Gogolli).
- resolve CI pipeline failures ([9244e31](https://github.com/awslabs/open-resource-broker/commit/9244e31ac5c1796d54ce3b7a6be5a0fd2d408c0c) by Flamur Gogolli).
- add comprehensive flake8 documentation and enable additional checks ([45e8551](https://github.com/awslabs/open-resource-broker/commit/45e8551593ba60057af2a51e064cb0a739089379) by Flamur Gogolli).
- enable additional flake8 checks with appropriate ignores ([4b7e9a6](https://github.com/awslabs/open-resource-broker/commit/4b7e9a680513fbe3433b6a62b86f0d1049c66935) by Flamur Gogolli).
- enable and resolve critical flake8 checks ([5ebf25c](https://github.com/awslabs/open-resource-broker/commit/5ebf25c768524a231e701e7af476c99ae57c8b27) by Flamur Gogolli).
- apply black and isort formatting to pass CI checks ([d08db5c](https://github.com/awslabs/open-resource-broker/commit/d08db5c596c66ca2724c9639fd15bba5b9bc2e0e) by Flamur Gogolli).
- resolve unused variables and improve formatting ([491e280](https://github.com/awslabs/open-resource-broker/commit/491e2802f4a1e27d7636b0570a4139d022778ec2) by Flamur Gogolli).
- resolve critical F821 undefined name issues ([3706a39](https://github.com/awslabs/open-resource-broker/commit/3706a398bb39f6c687ed61d24a9f4a6f7d0a5274) by Flamur Gogolli).
- resolve critical flake8 issues in tests ([e53b5a4](https://github.com/awslabs/open-resource-broker/commit/e53b5a4c68304ffc7df65e21639f0858d6c05b66) by Flamur Gogolli).
- suppress false positive SIM102 warnings with noqa comments ([3f3495e](https://github.com/awslabs/open-resource-broker/commit/3f3495ea3ecc8bdd06228df5f6db439e351f5bdf) by Flamur Gogolli).
- resolve SIM code simplification issues ([9247d83](https://github.com/awslabs/open-resource-broker/commit/9247d8368570fe8935efad32545b6212c19c175d) by Flamur Gogolli).
- resolve utility function import mismatches ([fc4e313](https://github.com/awslabs/open-resource-broker/commit/fc4e313a71e29df4bea62c9cb7b0d5b92e15b2e2) by Flamur Gogolli).
- address code quality issues (SIM codes) ([0f03596](https://github.com/awslabs/open-resource-broker/commit/0f035968efaddcb8e7602c9cac4f8d2cde46d29c) by Flamur Gogolli).
- resolve flake8 issues and import problems ([836c533](https://github.com/awslabs/open-resource-broker/commit/836c5338dc39b632ddcd5c480ff48d5cd6e484a4) by Flamur Gogolli).
- comprehensive flake8 improvements following best practices ([c0add70](https://github.com/awslabs/open-resource-broker/commit/c0add70b5b46d326b05975a9e3e924589d267ad0) by Flamur Gogolli).
- remove unused imports for flake8 compliance ([a84b5b5](https://github.com/awslabs/open-resource-broker/commit/a84b5b588af6f33c313cb239cb8699ef11a613cc) by Flamur Gogolli).
- resolve critical issues from flake8 fixes ([f34d968](https://github.com/awslabs/open-resource-broker/commit/f34d968a49b1e922f50b711ffd60f58d7576193d) by Flamur Gogolli).
- resolve functional issues in loop variables and abstract methods ([64931a8](https://github.com/awslabs/open-resource-broker/commit/64931a868b81b3c56a69b519e008f7f9053887c3) by Flamur Gogolli).
- resolve critical linting issues ([e4b1985](https://github.com/awslabs/open-resource-broker/commit/e4b1985ddbfb680a58c064f4dd9931334cbce1b4) by Flamur Gogolli).

### Reverts

- maintain consistency - call dev-tools scripts directly ([9ed925d](https://github.com/awslabs/open-resource-broker/commit/9ed925d4a456a9967c8931e2fed74274656d06f0) by Flamur Gogolli).
- keep safety check command instead of scan ([db49ddb](https://github.com/awslabs/open-resource-broker/commit/db49ddb1bd0dc52ef75e6ee02b345838e456c0fb) by Flamur Gogolli).

### Code Refactoring

- modernize UV tooling and remove obsolete lock files ([98b9ff6](https://github.com/awslabs/open-resource-broker/commit/98b9ff67e3fb4884d089c8387b42efd373e1dda3) by Flamur Gogolli).
- split massive Makefile into modular structure ([e194a47](https://github.com/awslabs/open-resource-broker/commit/e194a47e995e390e95ebc02959e8e46a23c39721) by Flamur Gogolli).
- remove old version-bump targets and fix workflows to use Makefile ([b4c3e05](https://github.com/awslabs/open-resource-broker/commit/b4c3e0529cd402ac0ba553b6d697135688f83ac0) by Flamur Gogolli).
- remove redundant .get() fallbacks in _package.py ([a6c1bb3](https://github.com/awslabs/open-resource-broker/commit/a6c1bb3a0b126712630ff51a3d75350237049f99) by Flamur Gogolli).
- consolidate CI test jobs with clean naming and matrix strategy ([b049168](https://github.com/awslabs/open-resource-broker/commit/b0491683db83fbd1ef01956533d1fbb3d82e735b) by Flamur Gogolli).
- move E501 line length checks to optional rules ([c8fe995](https://github.com/awslabs/open-resource-broker/commit/c8fe99578e71cca526f42060230b636f55f5f002) by Flamur Gogolli).
- Remove unnecessary local environment files for act ([559d0c3](https://github.com/awslabs/open-resource-broker/commit/559d0c3d1bfa63594e6b75ecbd181be3137cce55) by Flamur Gogolli).
- Move all uv-* Makefile targets to unified uv_manager.py script ([c628881](https://github.com/awslabs/open-resource-broker/commit/c6288818bccdb9b200bb7d8f78f3e1ec5795e4b3) by Flamur Gogolli).
- Move complex Makefile logic to dev-tools scripts ([5a64040](https://github.com/awslabs/open-resource-broker/commit/5a64040322715b4a34b8d72b9879057af40afd49) by Flamur Gogolli).
- Fix Makefile target naming to follow ci-* pattern ([cf1c2d4](https://github.com/awslabs/open-resource-broker/commit/cf1c2d4e18382253fc39976cea62574a575cab0b) by Flamur Gogolli).
- Consolidate git setup into single git-ci-setup target ([d406143](https://github.com/awslabs/open-resource-broker/commit/d40614324ddb222849050d87d994aca7df280e46) by Flamur Gogolli).
- consolidate FleetTagBuilder to utilities and enhance functionality ([117e85b](https://github.com/awslabs/open-resource-broker/commit/117e85bfce766b0136cf708ea5ae5b198c970570) by Flamur Gogolli).
- move test-docker.sh from tests/ to dev-tools/scripts/ ([9b08de5](https://github.com/awslabs/open-resource-broker/commit/9b08de598308401b886e2e1cee85df9ba2f71160) by Flamur Gogolli).
- rename validation targets for clarity ([f26317b](https://github.com/awslabs/open-resource-broker/commit/f26317bb58725b0eac8b3e67c06850a95a4f7edc) by Flamur Gogolli).
- centralize all metadata to project.yml/pyproject.toml ([d47a79e](https://github.com/awslabs/open-resource-broker/commit/d47a79e2c0ae61d4e8e04b76dfb524a5f7e063c5) by Flamur Gogolli).
- remove redundant version definitions ([7c47f9d](https://github.com/awslabs/open-resource-broker/commit/7c47f9dbbaf28d824398d8439acc0de0e0fb2002) by Flamur Gogolli).
- standardize strategy pattern across storage, scheduler, and provider ([501f9ae](https://github.com/awslabs/open-resource-broker/commit/501f9aecd9b59a7e12da26e8d2c5592d5f3f5eec) by Flamur Gogolli).
- remove overuse of 'proper' and clean up comments ([002739b](https://github.com/awslabs/open-resource-broker/commit/002739b378012e0486758eba7948b300c0129dfe) by Flamur Gogolli).
- legacy/migration provider configuration code ([2c3d2a5](https://github.com/awslabs/open-resource-broker/commit/2c3d2a55ba3c5c37bf849563b6e832148b374088) by Flamur Gogolli).
- configuration files and ensure schema compliance ([fa25661](https://github.com/awslabs/open-resource-broker/commit/fa25661a7a7cf2680db420cc406bad2dbb46577c) by Flamur Gogolli).
- extract format logic to script following project patterns ([db26f55](https://github.com/awslabs/open-resource-broker/commit/db26f55209aa0db835290b02feeffea24f45d47a) by Flamur Gogolli).
- replace custom unused import detection with autoflake ([8d2cd33](https://github.com/awslabs/open-resource-broker/commit/8d2cd335b8c79066fa482d3d0398c6b95fa9ad20) by Flamur Gogolli).
- rename DEFAULT_PYTHON to DEFAULT_PYTHON_VERSION for clarity ([21814fa](https://github.com/awslabs/open-resource-broker/commit/21814fa4c9d1f4f3e927eb576f904a4d67993ee6) by Flamur Gogolli).
- use Makefile as single source of truth for container workflow ([7aeaf9f](https://github.com/awslabs/open-resource-broker/commit/7aeaf9fc46b230112d2a8ef8e4fa0c6572018de8) by Flamur Gogolli).
- move complex CI documentation logic to dedicated scripts ([5008ae0](https://github.com/awslabs/open-resource-broker/commit/5008ae057971c4910b7b8f4f2602cbee847a45e9) by Flamur Gogolli).
- consolidate documentation workflow and remove GitLab dependencies ([4186be3](https://github.com/awslabs/open-resource-broker/commit/4186be3b89e76b23f070381f4880e24ff9c2609a) by Flamur Gogolli).
- consolidate documentation system with consistent versioning ([1bb3bb8](https://github.com/awslabs/open-resource-broker/commit/1bb3bb85883edc3487b86a3d7d54cca5785ea823) by Flamur Gogolli).
- update CI to Python 3.13 and clarify fast test labels ([b0d328f](https://github.com/awslabs/open-resource-broker/commit/b0d328f76d2c79c489452992aa948857cd174c68) by Flamur Gogolli).
- implement granular CI jobs with tool names for better visibility ([02a0826](https://github.com/awslabs/open-resource-broker/commit/02a0826f45b5594a9d6a9e592fad31e389dbabaa) by Flamur Gogolli).
- extract Python scripts from YAML and use Makefile targets ([dd2af81](https://github.com/awslabs/open-resource-broker/commit/dd2af817fe167b013f709c72f7836b2e85a8d50e) by Flamur Gogolli).
- align Makefile targets with consolidated workflows ([797f282](https://github.com/awslabs/open-resource-broker/commit/797f2824e33a63032b7664ea88e832aae3e9b107) by Flamur Gogolli).
- merge SBOM generation into publish workflow ([d982660](https://github.com/awslabs/open-resource-broker/commit/d98266090cf82340b50e7454362725aeebc63be1) by Flamur Gogolli).
- consolidate security workflows to eliminate duplication ([c3dbf9d](https://github.com/awslabs/open-resource-broker/commit/c3dbf9dd2f17a4e01424f19a2d4a54bb54df8858) by Flamur Gogolli).
- optimize test execution to eliminate duplication ([5388d0f](https://github.com/awslabs/open-resource-broker/commit/5388d0fddbd56c616f2e89217891e9e438341f1c) by Flamur Gogolli).
- move CI validation scripts to dev-tools directory ([ddb0fc5](https://github.com/awslabs/open-resource-broker/commit/ddb0fc50f8a858448c57bc54facd3e73ef22263c) by Flamur Gogolli).
- remove marketing language from workflow descriptions ([f80b9bd](https://github.com/awslabs/open-resource-broker/commit/f80b9bd115f3294c64405d3b4ca5bebb7e9b9c0c) by Flamur Gogolli).
- remove marketing language from development scripts ([409b6c1](https://github.com/awslabs/open-resource-broker/commit/409b6c12f60cd54fbeea889c8941a6b0dd96d868) by Flamur Gogolli).

## [v0.1.0rc0](https://github.com/awslabs/open-resource-broker/releases/tag/v0.1.0rc0) - 2025-07-21

<small>[Compare with v0.1.0a1](https://github.com/awslabs/open-resource-broker/compare/v0.1.0a1...v0.1.0rc0)</small>

## [v0.1.0a1](https://github.com/awslabs/open-resource-broker/releases/tag/v0.1.0a1) - 2025-07-09

<small>[Compare with v0.0.1rc1](https://github.com/awslabs/open-resource-broker/compare/v0.0.1rc1...v0.1.0a1)</small>

## [v0.0.1rc1](https://github.com/awslabs/open-resource-broker/releases/tag/v0.0.1rc1) - 2025-04-30

<small>[Compare with v0.0.1rc0](https://github.com/awslabs/open-resource-broker/compare/v0.0.1rc0...v0.0.1rc1)</small>

## [v0.0.1rc0](https://github.com/awslabs/open-resource-broker/releases/tag/v0.0.1rc0) - 2025-03-16

<small>[Compare with v0.0.1a1](https://github.com/awslabs/open-resource-broker/compare/v0.0.1a1...v0.0.1rc0)</small>

## [v0.0.1a1](https://github.com/awslabs/open-resource-broker/releases/tag/v0.0.1a1) - 2025-03-05

<small>[Compare with first commit](https://github.com/awslabs/open-resource-broker/compare/0a095188e2424c340db472780731ac3942829c6d...v0.0.1a1)</small>
