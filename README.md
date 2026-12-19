# Seatrial

Seatrial checks released PerishLab programs through their public interfaces.
Independent consumers also exercise published library APIs. The generic
runner remains independent of product code.

Every run is one lane. It gets a fresh namespace, and its network and volumes
are labelled with `perish.owner` and `perish.lane`. No host port is
published, and teardown leaves nothing labelled with the lane.

## Running

On Linux with Docker, use the distributed generic `seatrial` executable and a
`seatrial.toml` configuration:

```sh
seatrial run --report result.json
seatrial run --case writer --report writer.json
```

The default scene source is `[scenes]` in that configuration. It resolves the
Depot channel once, verifies its version standing, generation and object bytes,
and executes the resulting temporary material. The pilot follows the stable
scene channel and Plumb's published `rc` channel independently. A missing,
inconsistent or unreadable source refuses; it never falls back to a checkout.
The host needs no Rust toolchain for the portable writer bundle.

For scene development, select an explicit local root:

```sh
cargo run --release -- run --scenes scenes --case simplex-wangluo
cargo run --release -- run --scenes scenes/plumb --case writer
```

The CLI lives in `crates/cli`; `crates/lib` supplies scene-independent
execution, artifact verification, file snapshots and lane management.
Product-specific programs stay in scenes.

`scenes/plumb/writer/writer.toml` declares the exact case ID `writer`.
A scene command runs on the host from a fresh snapshot of its declared material
root; adjacent scripts may drive Docker and other tools directly. `--scenes`
selects a local catalogue root, and `--case` selects exact declared IDs.
The aggregate defaults select the four Simplex cases and twelve Bagua cases.
Optional suites have independent roots. Selection uses exact case IDs.

```toml
products = ["plumb"]
image = "plumb"
timeout = 120
command = ["sh", "-eu", "writer.run.sh"]
```

`products` names channel configurations in `seatrial.toml`; `image` optionally
names a product's configured runtime image. That root configuration remains
the sole owner of channels, release authorities and image references. `timeout`
is the positive command budget in seconds, starting after preparation, and
`command` is an argv list. Unknown fields are refused. There is no expression,
step or assertion language.

The command receives `SEATRIAL_LANE`, `SEATRIAL_VOLUME`, `SEATRIAL_SCENE` and
`SEATRIAL_WORK`, plus `SEATRIAL_BINARY_<PRODUCT>` for each verified product
and `SEATRIAL_IMAGE` when selected. The scene snapshot hash, product commit,
archive digest and actual runtime image digest are printed with the result.
Snapshot identity includes adjacent file names, contents and permissions;
symbolic links and special files are refused. Scene code owns its business
setup and assertions. The writer's original business script is unchanged.

Every repository development root declares its entry points and material groups
in `bundle.toml` using format2. Only indexed manifests are cases; adjacent TOML
files remain ordinary assets. Without `--case`, manifest `default` values select
the run. Excluded cases remain explicitly selectable. A group's explicit
`setup` identifies its control file; directory ancestry supplies no setup.

## Publishing the stable Scene

Check out the exact annotated stable marker in a clean worktree. An operator
with Depot publication authority runs the tagged source's publication entry
point from that worktree under their authorized Runseal profile.

```sh
runseal :liberte sh crates/cli/consign-scene.sh v0.6.3
```

The command stages only the marker's tracked Scene materials and installs
`scenes/release.toml` as the publication root's `bundle.toml`. Before it
dispatches to Wharf, it runs the same selector used by `seatrial run` against
the release index and checks the stable IDs in the release selection test.
The four Simplex consumers replace the retired Keel cases in that index.
Review changes to the stable ID set explicitly.

After Wharf settles, verify the exact marker's Depot version standing and
compare it to the stable channel pointer. Verify the generation manifest and
root index digests and confirm the declared IDs resolve in the lodged material.

## Explicit case mappings

