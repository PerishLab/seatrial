# Seatrial

本仓库遵循[PerishLab 交付治理](https://github.com/PerishLab/.github/blob/main/GOVERNANCE.md)：Issue 是有界工作的持久账本，拉取请求记录确切变更与验证；其中“Integration testing”规定集成测试边界，本文件仅记录 Seatrial 的领域约束。

## Question

Seatrial 以独立可复现的黑箱场景验证已发布程序对外承诺的行为，承担过去由各产品各自搭建、难以复核且容易依赖内部实现的集成验证成本。场景通过 HTTP、CLI、wire protocol 和程序文档规定读取的文件驱动被测程序。

## Responsibility

`crates/cli` 负责通用 CLI、场景选择、准备及并发执行；`crates/lib` 只提供与产品无关的进程、制品、文件和 Docker 能力；`scenes` 保存 TOML 入口及相邻场景程序；`seatrial.toml` 声明产品，`.runseal` 保存惰性测试资源。产品专属准备与断言留在场景。仅发布通用 `seatrial` runner；Dynet wire fixture 和 Keel driver 是过渡场景输入，不是产品 runner。Radicula 独立程序仅链接其公开 API，通用 runner 不依赖 Radicula。

## Invariants

- 场景只验证产品承诺，不依赖产品 crate、源码 checkout、私有接口或测试开关；唯一例外是 governance 允许的纯公共库一致性测试。失败产品行为对应 README Bug 与 manifest `default = false`、`bug` 引用，修复前不进默认套件。
- 第一方产品跟随 channel，不固定版本；解析 `<authority>/v1/channels/<channel>.json` 并校验 seal、所有下载制品的 digest。第三方 image 使用精确 tag。可选 `[product.placement]` 仅接受 `linux-x64-deb`、明确 `entry` 和完整规范 `paths`；默认仍使用 Linux tar 与产品名主程序。Debian 2.0 仅接受一个 control 和 data member，gzip 或 XZ；不运行安装脚本。包与解码 payload 各限 64 MiB，单文件限 32 MiB，LZMA2 每块解码内存限 64 MiB；文件须为互异、常规、可执行条目，缺失、重复、非规范或不支持输入均拒绝。记录 placement 与 seal/archive 身份。Debian 下载要求 probe curl >=8.4，并在传输中及解码前限包大小。
- 场景从 `[scenes]` 经 Depot 独立解析；channel pointer 必须匹配已验证的 version standing，不回退 checkout。`--scenes` 是显式本地开发覆盖。Portable root 的 `bundle.toml` 显式映射 case/group；缺失或旧式 index 须在建 lane/prepare 前拒绝。Case 默认值决定选择，setup 只承载 products/prepare/timeout。Format2 只接受 generation 与 host/v1，run/v1 保留完整 Scene binding。setup control 必须在声明 material root 内；不向 parent 查找、不按 basename 别名。Depot metadata 不得进入 execution root。稳定发布使用 tagged `crates/cli/consign-scene.sh`，以 `scenes/release.toml` 为 root index，并在 dispatch 前核对稳定 case 选择。
- 每次运行一个 `st<hex>` lane。容器、network、volume 均带 `perish.owner=seatrial` 与 `perish.lane=<ns>`；不发布 host port。probe 在 lane 内访问被测程序，程序按 `<component>.<ns>.internal:8080` 提供服务。Teardown 删除 lane 标签资源并报告残留。每个 case 独占新 volume、SQLite 文件或 Postgres database；case 并行且不得重置共享状态。仅可用自身 store 工具（Postgres 容器内 `psql` 或固定 SQLite image 的 `sqlite3`）按 operator 可做方式观察或破坏该 store。
- 报告绑定实际 runner、解析材料及执行/清理结果，是观察证据而非 promotion credential。Guard 只检查 runner source，不运行套件；phase 1 运行不设门禁，结果供关联 Issue 人工取证。Source code 不写注释。
- 场景只消费正式发布 CLI、HTTP/wire 与文档配置。Bagua 公共 Wire 14 场景需校验二进制帧与增量画面，验证真实 PTY 输入/输出、身份与生命周期、拒绝原子性、恢复、历史和清理；fixture 不是终端兼容性或人类 UX 证明，不读写 host clipboard、不提交 prompt。synthetic provider、局部代理及诊断输出不得冒充真实 provider 兼容性。
- Dynet UDP 观察需覆盖双目的往返、出口故障/worker 中止及恢复、fragment suppression、32-session 上限和 UoT 移除后的 ICMP；QUIC 互通与真实设备观察另行取证。
- Ensign/Runseal 场景隔离实际交换与 inert issuer 拒绝；sudo、signing、consumer 各用独立 volume，serve 不挂载 sudo。不得读取或导出 bearer/private state，不访问真实 STS 或云权限；已签 JWT 撤销、供应商 trust/权限及实际账户接受仍属独立运维资格。
- Hardrig live Tencent 场景仅显式运行：使用非秘密 account/principal 与只读 seed 路径，seed 原样复制到 lane 私有 volume，原件不解析不修改，仅 Runseal 操作副本；缺输入先拒绝，不登录、续期、购买或变更云资源。库存/catalog 查询不证明价格、配额、库存或可采购性，且永不进入默认套件或 Guard。
- Concord provider fixture 只允许所需有限读写，禁止 live GitHub 凭据/写入；未知观察不得转成成功、不得伪造状态或重放不确定写入。远程 Project 操作不得因此授予本地 workspace 权限。Linux 资格不推断 Windows/macOS 或 candidate/stable 内容等价。
- Plumb cache/lock 场景只驱动发布 CLI；合成源码是诊断输入。合成 Rust helper 可编译但不得执行。缺少承诺支持的工具/范围必须失败，不能 skip 成功；本地 overrides、源码 Guard 和历史通过不能代替已发布场景与指定制品的正式资格。失败、超时、取消和清理证据均须保留；SIGKILL、逃逸进程组等编排残余不属于产品清理保证。
- Radicula 通过单独公开 API 程序验证真实 Redis wire fault、租约/fencing/restart epoch；只用自身 Redis key、lane namespace 与 owned service，不触及共享 Redis、host route 或凭据。未知 mutation 不盲重放，lease 失效不表示旧执行已终止；通过且清理未确认不构成充分证据。
- Seatrial placement 场景以独立 `dpkg-deb` reference 校验 Locus Debian 服务文件与版本，并拒绝非规范 placement；不运行 maintainer scripts、共享服务或 runtime Cargo build。可选 service diagnostic 不增加规范覆盖，也不替代正式 Scene qualification。

## Non-goals

本仓库不实现产品行为、不复制产品内部单元测试、不运行云端 mutation、不提供通用产品测试 endpoint 或产品专属 runner 分支。场景断言不替代真实供应商、设备、桌面 UX、跨平台、发布安装、stable promotion 或部署验收。场景输出不会自行关闭 Issue、授予 promotion 或将 phase 1 变成门禁。

## Authorities

权威策略为上述 canonical GOVERNANCE.md；产品承诺由对应产品公开 CLI/API、wire protocol、文档、channel standing 与正式制品界定。场景输入和分发以 `seatrial.toml`、`scenes/**/bundle.toml`、case manifest、Depot catalog/generation 及其 native run/v1 报告为准。实现边界见 `crates/cli`、`crates/lib`、`scenes`；发布入口为 `crates/cli/consign-scene.sh`。结果以报告中的 runner、产品版本/commit/seal/archive digest、image/scene binding、断言和 teardown 记录为准；source/local override 只属开发证据。

## Verification

先查 `git status --short` 与 `git diff --check`。用 `plumb doctor .` 检查治理结构及仓库 Guard；核对无 `document.charter-skeleton` 与 `unknown to the skeleton` findings，并区分已知 first-party crate `[deps]` 滞后项。场景源码检查只能证明材料就绪；正式资格须运行已发布完整 Scene generation、正式 runner/runtime 和确切候选制品，检查完整报告及 lane 清理。需要执行场景时使用 `seatrial run` 的正式公共 CLI，并保存新建 report；`--scenes` 明确标记为本地开发证据。

## Exit

若场景职责形成独立可交付领域且有自己的完整契约、权威和验证路径，则 Split；多个场景边界长期重叠且共享生命周期与验收时 Fuse。产品源码或真实外部资格应交回对应产品/运维 Issue，并由原生 Issue 记录证据与未决项。场景已被正式消费者取代、无剩余验证责任且材料/报告谱系可追溯时 Retire；删除或迁移不得抹去历史 Issue、缺陷和资格证据。