Bagua's independent catalogue is `scenes/bagua`: `bagua-workspace`,
`bagua-lifecycle` and `bagua-flow` drive the verified RC executable through
wire v2, its public CLI and real case-owned PTYs. The scene README specifies
the assertions and qualification boundary. The runtime follows Images stable;
no product source or runtime Cargo build is involved.

Bundle format2 separates stable IDs from manifest locations and material roots:

```toml
format = 2
[[groups]]
id = "concord"
root = "concord"
setup = []
binding = "generation"
profile = "host/v1"
[[cases]]
id = "context"
manifest = "concord/context.toml"
group = "concord"
```

The exact top-level fields are `format`, `groups` and `cases`. Groups have
`id`, `root`, `setup`, `binding` and `profile`; cases have `id`, `manifest` and
`group`. Each namespace has unique IDs of 1..64 lowercase ASCII letters,
digits, hyphens or underscores, with at most128 groups and cases. Manifest
paths are unique. Lookup and reports use only the declared case ID; filenames,
basenames and former qualified paths are not aliases.

Paths are canonical Scene-relative POSIX paths, at most255 bytes and16
components, using ASCII letters/digits/`._-`. Empty, dot, dot-dot, absolute,
drive, URI, symlink and special-file paths refuse. A generation group may use
`.` as its entire root. Group roots must be disjoint; declare one group for
an identical root. Each manifest and setup control must lie inside its root.
`setup` is mandatory: `[]` means no setup control lookup, while `["path"]`
selects that one Scene-relative control file. An ordinary asset named
`suite.toml` is not parsed implicitly. All indexed manifests and explicit
controls are validated, including unselected groups.

The runner snapshots all selected groups before any prepare command. A
changed setup control or repeated actual group digest refuses execution;
run/v1 requires groups with unique digests and exact case coverage. Cases
still execute concurrently after preparation, with their own stores and the
normal lane cleanup. Only explicit format2 catalogues are supported. Missing
indexes, legacy formats, inferred setup and basename/path aliases are refused
before lane creation or preparation. Case manifests alone own default selection;
setup controls accept products, prepare and timeout, with no suite-level default.
All formal and local entry points must migrate before using this runner.

Only `generation` with `host/v1` is supported. Hosts keep their existing
execution capabilities; material roots do not promise confinement. Reports
remain `seatrial.run/v1`, and qualification still binds the complete
authenticated Scene generation, runner and current consumer requirements.
Moving files or changing an unselected asset still needs a fresh qualification.
Selected-material binding and new profiles refuse without host fallback.

For the audited shared Scene migration, `context`, `release` and `writer`
remain stable IDs. Global diagnostic IDs change explicitly:

| Previous shared-root name | Format2 ID | Local development selection |
| --- | --- | --- |
| `lock/joint` | `lock-joint` | `--scenes scenes/plumb --case lock-joint` |
| `lock/required` | `lock-required` | `--scenes scenes/plumb --case lock-required` |
| `radicula/redis` | `radicula-redis` | `--scenes scenes/radicula --case radicula-redis` |

The local bundles use format2. Publish a shared format2 Scene only after
installing the containing formal runner and auditing its current declarations
and direct callers. Historical pass/v1 credentials keep their whole-generation
meaning; no target product binary needs republishing merely to move Scene files.

The release declaration ships only the generic Linux `seatrial` executable.
The Dynet wire fixture remains a development input during migration.
Runner distribution and Depot consumption are tracked in
[the independent writer pilot](https://github.com/PerishLab/seatrial/issues/32).

An explicitly selected setup control optionally declares one `prepare`
command, its command timeout and shared `products`. In format2, case manifests
own default selection; a setup control's `default` field does not select cases.
The runner prepares every selected group before starting its cases concurrently, using
one lane and one verified product resolution per invocation. There is no
nested inheritance or business-step language. An excluded broken case uses
`default = false` and its `bug` reference and remains explicitly selectable.

`SEATRIAL_SOURCE` names the original group directory; `SEATRIAL_SCENE` is its
snapshot and `SEATRIAL_WORK` its writable run directory. Configured images are
available as `SEATRIAL_IMAGE_<NAME>`, verified products additionally provide
`SEATRIAL_BINARY_<PRODUCT>` and `SEATRIAL_VERSION_<PRODUCT>`. Source changes
during preparation are refused. Guard tests runner source without running
the Docker suite.

`--report <NEW_FILE>` reserves a new file with owner-only permissions and writes
one JSON `seatrial.run/v1` report at completion, including preparation failures.
It records the running binary's SHA-256, platform, resolved scene pointer,
executed group snapshots, product channel/version/commit/seal/archive digests,
selected runtime image digests, case verdicts and elapsed times, and the lane's
cleanup result. Local scenes have no Depot pointer. An incomplete run, failed
cleanup or cancellation cannot report success. Reports are observations, not
signed attestations; consume the command's exit status as well. Existing files
are never overwritten. A report write failure is an operational failure.

Cases include the command's numeric `exit` when available (otherwise null).
A scene can append bounded JSON lines to `SEATRIAL_EVIDENCE` (64 KiB total).
The last valid checkpoint appears as optional case `evidence`. A malformed
stream or a checkpoint short of `complete` fails the case even on exit zero.
Scenes that write nothing keep the existing command verdict. Report errors
summarize failed stages or status codes. Detailed diagnostics stay on the console.

Reports additionally carry a flat `stages` list: `configuration`, `scene`,
`selection`, `lane`, `artifacts`, `preparation`, `execution` and `cleanup`.
Each entry records its start offset from the run, elapsed seconds and `ok`.
Only stages that started are listed; failures keep their elapsed time, and
cleanup is measured independently. An execution stage passes only when every
selected case passes. Case times can overlap during parallel execution;
stage times are sequential. Total time includes work outside these spans.
Timing is observational and preserves the command's original result semantics.

Timeout, Ctrl-C and SIGTERM terminate the scene process group and wait for its
command before lane teardown. Cancellation exits 130. Failed commands retain
stdout, stderr and status; cleanup errors are reported alongside the original
failure. Every cleanup attempts containers, volumes and network, then reads
back remaining resources. Cleanup failure retains the working directory for
inspection. An uncatchable SIGKILL cannot run teardown. Scene commands are
trusted repository programs using the host's ordinary tools, not a sandbox.

## Simplex public library cases

Run the four default cases together with a fresh report path.

```sh
cargo run --release -- run --scenes scenes/simplex --report simplex.json >simplex.log 2>&1
```

The Linux host needs Docker, Python 3.11+ with cryptography, curl, OpenSSL 3,
GNU tar and gzip. The runner resolves Simplex through its stable channel.
Each default case downloads the exact scope/name/version/channel in
`scenes/simplex/parcels.toml` from `https://simplex.perish.uk`. It verifies
both SHA-256 digests, checks the seal against the source and follows the
published dependencies recursively. Each case builds a thin `.sx` consumer
in a private workspace and store. Probe workspace `terms` are declared by the
consumer, never copied from a producer lemma or candidate workspace. Enigma
declares `aad`; a probe that omits it must fail with `lexical.vocabulary` against
both the published quadruplet and a candidate-source seal of the same
`source.tar`. Keel reuses the same isolation with `journal` and `lsn`. Reports
keep published vs candidate origin, coordinate, seal, source, api, abi and probe
digests. No test binary enters a production library.

For these four cases, `evidence.stage` tracks `tool`, `fetch`, `build`, `run`
and `complete`. `tool_sha256` identifies the compiler executable alongside
the product version in `products`. Each `inputs` entry contains the resolved
`coordinate`, SHA-256 digests `seal` and `source`, and a `candidate` flag
for a locally generated seal over published source. Published inputs appear
only after both digests, seal and manifest match, including during recursive
resolution. Unresolved or unverified inputs are absent. `probe_sha256`
identifies the published probe and `child_exit` records an escaping subprocess
failure. Null means unavailable. Check the case verdict, overall `ok` and
`cleanup` even when a checkpoint says `complete`.

- `simplex-wenzi` exchanges nested ustar/gzip files with GNU tools in both
  directions and checks paths, modes, binary data and traversal refusal.
- `simplex-enigma` checks ephemeral X25519, Ed25519, HKDF and HMAC against
  OpenSSL. Enigma 0.2.0 exposes P-256 verification, so OpenSSL signs that
  specimen. Python cryptography checks both directions of ChaCha20-Poly1305
  and AES-GCM with associated data and a negative tag test.
- `simplex-wangluo` uses lane-only TLS 1.3 and DNS peers. It checks SAN and
  trust failures, REST, resolver failover, truncated UDP to TCP, signed S3
  conditional writes, SSE events and deadlines. Only its probe container
  uses `seccomp=unconfined` for Simplex io_uring. No host port is published.
- `simplex-keel` repeatedly kills a transaction writer with SIGKILL, reopens
  the same files and verifies committed keys and values, alternating roots
  and WAL replay. This checks process crashes, without simulating power loss.
- `simplex-compare` (`default = false`, `role = "diagnostic"`) is an opt-in
  read-only compiler comparison case excluded from the default suite and
  release gate. Run `sh -eu scenes/simplex/compare/run.sh --help` for full
  options. Given `SIMPLEX_CANDIDATE=/abs/path/to/simplex` (plus optional
  `SIMPLEX_CANDIDATE_ORIGIN`, `SIMPLEX_CANDIDATE_TARGETS`, and
  `SIMPLEX_SEAL_EVOLUTION`), it compares the candidate compiler against the
  formal `$SEATRIAL_BINARY_SIMPLEX` in isolated temporary `--home` stores and
  workspaces across two pinned real specimens: `perish/enigma/0.2.0/stable`
  (small lemma) and `perish/keel/0.34.0/stable` plus Keel baseline `v0.1.0`
  specs `evolve/codec/format.sx` and `gate/recover.sx` (large application).
  It checks three stages without stopping at the first mismatch:
  `seal_capacity`, `seal_read_build`, and `runtime_behavior`. Compatibility
  requires matching stage pass/fail outcomes, semantic `source`/`api`/`abi`
  identity (with explicit `SIMPLEX_SEAL_EVOLUTION` declaration when ABI
  layout intentionally evolves), and identical deterministic probe/spec exit
  codes and outputs; native machine-code binary SHA-256 differences are
  recorded without failing normal compiler evolution. Non-host targets in the
  declared target matrix and skipped downstream stages remain explicit
  `status: "not-run"` entries with reasons. Keep the stdout JSON log alongside
  the `seatrial.run/v1` report for per-specimen and per-stage timings and
  difference details. This rapid comparison screens compiler regressions
  before promotion and does not replace Keel's full 146 unit specs, the four
  default `scenes/simplex` normative cases, cross-platform execution, or
  formal Depot qualification.
- Select `--case simplex-rebuild` on Linux x86_64 to diagnose reproducibility
  and cache reuse with the resolved compiler and the pinned Wenzi and Wangluo
  parcels. It builds a consumer in two workspaces with two library roots,
  compares executable bytes, runs both exit paths, and checks cold and warm
  compiler events. Separate probes check seal size, tail changes and source
  paths, including a local import sharing a name with a real cached module.
  Simplex v0.9.5 embeds the library root in diagnostics
  ([#695](https://github.com/PerishLab/simplex/issues/695)) and recompiles
  valid large seals on warm builds
  ([#694](https://github.com/PerishLab/simplex/issues/694)).
  This diagnostic stays outside default selection and release qualification.
  Keep its stdout JSON with the run report to distinguish acquisition,
  compilation, cache behavior, execution and byte differences.
- Select `--scenes scenes/simplex --case simplex-pipe` on Linux x86_64 to
  diagnose [Simplex #701](https://github.com/PerishLab/simplex/issues/701).
  A standalone `.sx` consumer checks how `process.write` handles a child
  closing its input early, including short writes, and verifies that the
  parent survives and reaps the child. This diagnostic uses the resolved
  compiler without external library fixtures. It stays outside default
  selection and release qualification.

Keep the log with the run/v1 report. The report records lane, products,
case verdicts and cleanup. Each default case emits a JSON line to stdout
with the lane, compiler, parcel digests, API, ABI and probe identity.
Wangluo includes timed observations for PerishLab/osistack retirement.
Local `--scenes` runs provide development evidence. Formal Depot qualification
is tracked in [#168](https://github.com/PerishLab/seatrial/issues/168).
The former Postgres/SQLite service suite was retired in
[#165](https://github.com/PerishLab/seatrial/issues/165). Historical Keel
defect evidence remains in [#68](https://github.com/PerishLab/keel/issues/68),
[#69](https://github.com/PerishLab/keel/issues/69) and
[#73](https://github.com/PerishLab/keel/issues/73).

Phase 1 runs provide Issue evidence only.

## Plumb writer

The opt-in `writer` case runs from the Plumb catalogue. It follows
Plumb's configured channel, verifies the downloaded archive, and drives the
released `plumb follow` CLI in the Images environment. Git repositories and
the data home belong to a fresh lane volume. A controlled `gh` executable
answers the three allowed provider reads and refuses every other operation.
The case checks that a foreign operator is refused and that the source,
local and remote refs, and registered worktrees stay unchanged. It uses no
product crate or private state format. Teardown runs after a failed trial too.

This proves the command boundary against a controlled provider, not the real
GitHub service. It covers the first-discovery refusal only; the existing
seated and publication-stage tests remain in Plumb until their guarantees
are carried over. It is not a candidate-artifact gate and does not replace
the current per-commit regression tests (PerishLab/seatrial#21,
PerishLab/.github#136).

## Encrypted Dynet control

`cargo run -- run --scenes scenes/dynet --case dynet-control` explicitly selects the coupled Dynet and
Secrets trial. It follows their configured channels and the existing Plumb
runtime image, records artifact/image identities and builds its own small Rust
DNS fixture. The host needs `jq`, `rg`, Docker and `/dev/net/tun`; the client
container gets NET_ADMIN only in its isolated shared namespace. Its disposable
filesystem installs Debian trixie's exact `iproute2=6.15.0-1` fixture tool and
prints that package version. See the [Debian package record](https://packages.debian.org/trixie/amd64/iproute2).

The scene provisions an owned persistent TUN interface and routing-table alias
through ordinary OS interfaces. It checks configuration activation and route
projection, without claiming system resolver takeover or commercial VPN egress.
API, publisher and device use separate filesystems; only their network namespace
is shared, making the SDK's literal-loopback HTTP origin truthful. The API is
reachable as `api.<lane>.internal:8080` from the probe. No host port is published.
The API sees a pinned public publisher root, opaque bundles and digest-only
credentials; it never mounts the signer or device identity.

The flow checks encrypted URL application, subscription and heartbeat, restart
from confirmed cache with the API stopped, generation/conflict refusal, durable
revocation across an offline restart, higher-generation recovery and API-token
denial without a false stop claim. It also drives encrypted file input, invalid
payload masking and the client's received-generation floor through the public
CLI. SQLite observation uses the configured pinned SQLite image against only
this case's store. Lane teardown removes all stores, containers and namespace.

## Forwarded Dynet gateway

`seatrial run --scenes scenes/dynet --case dynet-alias` runs the opt-in
DNS alias gateway trial for PerishLab/dynet#173. A private VMess endpoint
and two fixture DNS authorities exercise the original cluster and direct
path. A dual-stack client checks the peer address observed by the TCP
server. Shared ownership conflicts are checked in both orders, on warm
answers, after expiry and after a gateway restart.

`cargo run -- run --scenes scenes/dynet --case dynet-gateway` selects an opt-in
LAN/WAN gateway trial. Its standard-library wire helper builds inside the scene
material root. An unrelated client and router-originated DNS remain controls;
closed and silent proxy nodes receive concurrent unique protected DNS requests.
Direct DNS/HTTP must remain positive while protected DNS and a held destination
refuse direct escape. Counter evidence proves both directions of TUN forwarding
and admission to the worker's internal TCP listener.
Unclaimed direct traffic keeps its kernel path and may still use flow offload.

The fixture owns representative fw4 INPUT and forward policies and a software flowtable.
Both clients first establish held HTTP connections and must actually report
`OFFLOAD`. An earlier ingress fence interrupts only the selected offloaded
connection. Source-only conntrack retirement and two explicit TUN admission
rules prepare capture of the explicit fixture destination range; the unrelated
held connection must survive throughout.
INPUT denies the recirculated TUN connection, and selected HTTP must fail before
an exact internal TCP rule restores it. A foreign process also listens on TCP53
at the TUN address. Selection joins listening socket inodes with the worker's
open descriptors, excludes that foreign socket and admits only the owned TUN,
spare/seat address pair and worker port. Both denial and admission are counted. The
configured TCP DNS listener is separately proved PID-owned and excluded from
that data-listener selection. The standard-library fixture serves UDP and TCP
DNS; a truncated UDP reply requires a TCP retry with a full large response.
Fragmented length-prefix input, pipelined IDs and connection reuse must work.
Direct TCP DNS joins UDP/HTTP controls during protected-node pressure, while
protected TCP DNS remains closed. The original formal TCP refusal is tracked
in [Dynet#152](https://github.com/PerishLab/dynet/issues/152).
Withdrawal fences before stopping the worker, then proves quiescence before
explicit down and removes only its exact tagged admission rules. A fixed UDP
source port proves DNS DNAT state survives rule removal; source-only conntrack
retirement must restore that same client port after the explicit test ends.
The original fw4 ruleset must match again. No global conntrack or flowtable
flush is used, and unknown ownership or failed observations refuse.

Only generated fixture identities and labelled lane resources are used, with
no host ports or production nodes. Disposable Debian trixie containers install
`iproute2=6.15.0-1`, `nftables=1.1.3-1` and `conntrack=1:1.4.8-2`. The worker has
512 descriptors and 512 MiB of address space. This is a diagnostic, not native
OpenWrt, PPPoE, procd, hardware offload, IPv6/DoH, commercial throughput or
long-duration qualification. An explicit temporary pins file may follow the
Dynet RC channel; reports bind the exact resolved bytes and material digest.

A product configuration may list `binaries = ["secrets-api"]` to request extra
executables from the same verified archive. The product-named executable remains
`SEATRIAL_BINARY_<PRODUCT>`; `SEATRIAL_BINARIES_<PRODUCT>` is a JSON map of all
selected executable names to local paths. Selection rejects unsafe/repeated
names, duplicate archive members, non-regular members and missing executables.
The archive is fetched and checked once for the selected channel identity.

An image pinned by both exact tag and SHA-256 may reuse the matching local
repository digest, which is printed explicitly. Mutable channel images still
require a fresh pull. This does not substitute a different digest on failure.

A product image without a tag follows its resolved release marker. An explicit tag or digest retains its meaning.

## Explicit peer images

A case may declare `images = ["ensign"]` alongside its primary `image`.
These at most four unique product selectors resolve through the same channel
configuration, verified product artifacts and image recorder before execution.
No raw image URL or release pin is accepted. Each declared peer receives its
immutable `SEATRIAL_IMAGE_<PRODUCT>` digest, overriding its configured template;
the primary also receives that digest under its product name and SEATRIAL_IMAGE.
The run/v1 image records retain every actual reference/digest. Setup controls
remain products/prepare/timeout only; peer declarations belong to case manifests.
