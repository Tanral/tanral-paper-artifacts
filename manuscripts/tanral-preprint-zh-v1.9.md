# Tanral：面向跨工具链编码智能体的云端协同控制面

**英文题目**：  
*Tanral: A Cloud Coordination Control Plane for Cross-Harness Coding Agents*

**作者与单位**：  
**Zidan Zhu** · Universal Artificial Intelligence Research Institute, Inc.（`zidan.zhu@uairi.org`）  
**arXiv 分类**：`cs.SE`（Cross-list: `cs.MA`）  
**稿件版本**：`v1.9 正式版`（arXiv 预印本中文正式版：双公开基准 + 敏感性核验 + 配对策略消融 + 全量书目勘误与离线可重算归档）

---

## arXiv 元数据短摘要（Short Abstract for arXiv Submission, < 1,920 chars）

> **English Abstract (1,570 chars)**:  
> Concurrent native coding agents (e.g., Codex CLI, Claude Code, OpenHands) running across separate machines lack a shared local orchestrator or shared filesystem, and teams rarely hand repository hosting or Git write credentials to a third party. We present **Tanral**, a cloud coordination control plane that exchanges only lightweight metadata (requirements, path intents, workspace hashes, commit SHAs, diff summaries) while clients reuse existing Git channels. Tanral coordinates overlapping tasks via queueing handoff, defaults to `fail-open` admission, and drives post-delivery unidirectional HEAD convergence with a Git ancestry (`contains`/`PULL_FIRST`) safety net (with a Cloud Spec metadata graph evaluated here only for query latency). On **CooperBench v0.0.19** (`OpenHands`, `gemini-3-flash-preview`, 30 pairs / 12 repos), Tanral passes **18/30 (60.0%)**, matching orchestrator-serialized execution (**17/30, 56.7%**) and improving over official free-message `coop` (**8/30, 26.7%**, McNemar $p=0.0020$, repo permutation $p=0.0156$; sensitive to 1-pair flips under Bonferroni $\alpha=0.0167$), with 97.6% median per-pair follower waiting before delivery. A 40-run paired ablation shows conditional `fail_closed` adds 26 real-file rejections without improving pass rate, and TLA+ exposes a 6-state crash-recovery counterexample to equal-HEAD convergence. Key limitations—including arm-level Git init differences, cross-batch follow-ups, no selective-concurrency evidence, and no bare lock baseline—are fully disclosed alongside offline-reproducible artifacts.

---

## 扩展摘要（Extended Abstract）

当多名开发者在不同机器上运行独立原生编码客户端（如 `Codex CLI 0.169.0`、`Claude Code 2.1.327`、`OpenHands SDK 1.10.0`）并发修改同一代码库时，团队通常缺乏能同时调度双方进程的单一本地编排者，且不愿向外部服务托管私有代码仓或远端 Git 写凭证，而智能体在开工前也难以预知全部受影响文件。

我们设计并评估了云端协同控制面 **Tanral** 及配套元数据规范层 **Cloud Spec（本文仅实测其 2 跳图谱查询延迟）**：默认路径不托管代码仓、不传完整补丁、不持远端写凭证，仅交换需求文本、路径声明、工作区拓扑指纹、提交哈希与轻量变更摘要，由客户端复用既有 Git 通道交付。写前阶段结合路径拓扑与服务端语义**决策引擎（Decision Engine）**引导重叠任务排队并交接需求与提交摘要，运行期默认采用 `fail-open` 准入（越界仅告警、不阻断），交付后引导单向 HEAD 收敛（辅以 Git 祖先链 `contains` / `PULL_FIRST` 安全网）。

在 **CooperBench v0.0.19 (lite)** 与 **ParallACT v2**（共 `350` 次核心、补充对照与消融运行，另含附录 `45` 次验收观察，仓库共归档 `427` 次运行）上的实证表明：
- **主证据（CooperBench OpenHands `gemini-3-flash-preview`，`30` 对 / `12` 仓，`5` 臂共 `150` 次零评分故障运行）**：作者团队运营的线上服务 **`Tanral 2.5.6 (online)`**、普通编排器串行与交换 `236` 条自由消息的官方 `coop` 基线分别通过 **`18/30 (60.0%)`**、**`17/30 (56.7%)`** 与 **`8/30 (26.7%)`** 对任务（Tanral vs `coop` 配对 `+10/−0`，双侧 exact McNemar $p=0.0020$、12 仓置换 $p=0.0156$；`25` 对未见子集 `8/25 → 17/25`；Bonferroni 阈值 `0.0167` 下翻转 `1` 对即达 $p=0.0215$）。事件日志显示 `30/30` 对（含全部 `10/10` 名义非冲突对）发生初始等待，先发交付前（窗长中位 `277.0s`）后发方**按对计算的等待占比中位数为 `97.6%`**（非等待时长中位 `4.8s`），交付后 `28/30` 对单向收敛，表明该负载下系统主要执行排队交接；本文尚未纳入不需中心编排的“一律排队”分布式锁对照，亦无选择性并发放行证据。另需说明：五臂的容器 Git 初始化不完全一致（`solo` 保留镜像原 Git、`coop` 新增 `team` 并保留原 `origin` 及标签，其余三臂重建 `origin`；`coop` 中 `16/30` 对终端打印过额外 `remotes/origin/*`，该 `16` 对上 `coop → Tanral` 为 `5/16 → 10/16`，其余 `14` 对为 `3/14 → 8/14`）。主批次 3 天后在另一云主机补跑的同模型 `solo`（`E1`）为 `14/30`（单智能体预算、未做算力匹配，$p=0.2188$）；同批补跑的提示词+需求原文对齐串行（`E2`）为 `14/30`，但单步耗时翻倍致 `13/30` 对超时（差值全落在该 `13` 对，未超时 `17` 对两组同为 `10/17`），限制了直接归因。
- **跨品牌 CLI 与 ParallACT v2 跨批次清理敏感性观察**：在 CooperBench CLI（`20` 对，原批次基线保留 `origin/*`）上由 `10.0% (2/20)` 升至 **`60.0% (12/20)`**（$p=0.0020$，串行 `13/20`）；在 ParallACT v2（`20` 题，含官方 `reconciler`）上，原同日批次为并行 `5/20`、Tanral `12/20`、串行 `14/20`（两基线保留 `origin/*` 且各有 `14/20` 题转录中出现宿主镜像路径字符串 `repo_cache/mirrors`，未必读取镜像提交内容；未校正 $p=0.0391$，按 Bonferroni $\alpha=0.0167$ 属探索性）。在相隔 2 天剥离工作区 `origin/*` 与 `alternates`（且为 `--depth=1` 浅克隆）的跨批次基线重跑（`E3`）中，串行为 `10/20`、无协调并行为 `6/20`（两批次间串行 `4` 题由过转败 $p=0.125$、并行 `5` 题翻转，处于批间波动范围，且 E3 两基线墙钟与 Token 整体上升 `45%–83%`，不作跨批次效率比较）。进一步审计原批次 Tanral 全部 `20` 份转录发现有 **`2/20`** 题（`vuls-878` 与 `qutebrowser-8f46`）经 `team.git/objects/info/alternates` 执行了宿主镜像 Git 查询（其中 `vuls-878` 明确识别了上游修复 `878c25bf`）：剔除 `vuls-878` 后 `19` 题上 Tanral 对 E3 并行 / 串行为 `11 vs 6`（$p=0.125$）/ `11 vs 10`（$p=1.000$）；剔除全部 `2` 题后 `18` 题上为 `10 vs 6`（$p=0.2188$）/ `10 vs 9`（$p=1.000$）；全集相对 E3 并行的 `git-merge` 无冲突合并率为 `19/20 (95.0%)` vs `11/20 (55.0%)`（$p=0.0078$，探索性；剔除 `vuls-878` 后 `18/19 vs 11/19`, $p=0.0156$，探索性；剔除两题后 `17/18 vs 11/18`, $p=0.0313$，探索性）。
- **消融与崩溃边界**：在本地化实验版 **`Tanral 2.5.2 (offline)`**（`OpenHands SDK 1.10.0` + `gemini-3-flash-preview`，`1200s / 100 步`）的 `40` 次配对消融（仅 `4/20` 对双未超时）中，在排队式运行上叠加条件式严格范围策略（`fail_closed`）在 `11/20` 对（文件级 `9` 测试 + `2` 源码）触发 `26` 次事件级拒绝（`20/26` 落先发方 `T-1`，其中 `18` 次发生时控制面记录 `T-2` 处于等待状态），未升通过率（`7/20` vs `8/20`）。此外，我们通过离线集成测试、端到端微基准（事件驱动唤醒约 `20 ms`，单列 `2–3 ms` MCP 读查询）与实跑 TLA+ 检验刻画了短租约释放与崩溃恢复后强等 HEAD 不成立的 6 状态 / 5 转移反例；全部表格、敏感性核验与统计检验均可离线独立重算。

**关键词（Keywords）**：Multi-Agent Software Engineering; Cloud Coordination Control Plane; Cross-Harness Coordination; Fail-Open Admission; CooperBench; ParallACT; TLA+ Model Checking.

---

## 1. 引言（Introduction）

自主编码智能体正从单任务辅助演化为在同一代码库中并发承接多项需求的工作者。最新公开基准揭示了并发编码的普遍失稳：**CooperBench v0.0.19**（`arXiv:2601.13295`）表明前沿模型在双智能体协作下相比单智能体存在显著通过率退化，即便开放自由文本通信 `CooperBench v0.0.19 (coop)` 仍频繁出现承诺违背与合并失败；**ParallACT v2**（`arXiv:2611.00314`）将并发任务细分为互补接口对接（`Complementary`）与直接需求矛盾（`Contradictory`）两类，显示无协调并行与自由消息均难维持集成质量。

在真实研发组织中，多智能体并发协作面临三类工程约束：
1. **多机独立客户端缺少单一中心编排进程**：多名开发者在不同机器上各自运行官方原生客户端（同品牌多机并发，或跨 `Codex CLI 0.169.0`、`Claude Code 2.1.327`、`OpenHands SDK 1.10.0` 等不同品牌混合使用）时，不存在一个能同时拉起并调度各方本地进程的单一本地编排者。近期对 GitHub 上 AI Agent PR 的实证研究（`arXiv:2607.04697`）指出，跨厂商并发 PR 对在真实仓库中仅占并发对的 **`0.50%`**（但冲突率达 `41.7%`，高于同框架内部的 `19.8%`），而 **STALE**（`arXiv:2609.25396`）亦发现真实自然 PR 的语义干扰远低于高密度冲突基准；因此，跨厂商并非唯一动因——**更普遍的根问题是分散在多台开发机上的独立客户端缺少共同的本地编排进程**。同时，部分主流厂商条款限制将消费者订阅 OAuth 凭证迁移至第三方统一 Harness[^1]，进一步促使团队保留各自的官方客户端、账号与既有 Git 通道。
2. **代码托管与写权限边界**：企业研发通常不愿将私有业务仓库、完整源码补丁或远端 Git 写凭证托管给外部协同服务；云端控制面需要在不托管代码仓、不持有远端写凭证的前提下，依靠客户端既有 Git 通道完成同步。
3. **初始范围不完整下的排队与拦截权衡**：写前准入代表作 **Claim Plane**（`arXiv:2607.21909`, `2608.00947`）在 `30×3` 确认研究中发现：`Claim Plane (static)` 将 `87/90 (96.7%)` 任务排成先后，将通过率由 `23.3%` 提至 `50.0%`（与 `always-serial` 持平）；而允许选择性并发的 `Claim Plane (dynamic, fail-closed)` 虽消除了合并失败，却因区域覆盖不足在 `46/90 (51.1%)` 运行上触发拦截[^2]，使端到端通过率跌至 `22.2% (20/90)`。

[^1]: 例如 Anthropic 官方合规文档（`https://code.claude.com/docs/en/legal-and-compliance`，访问日期 2026-11-30）限定消费者订阅 OAuth 凭证仅用于官方客户端；Google Antigravity 服务条款（`https://antigravity.google/terms`，访问日期 2026-11-30）亦限制通过第三方软件复用服务凭证。该背景说明了团队保留各自原生客户端的工程动因，而非对实验脚本调用方式的法律断言。
[^2]: Claim Plane 论文摘要报告 `45/46` 次拦截涉及自身已声明文件内的更细区域；我们核对作者公开的 `90` 份动态臂原始结果数据集（`skeinrank/claim-plane-confirmatory-30x3`），按“被拦一方自身已声明文件集合”口径逐次复算为 `46/46`，此处并列说明两处口径。

围绕上述约束，本文提炼出严格受观测数据支撑的核心命题：

> **核心研究命题（Core Thesis）**：在缺乏单一本地编排进程、不托管业务代码仓且初始修改范围不完整的前提下，云端协同控制面 **Tanral** 通过**云端重叠排队（结合路径拓扑与服务端语义决策引擎）+ 需求原文与提交摘要交接 + 交付后单向 HEAD 收敛（辅以 Git 祖先链 `contains` / `PULL_FIRST` 安全网）**，能够将无协调并行或自由消息协作的可靠性提升至与编排器串行相近的水平。对于此类**以排队为主的协调方式**，再于运行期叠加条件式严格范围拒绝（`fail_closed`）主要拦截控制面记录后发方正处于等待状态时的先发扩域，未提升通过率反增协作摩擦；因此，排队式控制面默认应采取 **`fail-open` 准入（越界仅告警、不阻断）**，将一致性收口集中在交付阶段。

以一对典型耦合任务说明各机制分工：**任务 $A$（工作区 1 上的原生客户端 1）与任务 $B$（工作区 2 上的原生客户端 2）并发修改同一路由与测试模块**——开工前双方计划均不完整；控制面在 `task_start` 阶段经语义决策引擎识别潜在关联令 $B$ 等待先发方规划（`start_wait`），随后在 `task_plan` 识别文件重叠令 $B$ 排队等待（`wait_need`）；$A$ 后期补写未声明测试文件时，`fail-open` 放行并记录真实变动集合；$A$ 交付后控制面携带提交哈希、需求上下文与变更摘要唤醒 $B$，$B$ 拉取 $A$ 的真实提交接续实现并在 `task_done` 上报 `contains` 供祖先安全网校验，最后触发 $A$ 单向快进收敛至共同终态 HEAD（在启用短租约的部署中，若 $A$ 崩溃停摆则由租约到期释放 $B$ 并以 Fencing 隔离旧写者）。

本文的主要贡献概括为三点：
1. **无仓托管、无共享文件系统的云端协同边界与协议设计（§2–§3）**：提出不托管业务代码仓、不传完整补丁、不持远端写凭证的三平面架构与 `start/plan/wait/done/converge` 状态机，通过轻量 CLI 与 15 工具 MCP 适配异构原生客户端（OpenAPI 3.1 协议契约随包公开）。
2. **双基准实证与事件级排队机理刻画（§5.2–§5.3）**：在 CooperBench OpenHands 主证据（表 5，`18/30` vs 串行 `17/30` 与自由消息 `8/30`, $p=0.0020$）及跨品牌 CLI / ParallACT v2 观察（表 4、表 6）上量化了可靠性、时间窗口（先发交付前按对等待占比中位 `97.6%`）与收敛行为，并完整披露工作区初始化、镜像访问与跨批次局限。
3. **排队式协调下的条件式 `fail_closed` 负结果与 TLA+ 崩溃边界（§4.1, §5.4–§5.5）**：通过 `40` 次配对消融揭示严格范围策略在排队运行上的 `26` 次真实文件拒绝摩擦（表 7），并以 TLC 与独立 BFS 双复现租约恢复违背强等 HEAD 的 **6 状态 / 5 转移**反例（表 3）。

本文围绕三个研究问题展开设计与评估：
- **RQ1（双公开基准跨生态有效性、串行化程度与开销）**：在客户端保留原生工具链与 Git 通道、不托管代码仓的约束下，**`Tanral 2.5.6 (online)`** 在 **CooperBench v0.0.19**（OpenHands 官方 `coop` 与跨品牌 CLI）和 **ParallACT v2** 上的通过率提升、实际排队串行化程度与 Token/墙钟/费用开销如何？
- **RQ2（排队式协调下条件式严格范围策略的配对消融）**：在完全相同的 **`Tanral 2.5.2 (offline)`**、相同提示词与 Git 工作流下，按对反平衡对比默认告警策略（`fail-open`）与条件式严格范围策略（**`Tanral 2.5.2 (offline, fail-closed)`**），其拒绝分布（先发 vs 后发、同伴是否在等待）、终版路径留存与通过率有何差异？
- **RQ3（控制面运行时延迟、验证边界与协议有限模型检验）**：事件驱动唤醒、短租约到期释放、已连接 MCP 调用与 2 跳 Cloud Spec 图谱查询的实测延迟如何？租约、Fencing 与可选 `Accept` 子协议在 TLA+ 有限模型检验中暴露了何种崩溃恢复边界？

---

## 2. Tanral 云端协同边界与三平面架构（Design & Architecture）

表 1 从部署前提、跨客户端接入与一致性机制角度，对比了 Tanral 与最接近的并发协同方案（含 **Claim Plane**、**ATM**、**CoAgent**、**Nerveplane** 与 **AgentRoom**）。

### 表 1：Tanral 与最接近多智能体并发协同方案的机制对比

| 系统 / 方案 | 部署与代码边界 | 跨客户端接入 | 写前协调与写入权 | 冲突处理与计划外修改 | 交付与最终状态保证 | 可靠性与验证特性 |
|---|---|---|---|---|---|---|
| **CooperBench v0.0.19 (coop)**（`2601.13295`） | 本地 Redis + 共享 Git | 绑定 `OpenHands SDK 1.10.0` | 自由并发写入 + 自由文本消息 | 无范围声明；事后 `git merge` / `reconciler` | 事后合并补丁 | 基准评测套件与 Docker 沙盒评分 |
| **Claim Plane (static / dynamic)**（`2607.21909`, `2608.00947`） | 本地控制面服务 | 自带客户端/CLI 集成 | 静态冻结规划（`96.7%` 串行）或动态区域 `fail-closed`（支持预声明 contingent 提升） | 动态模式下未声明区域触发拦截 | 租约 + Fencing + 集成检查 | 作用域租约、Fencing Token 与 3 种子确认研究 |
| **ATM**（`2607.00041`） | 内容标识（CID）代理层 | 集成于代码共合成流 | CID 代理写前准入与串行化控制 | 写前按 CID 约束阻断并发冲突写入 | 准入期约束落盘顺序 | 基于内容标识的写前准入机制 |
| **CoAgent**（`2606.15376`） | 工具调用层并发控制中间件 | 工具调用层拦截封装 | 声明影响范围、预定序 / 投机执行（对比 2PL/OCC） | 冲突后撤销执行并修复重试 | 工具调用序列化一致性 | 工具级 2PL/OCC 并发控制与撤销修复 |
| **STORM**（`NeurIPS 2026`, `2605.20563`） | 中介共享文件读写状态管理层 | 中介文件工具层集成 | 细粒度乐观并发控制，追踪文件读视图 | 拒绝基于过期文件视图的写入 | 中介共享工作区文件状态一致 | Commit0-Lite 上优于单智能体与 GitWorktree |
| **Nerveplane**（`2610.07261`） | 开源本地协调守护进程（SQLite） | 跨品牌 MCP（Claude Code / Codex / OpenCode） | 决策账本、调度规划与协调验证 | 依托本地协调状态与调度计划 | 本地协调状态一致性 | 面向 NP-Bench 的协调验证器与决策账本 |
| **AgentRoom**（`NeurIPS 2026`, `2608.23740`） | 共享同一 CRDT 工作区（"All $N$ agents execute in $W$"） | 跨品牌非交互 CLI + MCP（Claude Code / Codex / Gemini CLI） | `room_claim` / `room_broadcast` / `room_state` 协调 | 基于共享工作区 CRDT 合并与房间声明 | 共享 CRDT 工作区状态收敛 | 跨品牌混跑评测；结论指出协调而非 CRDT 合并是关键 |
| **Tanral 2.5.6 (online) / 2.5.2 (offline)** | **云端控制面，不共享文件系统、不托管业务仓、不传完整补丁、不持远端写凭证**（§2.1） | 跨机器/跨品牌 CLI + 15 工具 MCP + 可选守护进程 | 运行态路径/目录 + 服务端语义决策引擎协调排队；客户端保留本地写入权 | **`fail-open` 仅发越界告警，合并真实修改集进交接图** | **交付后单向 HEAD 收敛 + `contains` Git 祖先安全网** | 短租约清理 + Fencing（单测/微基准/TLA+ 检验及 6 状态崩溃反例） |

### 2.1 数据传输边界与只读 Git 设计原则

本节按工作模式明确界定 Tanral 云端控制面的实际数据流：

1. **默认协调路径（主实验表 4–6 与表 7 均采用）**：
   - **不托管代码仓与写凭证**：客户端无需向控制面托管业务代码仓、无需上传完整源码文件或完整补丁、亦无需授予任何远端 Git 写凭证。
   - **协调元数据清单**：控制面仅接收任务需求文本、候选/实际修改文件路径模式、工作区/分支拓扑哈希、Git 提交哈希与远端别名、以及轻量结构化变更摘要 `changeSummary`（由本地客户端从真实 diff 提取文件 diffstat 与最多 `16` 条新增/修改的函数或类签名行，不传函数体实现）。
   - **服务端语义决策引擎（Decision Engine）的数据流披露**：**在本文全部主实验（表 4–6，`Tanral 2.5.6 (online)`）与配对消融（表 7，`Tanral 2.5.2 (offline)`）中，语义决策引擎均处于启用状态**（表 5 中 `30/30` 对在 `task_plan` 之前即触发 `start_wait` 且 CLI 返回同伴关联信息，与离线版隔离工作区下仅决策引擎判相关才触发 `start_wait` 的服务端行为一致）。决策引擎由控制面服务端调用，仅接收**双任务需求文本与仓库名称**以研判跨文件隐式耦合，不接收业务代码仓或补丁正文，超时或不可达时自动 `fail-open` 退回确定性路径规则。需明确披露两项边界：（i）启用决策引擎时，任务需求文本与仓库名会经控制面服务端转发至决策引擎执行推理（线上服务的底层决策模型由服务方内部配置并可按需切换，本文不披露具体供应商与模型名）；（ii）该调用由服务端发起，不在 §5.1 客户端出网代理的审计范围内。
2. **可选扩展例外（默认关闭）**：当项目显式开启 `Accept` 黑盒验收扩展或使用 `check add` 注册共享回归用例时，客户端会上传对应**验收测试文件正文**并持久化于控制面数据库（附录 A 三组 `Tanral 2.5.2 (offline, Accept)` 快照中分别有 `18`、`17`、`31` 条含非空测试正文）。
3. **只拉取、只读 Git（Pull-Only, Read-Only Git）**：控制面永不代执行 `git push` 或远端合入，仅在返回 `GO` 或 `409 PULL_FIRST` 时给出对端真实提交哈希与拉取指引，由宿主客户端复用本地既有 Git 通道完成同步。
4. **字段隔离设计目标**：控制面将同伴需求与 `changeSummary` 封装为结构化字段交付；当前实验提示词仍指示智能体遵循控制面返回的操作建议，尚未在模型层强制实施指令隔离，亦未开展对抗提示注入专项测试。
5. **各客户端直连的模型推理通道**：各编码客户端按既有配置直接与各自模型推理 API 交互，该链路传输完整编码上下文与源码片段，完全在 Tanral 控制面之外。

### 2.2 异构客户端无侵入接入、Cloud Spec 与三平面架构

为使分布于不同机器与不同品牌的原生客户端在不替换主循环的前提下协同工作，Tanral 通过统一契约层 `@tanral/contracts` 提供三类轻量边缘入口：
- **统一 CLI（`tanral`）**：面向任意终端型编码客户端，通过语义化退出码驱动协调流（`0` 放行、`3` 明确等待或先拉取/修正、`1` 本地参数错误；控制面不可达时返回结构化 `unreachable` 状态）。
- **15 工具强类型 MCP Server（`tanral mcp`）**：零外部依赖的标准 JSON-RPC 2.0 服务，暴露任务生命周期、Cloud Spec 规范/影响图谱查询与可选验收工具。
- **可选伴随守护进程（`tanrald`）**：在本地复用长连接维持后台租约心跳与越界编辑提醒；未启用时自动回退直连 HTTP。

依托 **Cloud Spec** 云端规范与项目级坐标，客户端上报工作区与 `.git` 公共目录的单向 SHA-256 指纹，控制面据此区分 `same_directory`（同目录强制互斥）、`same_host_worktree`（同机不同工作树指引本地 `git merge`）与 `isolated`（跨机器/跨容器独立克隆经共享 `remote` 拉取交付）。图 1、表 2A 与图 2 分别展示了核心任务状态机、状态机与归档事件字典的映射及三平面架构。

```mermaid
stateDiagram-v2
    [*] --> judging: task_start (需求, 拓扑指纹, 可选租约)
    judging --> active: 无重叠或先发任务 -> GO
    judging --> waiting: 决策引擎判相关 -> start_wait

    state waiting {
        [*] --> idle_wait: task_wait (事件订阅唤醒)
        idle_wait --> authoring_accept: [可选 Accept，默认关闭] ACCEPTANCE_PENDING
        authoring_accept --> idle_wait: 提交黑盒测试
    }

    waiting --> active: 先发方 task_plan (start_released) 或交付 (wait_released) -> GO
    active --> waiting: task_plan 路径重叠 -> wait_need
    active --> done_gate: task_done (commit, changed, contains)

    state done_gate {
        [*] --> ancestry_chk: 校验 PARTNER_OPEN 与 PULL_FIRST (gate_pull_first)
        ancestry_chk --> converge_check: 祖先对齐
        converge_check --> converged: 若上游待对齐 (converge_need) 则单向 HEAD 收敛
    }

    done_gate --> active: 缺祖先或冲突返工
    done_gate --> done: 绑定最终 commit
    active --> lease_expired: 心跳租约到期 -> 释放等待方 (启用租约时)
    lease_expired --> active: task_resume (新任务/世代接管)
    done --> [*]
```
*图 1：Tanral 核心任务状态机（可选 `Accept` 默认关闭；短租约在主基准中未启用，仅于单测/微基准/TLA+ 中验证）。*

#### 表 2A：核心协议事件字典（对应图 1 状态与表 5 `tanral_events.json` 归档日志）

| 事件名（`kind`） | 触发阶段与条件 | 对应图 1 转换与表 5 实测频次（`N=30` 对） |
|---|---|---|
| `task_started` | 客户端调用 `tanral task start` 登记需求原文与拓扑指纹 | `[*] → judging`（共 `61` 次） |
| `start_wait` / `start_released` | 决策引擎判定与先发任务语义相关，后发方进入初始等待直至先发方完成 `task_plan` 释放并告知先发方文件与需求 | `judging → waiting → active`（**`30/30` 对**触发与释放） |
| `task_planned` | 客户端调用 `tanral task plan --paths` 上报目标修改路径 | 记录计划路径（共 `65` 次） |
| `wait_need` / `wait_released` | 后发方计划路径与在研先发方重叠，进入排队等待直至先发方 `done` 释放并附提交与摘要 | `active → waiting → active`（**`29/30` 对**触发与释放） |
| `done` | 客户端调用 `tanral task done` 绑定交付提交哈希与真实变更文件集 | `active → done_gate → done`（共 `58` 次） |
| `gate_pull_first` | `task_done` 时检测到缺失已交付同伴提交（`contains` 校验失败，返回 `409 PULL_FIRST`） | `done_gate → active`（**`1/30` 对**，即唯一未触发 `wait_need` 的任务对） |
| `converge_need` / `converge_released` / `converged` | 先发方完成但尚有相关后发方在其之上构建（`converge_need`）；后发方交付后唤醒先发方（`converge_released`）执行单向快进拉取对齐共同终态（`converged`） | `converge_check → converged`（`29/30` 登记、`28/30` 完成收敛） |
| `abandoned` | 同会话重开或主动放弃旧任务 | 任务终止退出（共 `1` 次） |

*（表 2A 任务数对账：`task_started` 共 `61` 次 = `done` `58` 次 + `abandoned` `1` 次 + 触及 `1200s` 截断未收尾 `2` 个任务。）*

```mermaid
flowchart TB
    subgraph Exec["异构原生客户端执行面 (独立运行于隔离容器 / 工作树 / 多机)"]
        A1["Client 1 (如 Codex CLI 0.169.0 / Worktree A)"]
        A2["Client 2 (如 Claude Code 2.1.327 / OpenHands / Container B)"]
    end

    subgraph Edge["边缘适配层 (只读 Git · 仅发协调元数据)"]
        M1["tanral CLI / 15 工具 MCP Server<br/>Git 拓扑指纹 · merge-base 祖先探测 · diffstat+签名摘要(≤16条)"]
        D1["tanrald (可选守护进程)<br/>长连接复用 · 后台心跳 · 越界提醒"]
    end

    subgraph CP["Tanral 云端控制面 (确定性准入与交付关卡 + Cloud Spec)"]
        GW["契约网关 (@tanral/contracts)<br/>client_request_id 幂等 · 单调事件流"]
        ORCH["ProjectOrchestrator 事件内核<br/>waitForChange() · project_revision 复检 · 租约清道夫 · Cloud Spec"]
        DEC["决策引擎 (Decision Engine)<br/>服务端调用 · 仅处理双任务需求文本+仓库名 · 超时 Fail-Open"]
    end

    LLM["各客户端直连模型推理通道<br/>(完整编码上下文与源码，在 Tanral 控制面之外)"]
    GIT["既有可信 Git Remote / Worktree<br/>(客户端直连读写，控制面不持写凭证)"]

    A1 --> LLM
    A2 --> LLM
    A1 <--> GIT
    A2 <--> GIT
    A1 --> M1
    A2 --> M1
    M1 -. 可选复用 .-> D1
    M1 --> GW
    D1 --> GW
    GW --> ORCH
    ORCH -. 语义关系判断 (表 4–7 均启用) .-> DEC
```
*图 2：Tanral 云端三平面系统架构与数据边界。*

---

## 3. 核心协同机制与验证边界（Core Mechanisms & Verification Boundaries）

本章按代码实际保证的精确边界阐述核心机制，并在表 2B 中逐项列出执行方、前提与观测证据。

### 3.1 重叠排队交接、`Fail-Open` 准入、并发版本窗口与交付单向收敛

1. **路径/拓扑检查 + 服务端决策引擎协同排队**：在 `task_start` 阶段，若存在开放先发任务，控制面调用决策引擎基于双任务需求文本与仓库名研判语义关联（超时/不可达自动 `fail-open` 退回确定性路径规则）；若判定相关则后发方进入初始等待（`start_wait`），待先发方登记 `task_plan` 后释放并向后发方透传先发方的计划路径与需求原文；在 `task_plan` 阶段，控制面再对具体路径/目录重叠执行确定性检测，命中重叠则令后发方排队等待（`wait_need`）直至先发方交付。
2. **并发窗口下的 `project_revision` 乐观版本复检（精确实现边界）**：由于语义判断跨越异步调用，控制面不持 SQLite 写锁等待返回，而是在调用前记录项目单调版本号 `rev_0`，返回后核对 `rev_now != rev_0`。在 `Tanral 2.5.2 (offline)` 服务端实现中，该复检分支补判并发窗口期内新出现的、此前未见且序号更小的开放任务（`t.seq < seq`）；已注册同伴在窗口期内扩域的路径重叠则由随后的确定性 `task_plan` / `task_wait` 捕获。图 3 展示了完整时序。
3. **`Fail-Open` 计划外编辑感知合并**：当智能体后期新增单元测试或修改未预见的关联文件时，默认 `fail-open` 策略放行 `plan_amend` 与 `task_done`，将真实变动集合 `touched ∪ changed` 合并入交接依赖图，仅向相关在研同伴发出告警。
4. **交付后单向收敛与 `contains` 祖先链安全网**：先行者 $A$ 交付后控制面唤醒 $B$ 并附带提交哈希与 `changeSummary`，$B$ 基于 $A$ 的提交接续实现；$B$ 调用 `task_done` 时，CLI 在本地对候选同伴提交执行 `git merge-base --is-ancestor <peer_sha> HEAD` 上报 `contains`。服务端据此校验安全网（若有冲突同伴开放返回 `409 PARTNER_OPEN`，缺失已交付同伴提交返回 `409 PULL_FIRST`），并在 $B$ 完成后唤醒声明了 `converge_need` 的先发方 $A$ 执行单向快进收敛（`converged`）。该安全网依赖三项前提：（i）本地客户端可信地上报 `merge-base`；（ii）同伴提交已在控制面登记；（iii）收尾方在本地执行拉取/合并。

```mermaid
sequenceDiagram
    participant A as Client A (先发, 原生客户端 1)
    participant CP as Tanral 控制面 (SQLite WAL + Orchestrator)
    participant DEC as 决策引擎 (Decision Engine)
    participant B as Client B (后发, 原生客户端 2)

    A->>CP: task_start (req_A) -> rev=1, T-1 active (GO)
    B->>CP: task_start (req_B) -> 读 rev_0=1, 异步调用决策引擎
    CP->>DEC: (repo, req_A, req_B) [服务端调用，不含代码仓与补丁]
    Note over A,CP: 并发窗口：若期间出现新早序开放任务使 rev_now != rev_0，<br/>仅对新增未见早序任务触发增量 rev_recheck
    DEC-->>CP: 语义相关 verdict (超时 Fail-Open 退回路径规则)
    CP-->>B: T-2 waiting (start_wait, 等待 T-1 task_plan)
    A->>CP: task_plan (paths_A)
    CP-->>B: start_released (GO, 附 T-1 paths_A + req_A)
    B->>CP: task_plan (paths_B, 与 paths_A 重叠)
    CP-->>B: wait_need -> B 调用 task_wait (事件订阅阻塞，零轮询)
    Note over A: A 后期新增未声明测试文件 -> Fail-Open 仅告警不阻断
    A->>CP: task_done (commit=sha_A, changed, changeSummary)
    CP-->>B: wait_released -> 即时唤醒 GO (附 sha_A + changeSummary)
    B->>B: 经既有 Git 通道 pull/merge sha_A 并基于真实提交实现 B
    B->>B: 本地执行 git merge-base --is-ancestor sha_A HEAD
    B->>CP: task_done (commit=sha_B, contains=[sha_A])
    Note over CP: 安全网校验 PARTNER_OPEN 与 sha_A ∈ contains；缺失则返回 409 PULL_FIRST
    CP-->>A: converge_released -> 唤醒 A 单向快进收敛至 sha_B (converged)
```
*图 3：并发版本窗口、两段式等待交接与交付单向收敛时序。*

### 3.2 事件驱动内核、幂等、短租约与验证边界总览

- **事件驱动长等待**：状态写入 SQLite WAL 提交后递增项目事件游标并唤醒内存订阅者，消除固定间隔轮询扫库。
- **全链路幂等防重放**：状态写端点支持 `client_request_id` 与负载摘要核验，防止同步测试阻塞事件循环导致 HTTP Keep-Alive 断链后产生重复锁（由作者内部集成测试覆盖）。
- **短租约与 Fencing 隔离**：活跃任务支持可配置 TTL 心跳租约（沿袭经典分布式租约思想 [Gray & Cheriton 1989]，`Tanral 2.5.2 (offline)` 最低 `5s`）；持锁进程崩溃到期后由清道夫标记 `lease_expired` 并释放等待方，继任者经 `task_resume` 获取新任务/世代，复苏旧写者携过期任务写入返回 `409`（由作者内部集成测试覆盖）。**主基准（表 4–7）未启用 `lease_seconds`，该机制仅在内部集成测试、微基准（表 8）与 TLA+（表 3）中验证**。

> **设计讨论：为什么不只是一把分布式锁（Why Not Just a Bare Distributed Lock?）**  
> 在本文高冲突负载下，表 5 全部 `30/30` 对触发了初始等待，因此一个自然问题是：既然实际退化为先后排队，Tanral 相比“用一条 Git ref 或数据库锁全局串行”多提供了什么？架构上有五项超出简单互斥锁的能力：（1）**结构化上下文交接**（向后发方传递先发方需求原文、提交哈希与签名级 `changeSummary`）；（2）**交付后单向 HEAD 收敛与 `contains` 祖先校验**（确保先发工作区最终同步至共同终态，而非仅各自提交）；（3）**短租约到期释放与 Fencing 世代隔离**（防止持锁进程崩溃永久死锁及复苏旧写者覆写）；（4）**跨品牌无侵入边缘适配**（统一 CLI 退出码 + 15 工具 MCP，屏蔽各原生客户端差异）；（5）**多会话项目态可见性与 Cloud Spec 元数据图谱**。需诚实区分当前证据边界：其中（2）的终态收敛率（表 5 `28/30`）与（3）的崩溃/Fencing 边界（表 3 与表 8）已有本文实证或形式化检验，（5）仅测得 `2.04 ms` 查询延迟；但**由于本文尚未纳入“一律排队分布式锁”对照且表 5 未出现选择性并发放行，上述五项在端到端通过率上相对简单互斥锁的净增量仍未验证**，列为会议版最高优先级对照（§6）。

#### 表 2B：Tanral 核心机制的验证边界总览

| 核心机制 | 强制执行方 | 依赖前提 | 本文观测证据 |
|---|---|---|---|
| **云端重叠排队与交接** | 控制面服务端（路径/目录规则 + 决策引擎） | 客户端调用 `task_start`/`task_plan` 并遵循 `WAIT` 退出码 | 表 5 `30/30` 对 `start_wait`、`29/30` 对 `wait_need`，先发交付前（窗长中位 `277.0s`）后发方按对等待占比中位 **`97.6%`**（非等待中位 `4.8s`）；表 4/5/6 相对并行 `+33.3–50.0pp`（仓聚类置换 $p \le 0.0312$） |
| **`Fail-Open` 准入告警（排队式条件下）** | 控制面服务端（策略配置） | 默认关闭条件式严格范围策略 | 表 7 配对消融：在排队运行上叠加 `fail_closed` 触发 `26` 次拒绝（`20/26` 落先发方 `T-1`，其中 `18` 次发生时 `T-2` 在等待），通过率未升（`7/20` vs `8/20`；受预算截断） |
| **`project_revision` 乐观复检** | 控制面服务端 | 仅针对窗口期内新出现的更早序号未见开放任务；已有任务扩域交由 `task_plan` 捕获 | 已在 `Tanral 2.5.2 (offline)` 服务端实现版本复检；内部单测验证任务注册与版本递增（尚无移除复检即失败的分支断言） |
| **交付后单向收敛 + `contains` 安全网** | 客户端 `merge-base` 上报 + 服务端成员校验 + `converge_need` 唤醒 | 可信客户端上报、同伴提交已登记、终态工作区执行收敛 | 表 5 `28/30` 对完成 `converged`（`26/30` 补丁逐字节相同）；唯一未触发 `wait_need` 而并发执行的 `1/30` 对（`huggingface_datasets/3997/f1_f2`）恰好是唯一触发 `gate_pull_first` 的任务对（另在独立批次表 7 两组合计触发 `1/40`） |
| **短租约到期释放与 Fencing** | 控制面清道夫 + 写入口状态/世代检查 | 启用 `lease_seconds`；崩溃停止续约；继任者 `task_resume` | 主基准未启用；表 8 到期后 `p50=24.0 ms / max=29.0 ms`（`N=5` 探索性）；表 3 TLC 与 Python 枚举器双复现 6 状态强等 HEAD 崩溃反例；内部集成测试通过 |
| **元数据边界与出网隔离** | 客户端本地执行 + 隔离代理白名单 | 默认关闭 `Accept`；出网代理仅审计客户端容器，不覆盖服务端调用决策引擎 | 六批共 `55,583` 条客户端代理审计日志（§5.1）；§2.1 字段与决策引擎数据流清单 |
| **长期演进模块（Cloud Spec 图谱）** | 控制面 SQLite 图谱 + 15 工具 MCP | 跨周演进不在单轮基准中归因 | 表 8 已连接 MCP 端到端：`tanral_task_status` `2.56 ms`、2 跳 `tanral_impact` `2.04 ms` |

---

## 4. 协议有限模型检验与被测版本说明（Verification & System Provenance）

### 4.1 租约、Fencing 与可选验收子协议的 TLA+ 有限模型检验

为检验崩溃恢复、Fencing 与可选交叉验收子协议（`Accept`，线上默认关闭）在异步交错下的安全性与活性边界，我们编写了 TLA+ 规约 [`tla/TanralAcceptProtocol.tla`](../tla/TanralAcceptProtocol.tla) 并在 2-Agent、有限恢复次数（`MaxResumes ∈ {0, 1}`）与弱公平假设 `WF(ProgressActions)` 下实跑 TLC，同时由独立 Python 广度优先枚举器 [`tla/verify_tla_bfs.py`](../tla/verify_tla_bfs.py) 复核全部完整配置状态数、深度与强等 HEAD 反例。需明确建模范围与规约局限：
- **建模范围**：规约从 `Init` 假定 $A$ 已活跃、$B$ 已排队开始，覆盖租约过期、崩溃恢复、Fencing 拒止与 `Accept` 状态机；**尚未对路径集合、`fail-open` 扩域、`project_revision` 复检及完整 Git 提交 DAG 建模**。
- **Fencing 写法诚实披露**：在当前 TLA+ 规约中，`StaleLeaderLateCommit` 动作在 `EnableFencing=TRUE` 时直接以守卫保持 `UNCHANGED vars`，由规约动作守卫直接表达拒止；实际世代/状态校验代码在 `Tanral 2.5.2 (offline)` 内部集成测试中检验。
- **崩溃恢复强等 HEAD 的 6 状态 / 5 次转移反例（TLC 实跑存档）**：我们在规约中显式定义了无条件强等不变量 `SafetyStrongConvergence`（`(state["A"] = "done" /\ state["B"] = "done") => (head["A"] = head["B"])`）及可运行配置 [`tla/StrongConvergenceCounterexample.cfg`](../tla/StrongConvergenceCounterexample.cfg)（`MaxBlocks=2, MaxResumes=1, AllowDispute=TRUE`）。TLC 实跑报告 `Invariant SafetyStrongConvergence is violated`（输出存档于 [`tla/StrongConvergenceCounterexample.out`](../tla/StrongConvergenceCounterexample.out)，`tla_bfs.py` 亦复现最短 `6` 状态），反例包含 **6 个状态、5 次状态转移**：`Init → CrashAgent("A") → ExpireLease("A") → FinishDownstreamB → ResumeExpired("A") → FinishUpstreamA`，最终双方均为 `done` 且 `head["A"]=2, head["B"]=1`。这明确划定了架构边界：无崩溃常规路径满足等 HEAD 收敛（`SafetyNormalConvergence`），崩溃恢复后不能无条件保证双方终态 HEAD 相等，仅断言双方终态 HEAD 均为正且至少一方等于 `publishedHead`（`SafetyMonotonicAncestry`）；活性 `LivenessTermination` 依赖弱公平假设并将无人恢复的 `lease_expired` 计入终止态。

#### 表 3：TLA+ 双智能体有限配置模型检验结果
*（完整协议、强等证伪与消融 1 为 `MaxResumes=1`，消融 2–4 为 `MaxResumes=0`；完整配置不同状态数、深度与强等 HEAD 反例均经 TLC 与 `tla/verify_tla_bfs.py` 双重复现。）*

| 检验配置（`tla/*.cfg`） | `MaxResumes` | 不同状态数 | 搜索深度 | 检验结论 | 关键验证结果 / 反例规模 |
|---|---:|---:|---:|---|---|
| **完整子协议（`FullProtocol.cfg`, `MaxBlocks=2`）** | `1` | **2,712** | **19** | **PASS**（不变量 + 弱公平终止） | TLC 生成 `4,487` 态，有限空间无死锁、无违规 |
| **完整子协议（`FullProtocol_K3.cfg`, `MaxBlocks=3`）** | `1` | **3,551** | **20** | **PASS**（不变量 + 弱公平终止） | 提高封顶上限仍成立 |
| **强等 HEAD 证伪（`StrongConvergenceCounterexample.cfg`）** | `1` | — | 6 | **FAIL**（违背 `SafetyStrongConvergence`） | **6 状态 / 5 转移崩溃恢复反例**（`head[A]=2, head[B]=1`，见 `.out`） |
| 消融 1：关闭损坏用例隔离（`IsolateBroken=FALSE`） | `1` | — | 6 | **FAIL**（违背 `SafetyBrokenNeverBlocks`） | 4 状态反例：测试环境报错错扣实现方配额 |
| 消融 2：保留申诉但移除拦截上限（`EnforceCap=FALSE`） | `0` | 1,442 | 17 | **FAIL**（违背 `LivenessTermination`） | 8 状态 Stuttering 活锁反例：无硬上限不保证终止 |
| 消融 3：关闭租约过期清理（`EnableLeaseExpiry=FALSE`） | `0` | — | 4 | **FAIL**（`Deadlock reached`） | 2 状态死锁：持锁方崩溃令下游永久等待 |
| 消融 4：关闭 Fencing 核验（`EnableFencing=FALSE`） | `0` | — | 6 | **FAIL**（违背 `SafetyStaleWriteRejected`） | 4 状态反例：动作守卫关闭后旧写者覆写继任成果 |

### 4.2 被测版本说明与开源边界

本文实验涉及 Tanral 的两个闭源版本形态，全文统一按“产品名 版本号 (运行形态)”标注：
1. **`Tanral 2.5.6 (online)`（线上托管控制面，不开源）**：第 5.2–5.3 节全部三项评测（表 4、表 5、表 6）均使用 Tanral CLI `2.5.6` 对接作者团队运营的云端线上服务（`https://api.tanral.com` + `wss://realtime.tanral.com`，评测窗口 2026-11-27 至 2026-11-29），**服务端全程启用语义决策引擎**。该线上服务服务端源码不开源；其原始在线推理轨迹不可在线重跑，我们归档了评测输出、补丁（表 5/表 6）与代理审计日志供离线重算与重评（归档 `tanral.json` 中的内部环境标识已统一脱敏为 `online-hosted`）。
2. **`Tanral 2.5.2 (offline)`（本地化离线实验控制面，不开源）**：对应本地实验协议版本 `2.5.2-neon`，采用零第三方运行时依赖的 Node.js 24 ESM 与内置 `node:sqlite`（WAL 模式）实现，在作者内部集成测试套件上全部通过。该本地化版本用于第 5.4 节配对策略消融（表 7，同样启用语义决策引擎）、第 5.5 节微基准（表 8）及第 4.1 节形式化建模参照；两者在 Git 交付分支提示上存在差异（`Tanral 2.5.6 (online)` 引导推送至 `tanral/T-n` 任务分支，`Tanral 2.5.2 (offline)` 引导直推 `main` + `pull --rebase`）。**`Tanral 2.5.2 (offline)` 的服务端实现源码亦不随本预印本开源**；配套公开归档仓库提供其 OpenAPI 3.1 / JSON 协议契约（`contracts/`）、表 7 与表 8 全部原始评测产物与微基准样本（`experiments/bench_control_plane_results.json`）、完整 TLA+ 规约以及全部主表的离线复算脚本（学术审稿人如需在同行评审期间核验离线服务端实现，可通过作者联系申请非商业只读访问）。

---

## 5. 实验评测（Evaluation）

### 5.1 基准配置、统计口径、工作区对称性与出网审计

- **单机隔离模拟部署假设**：表 4–7 中的两个智能体均在同一台物理机或云主机上以**两个隔离 Docker 容器或两个独立本地 Git 工作目录**模拟跨机器协作，共享本地裸仓远端；表 8 在环回网络下测量。跨物理主机网络延迟与分区场景的实测留待后续工作。
- **两大公开基准与工作区条件**：
  1. **CooperBench v0.0.19 (lite)**（官方未修改 Docker 测试镜像与评分函数；合并后双特性通过为 `both_passed`，且无冲突或补丁逐字节相同为 `Strict`）。以下两组复用了同一 `20` 对硬冲突清单，其中 OpenHands 的 `30` 对来自 `22` 个底层仓库任务（`12` 仓：9 Python、1 Go、1 TypeScript、1 Rust），不视为两次独立抽样：
     - **OpenHands SDK 1.10.0（表 5，主证据）**：配合 Vertex AI `gemini-3-flash-preview`，分层冻结 `30` 对 = `20` 硬冲突 + `10` 名义非冲突（[`manifest_c1_30.json`](../experiments/manifests/manifest_c1_30.json)），完成 **`5` 臂共 `150` 次零评分故障运行**（原核心 `3` 臂 `coop` / `Tanral 2.5.6 (online)` / `arm2_serial` 共 `90` 次 + 后续在 GCP 补跑的 `2` 臂 `E1` 单智能体 `arm0_solo` 与 `E2` 提示词+需求对齐串行 `arm2_serial_matched` 共 `60` 次）；另在同 `20` 对硬冲突清单（[`manifest_c3_20.json`](../experiments/manifests/manifest_c3_20.json)）上于 **`Tanral 2.5.2 (offline)`** 执行 `40` 次配对策略消融（表 7）。**表 5 五臂工作区 Git 初始化差异说明（诚实披露）**：在 [`experiments/run_paper_c1.py`](../experiments/run_paper_c1.py) 中，五臂均在官方 `akhatua/cooperbench` 容器镜像内执行，但 Git 远端初始化并不完全对称——`arm0_solo` 保留镜像原有 Git 配置；官方 `coop` 新增本地共享远端 `team` 并保留镜像原 `origin`；仅 `arm2_serial`、`arm2_serial_matched` 与 `Tanral 2.5.6 (online)` 移除了原 `origin` 并重建为指向 `base_commit` 裸仓的 `origin`。只读核查当前可用的 `17` 个同标签镜像（覆盖清单 `24/30` 对）确认，镜像内置 `origin` 引用与标签可超前于任务 `base_commit`（如 `pallets_click/2068` 的 `origin/release-8.2.2` 领先基准 `219` 提交且同镜像含 `8.2.2` 等标签，仅替换 `origin` 亦未清除镜像已有标签对象）；在官方 `coop` 轨迹中至少 `16/30` 对在终端输出过除 `main/master/HEAD` 外的 `remotes/origin/*` 分支（该 `16` 对上 `coop → Tanral` 为 `5/16 → 10/16`，其余 `14` 对为 `3/14 → 8/14`；两组均不标称零未来对象子集）。上述核查证实上游历史在镜像内局部可见，尚未证实智能体使用了未来修复，表 5 分数作为当前官方容器运行条件下的端到端结果保留。
     - *基线参照与评分器故障修复*：表 5 实测同模型单智能体 **`arm0_solo` 为 `46.7% (14/30)`**、官方 **`CooperBench v0.0.19 (coop)` 为 `26.7% (8/30)`**；作为背景参照，CooperBench 官方全量榜单（`652` 项）上 Gemini 3 Flash + OpenHands 为 `solo 48.6%` / `coop 26.2%`（因本文 30 对按硬冲突分层抽样，题目分布不同，仅作背景参照而非分布等价校准）。另在初次评分中，`coop` 基线 `go_chi/26/f2_f4` 因 `114.4 KB` 补丁触发上游 `sandbox.py` `128 KB` 命令行参数上限；**核查表 5 全 `5` 臂 `150` 次运行确认该补丁是唯一超过 `100 KB` 的补丁（处理组与其余四臂均无超限补丁）**，我们在保留原报错（`eval.json.orig_grader_error`）的同时，通过分块写入对未改动原补丁完成了真实 Docker 重评（`merge_status="conflicts"`, `both_passed=false`, `error=null`），使表 5 全部 `150/150` 运行零评分故障。
     - **跨品牌商用 CLI（表 4，跨工具链观察）**：`Codex CLI 0.169.0`（A）+ `Claude Code 2.1.327`（B）× `deepseek-v4.1-flash-1017-fast`（经 `api.isoquant.ai`），`20` 对硬冲突 × `3` 臂 = `60` 次。**工作区不对称说明**：表 4 由 ParallACT 引擎运行，无协调并行组与串行组保留了完整镜像 `remotes/origin/*`（`17/20`、`16/20` 对暴露，`9/20`、`12/20` 对记录到查询上游历史命令），而 Tanral 组剥离了 `origin`（`0/20`）。脱敏的逐题逐臂 `180` 项布尔审计摘要归档于 [`origin_audit_summary.json`](../experiments/runs/c3_crossmodel/origin_audit_summary.json)（与原始转录核对 `0` 偏差）：在并行与串行双基线均未记录查询上游历史的 `6` 对交集上，三组通过率为 `1/6`、`4/6`、`5/6`。
  2. **ParallACT v2 (SWE-Bench Pro)**（表 6，跨基准与跨批次清理敏感性对照）：同跨品牌 CLI 组合，分层冻结 `20` 题（`10` 互补 + `10` 矛盾，均衡覆盖 `10` 仓，与 CooperBench 仓零重叠；[`manifest_parallact_20.json`](../experiments/manifests/manifest_parallact_20.json)），包含原同日批次 `60` 次运行以及相隔 2 天在 GCP 补跑的 `40` 次剥离工作区 `origin/*` 与 `alternates` 的跨批次基线对照（`E3`：`parallel_unaware` + `sequential_AB_repo`，归档于 `experiments/runs/parallact_20_e3_clean/`，补丁与局限说明见 [`experiments/e3_strip_patch_note.md`](../experiments/e3_strip_patch_note.md)）。需诚实披露三项隔离与工作区差异：（i）在原同日批次中，两基线各有 `14/20` 题转录中出现宿主镜像路径字符串 `repo_cache/mirrors`（部分仅来自 `git remote -v` 等列表输出，未必读取镜像提交内容），而 **`Tanral 2.5.6 (online)` 组有 `2/20` 题（`future-architect/vuls-878` 与 `qutebrowser/qutebrowser-8f46`）的 Agent A 经 `team.git/objects/info/alternates` 实际执行了宿主镜像 Git 查询**（其中 `vuls-878` 在转录第 90–101 行明确读取并识别了上游修复提交 `878c25bf`；另 `NodeBB-da02` 仅在文件列表中出现 `alternates` 文件名而未读取镜像）；（ii）E3 基线工作区为 `--depth=1` 浅克隆，不含 `base_commit` 之前的过往历史（原批次 Tanral 工作区保留完整过往历史，全部 `20/20` 题均使用过 `git log/blame/show`），这一差异同样可能压低 E3 基线；（iii）E3 仅重跑两基线且未归档原始转录，`e3_origin_audit_summary.json` 仍记录到 `remotes_origin_exposed=1` 与 `mirror_or_alternates_referenced` 为 `4` 与 `7`（`queried_origin_history=0/20`），因无原始转录复查，无法完全排除宿主镜像目录可达性。因此表 6 明确标为“原批次 Tanral 对后续清理基线的跨批次对照”，并列报告剔除 `vuls-878`（`19` 题）与剔除全部 `2` 题（`18` 题）的敏感性分析。全部批次均采用官方 `eval.grade` 启用全部三种默认合并策略（`concat`、`git-merge`、`reconciler`）并同时报仅 `git-merge`。
  - *开发与冒烟暴露清单*：正式批次前，早期开发与 `smoke2` 冒烟涉及 CooperBench `30` 对中的 **`5` 对**（`4` 开发 + `1` `smoke2` 暴露 `pallets_click_task:task2956:f1_f8`）与 ParallACT `20` 题中的 **`8` 题**，见附录表 B1、表 B2。
- **统计方法、多重比较与脆弱性指数**：三项主评测（表 4、5、6）构成 3 项共主要终点。报告任务级双侧 exact McNemar 检验、仓库聚类精确符号置换检验（$2^{12}$ 或 $2^{10}$ 穷尽）与 `20,000` 次仓库级 Bootstrap 95% CI（连续指标采用 `50,000` 次配对符号置换；当不一致对数极少时，小样本 Bootstrap CI 可能偏乐观，以精确检验为准）。按 Bonferroni 校正（$\alpha = 0.05/3 = 0.0167$），表 4 与表 5 的 McNemar 检验（均为 $p=0.0020$）保持显著，而表 6 原批次（$p=0.0391$）及跨批次 E3 对照全策略（$p=0.0703$，剔除 `vuls-878` 后 $p=0.125$；仅 `git-merge` $p=0.0391$，全集无冲突合并 $p=0.0078$）属探索性。脆弱性指数：在未校正 $\alpha = 0.05$ 下，表 4 与表 5 均为 **`2` 对**（`+8/-2` 时 $p=0.1094$），表 6 原批次为 **`1` 对**（`+7/-2` 时 $p=0.1797$）；若按 Bonferroni 阈值 $\alpha = 0.0167$，表 4 与表 5 翻转 **`1` 对**即变为 `+9/-1`（$p=0.0215 > 0.0167$）。全部表格、敏感性子集、事件窗口、角色拆分与统计检验可由 [`experiments/reproduce_all_tables.py`](../experiments/reproduce_all_tables.py) 脱离作者本机一键离线重算（输出 [`reproduced_tables_v1.9.json`](../experiments/reproduced_tables_v1.9.json)）。
- **统一 CLI Token 口径**：核验全部 `160/160` 份 CLI `manifest.json`（含 E3 `40` 份）证实 `Codex CLI 0.169.0` 的 `input_tokens` 已含缓存读取而 `Claude Code 2.1.327` 不含，统一采用 `Codex.input_tokens + Claude.(input + cache_read + cache_creation)` 作为总输入口径；文中所有百分比增量均基于**未四舍五入的原始均值**计算，并参照算力匹配建议 [PACE] 同时报告相对串行的增量。
- **分实验客户端出网审计**（`6` 批共 **`55,583`** 条客户端 CONNECT 日志；代理仅约束客户端容器外连，不覆盖服务端调用决策引擎）：
  1. CooperBench OpenHands（表 5 原 `3` 臂及附录 Accept）：`26,401` 条，放行 `6,573`（`aiplatform.googleapis.com` `5,232`、`api.tanral.com` `1,052`、`realtime.tanral.com` `289`），拒绝 `19,828`；
  2. CooperBench OpenHands 补充对照（表 5 `arm0_solo` + `arm2_serial_matched`，GCP）：`5,798` 条，放行 `2,974`（**100% 仅 `aiplatform.googleapis.com`**），拒绝 `2,824`；
  3. CooperBench 配对消融（表 7，GCP）：`11,839` 条，放行 `1,904`（仅 `aiplatform.googleapis.com`），拒绝 `9,935`；
  4. ParallACT v2 原批次（表 6，GCP）：`3,013` 条，放行 `2,388`（`api.isoquant.ai` `1,887`、`api.tanral.com` `438`、`realtime.tanral.com` `63`），拒绝 `625`；
  5. ParallACT v2 剥离引用对称重跑（表 6 E3，GCP）：`4,189` 条，放行 `3,189`（**100% 仅 `api.isoquant.ai:443`**），拒绝 `1,000`（拦下对 GitHub、PyPI、Sourcegraph 等外连尝试）；
  6. CooperBench CLI（表 4，本机 [`pa_egress_table4.log`](../experiments/runs/c3_crossmodel/pa_egress_table4.log)）：`4,343` 条，放行 `3,089`、拒绝 `1,254`（含放行 PyPI `321` 次，其中个别 Agent 安装过被测库发布版如 `tiktoken==0.9.0`，见 §6）。

---

### 5.2 RQ1-A：CooperBench v0.0.19 跨生态有效性、实质排队程度与代价权衡

#### 表 4：CooperBench v0.0.19 跨品牌商用 CLI（`Codex CLI 0.169.0` + `Claude Code 2.1.327` × `deepseek-v4.1-flash-1017-fast`）`20` 对硬冲突观察（`60` 次运行，`12` 仓）
*（注：在基线保留 `origin/*`、Tanral 组剥离引用的不对称工作区条件下观察；并行组 `9/20`、串行组 `12/20` 对记录过查询上游历史，两者均未记录查询的交集为 `6` 对，该 `6` 对上三组通过率为 `1/6`、`4/6`、`5/6`。）*

| 协作系统与本文运行配置 | 通过率（`N=20`） | 严格无冲突 | $F_1$ / $F_2$ 独立通过 | 中位 / 均值墙钟 | 统一口径均值输入 / 未缓存 / 输出 Token | 关键统计对照（12 仓 95% CI & 检验） |
|---|---:|---:|---:|---:|---:|---|
| 无协调并行（`parallel_unaware`） | `2 / 20` (`10.0%`) | `2 / 20` | `5/20` / `2/20` | `310.4s` / `365.2s` | `2.82M` / `0.25M` / `43.7K` | 并行基线 |
| **`Tanral 2.5.6 (online)`** | **`12 / 20` (`60.0%`)** | **`12 / 20`** | `16/20` / `13/20` | `415.6s` / `477.4s` | `4.33M` / `0.27M` / `55.1K` | vs 并行：**`+50.0pp [+23.8, +76.2]`**, McNemar `+10/-0, p=0.0020`, **12 仓置换 $p=0.0156$** |
| 先后串行（`sequential_AB_repo`） | `13 / 20` (`65.0%`) | `13 / 20` | `18/20` / `15/20` | `406.4s` / `534.1s` | `4.08M` / `0.24M` / `47.2K` | Tanral − 串行：`-5.0pp [-15.0, 0.0]`, McNemar `p=1.0000` |

#### 表 5：CooperBench v0.0.19 `OpenHands SDK 1.10.0`（`gemini-3-flash-preview`，预算 `1200s / 100 步`）分层全集（`30` 对 / `22` 任务 / `12` 仓，`5` 臂共 `150` 次零故障运行）
*（注：各臂 Git 远端初始化存在差异，详见 §5.1：`solo` 保留镜像原 Git、`coop` 新增 `team` 远端并保留原 `origin` 及标签，其余三臂将 `origin` 指向新建干净裸仓。`coop` 中打印过额外 `remotes/origin/*` 的 `16` 对上 `coop → Tanral` 为 `5/16 → 10/16`，其余 `14` 对为 `3/14 → 8/14`。）*

| 协作系统与配置 | 全集通过率（`N=30`） | 硬冲突（`N=20`） | 非冲突（`N=10`） | 未见子集（`N=25`） | $F_1$ / $F_2$ 独立通过 | 严格无冲突 | Patch/Tree/HEAD 一致 | 含超时对数 | 中位 / 均值墙钟 | 均值费用 | `start_wait` / `wait_need` / `converged` | 关键统计对照（12 仓 95% CI & 检验） |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `CooperBench v0.0.19 (solo)`（`E1` `arm0_solo`，单 Agent 双特性，GCP 补跑） | `14 / 30` (`46.7%`) | `10 / 20` (`50.0%`) | `4 / 10` (`40.0%`) | `13 / 25` (`52.0%`) | `20/30` / `19/30` | `14 / 30` | —（单补丁） | `2/30` | `682.7s` / `695.7s` | `$0.171` | — | 单智能体预算参照（非算力匹配）；Tanral − `solo`: `+13.3pp`（`+5/−1`, McNemar `p=0.2188`, 12 仓置换 `p=0.1250`） |
| `CooperBench v0.0.19 (coop)`（`236` 条消息） | `8 / 30` (`26.7%`) | `4 / 20` (`20.0%`) | `4 / 10` (`40.0%`) | `8 / 25` (`32.0%`) | `17/30` / `9/30` | `7 / 30` | `0/0/15` | `8/30` | `846.0s` / `856.1s` | `$0.479` | `0 / 0 / 0` | 官方自由通信基线 |
| **`Tanral 2.5.6 (online)`** | **`18 / 30` (`60.0%`)** | **`12 / 20` (`60.0%`)** | **`6 / 10` (`60.0%`)** | **`17 / 25` (`68.0%`)** | **`22/30` / `20/30`** | **`17 / 30`** | **`26/26/28`** | `3/30` | `666.8s` / `757.5s` | `$0.420` | **`30 / 29 / 28`** | vs `coop`：**`+33.3pp [+16.7, +50.0]`**, McNemar `+10/-0, p=0.0020`, **12 仓置换 $p=0.0156$** |
| 先后串行（`arm2_serial`，基础提示词） | `17 / 30` (`56.7%`) | `12 / 20` (`60.0%`) | `5 / 10` (`50.0%`) | `16 / 25` (`64.0%`) | `23/30` / `20/30` | `17 / 30` | —（接力） | `0/30` | `655.1s` / `798.5s` | `$0.366` | — | Tanral − 串行：`+3.3pp [0.0, +11.5]`, McNemar `p=1.0000` |
| 先后串行 + 对齐提示词与需求原文（`E2` `arm2_serial_matched`，GCP 补跑） | `14 / 30` (`46.7%`) | `10 / 20` (`50.0%`) | `4 / 10` (`40.0%`) | `13 / 25` (`52.0%`) | `21/30` / `20/30` | `14 / 30` | —（接力） | `13/30` | `1846.8s` / `1756.7s` | `$0.353` | — | 跨批次单步耗时翻倍致 `13/30` 超时；未超时 `17` 对（事后分层描述）`10/17` vs `arm2_serial` `10/17` |

*(背景参照：官方 `manifest_c1_30.json` 记录 GPT-5.5 同 `30` 对为 `solo 15/30`、`coop+git 16/30`；CooperBench 官方全量榜单（`652` 项）Gemini 3 Flash + OpenHands 为 `solo 48.6%`、`coop 26.2%`。注：`arm0_solo` 与 `arm2_serial_matched` 于主批次后 3 天在 GCP 断网云主机补跑，采用相同模型、温度 `0`、相同清单、相同容器镜像与评分器。)*

表 4 与表 5 得出六项核心观察：
1. **消除自由消息协作退化，并给出现有单智能体预算下的 `solo` 参照**：在主证据表 5 上，交换 `236` 条自由消息的官方 `CooperBench v0.0.19 (coop)` 通过率为 **`26.7% (8/30)`**，接入 `Tanral 2.5.6 (online)` 后联合通过率升至 **`60.0% (18/30)`**（vs `coop` `+33.3pp`, `+10/-0`, McNemar $p=0.0020$；冲突子集 `20.0% → 60.0%`, $p=0.0078$；`25` 对未见子集 `8/25 → 17/25`）。在最终提交物上，Tanral 的两项特性测试分别通过 `F1 22/30` 和 `F2 20/30`，普通串行为 `F1 23/30` 和 `F2 20/30`，自由消息组为 `F1 17/30` 和 `F2 9/30`；两项分项指标均高于自由消息组（注：各 Agent 合并前的补丁未单独评分）。按 `coop` 轨迹是否打印额外 `remotes/origin/*` 做敏感性观察：打印过的 `16` 对上 `coop → Tanral` 为 `5/16 → 10/16`，其余 `14` 对为 `3/14 → 8/14`。表 4 与表 5 的 12 仓精确置换检验均得 $p=0.0156$，因为两者按仓聚合后恰好均为 **`7/12` 个仓库净胜、`0` 个负向、`5` 个持平**（$2 / 2^7 = 0.015625$，详见 `reproduced_tables_v1.9.json`）。作为单智能体参照，主批次 3 天后在 GCP 补跑的同模型 `arm0_solo`（`E1`）得分为 **`46.7% (14/30)`**（未见子集 `13/25 = 52.0%`）：Tanral 在本样本多通过 `4` 对（`+13.3pp`, `+5/-1`, 精确 McNemar $p=0.2188$, 12 仓置换 $p=0.1250$；注：仅 `6` 个不一致对分布于 `12` 仓时，仓级 Bootstrap 95% CI `[+3.1, +27.3]` 偏乐观，应以精确检验为准）。但我们**不**将这 `+4` 对解读为协调超越单智能体的总体优效：除统计不显著与跨批次主机差异外，`solo` 仅分配单个智能体的 `100` 步 / `1200s` 预算完成两项特性（费用 `$0.171`），而双智能体臂各分配 `100` 步 / `1200s`（费用为 `solo` 的 `2.46×`，未做算力匹配 [PACE]），且普通编排器串行（`17/30`, `+4/-1` vs `solo`）同样高于 `solo`，该差值主要反映双智能体分工与算力加倍。
2. **协议事件与时间窗口证明实际运行方式为实质排队交接**：按结构化事件时间戳核对表 5 全部 `30` 份 `tanral_events.json`：`30/30` 对首次交付者均为先发方 `T-1`，均在首次 `task_planned` 前触发 `start_wait` 并在先发方登记计划后 `start_released`（包括全部 `10/10` 对名义非冲突任务，决策引擎在本基准上未判出 `independent`）；其后 `29/30` 对在后发方登记计划时再次进入 `wait_need` 直至先发方交付。**以时间计，在先发方首次交付前的窗口内（窗长中位 `277.0s`），按每对任务先计算占比再取中位数，后发方未处于等待的占比中位为 `2.4%`（即按对等待占比中位数为 `97.6%`；后发方非等待绝对时长中位为 `4.8s`，若以两中位数直接相除为 `4.8 / 277.0 = 1.7%`）**，仅 `4/30` 对非等待超过 `60s`。唯一未触发 `wait_need` 而与先发方并发运行 `368.0s` 的任务对（`huggingface_datasets_task/3997/f1_f2`），恰好也是全集唯一触发交付安全网 `gate_pull_first`（`409 PULL_FIRST`）的任务对。先发方交付后，后发方基于真实提交实现并触发单向收敛（`28/30` 对记录 `converged`）。这一实证图景与 Claim Plane（`96.7%` 串行化）高度一致，表明 Tanral 在该负载下实际以云端重叠排队、需求与提交交接及交付后收敛为主运行。
3. **提示词与需求原文对齐串行组（`E2` `arm2_serial_matched`）与归因边界**：为检验附录 C 所述的四条额外提示词与先发方需求原文共享的影响，我们在同 `30` 对清单上补跑了 `arm2_serial_matched`（串行 Agent 2 获得 Agent 1 完整需求原文及一致的四条指令，附录 C.4；注：表 5 Tanral 组 `27/30` 对的先发方在交付后才看到后发方需求，故仅向后发方透传需求与 Tanral 实际运行一致）。结果显示 `arm2_serial_matched` 全集得分为 **`14/30 (46.7%)`**（未见子集 `13/25 = 52.0%`），步数与普通串行几乎相同（中位 `73` vs `75` 步），但该跨日 GCP 批次单步耗时约为主批次 2 倍（中位 `10.56s/步` vs 原本地串行 `5.33s/步`；注：Tanral 单步含最长 `300s` 的 `task wait`，不直接对比单步耗时），导致 `13/30` 对（`17` 个智能体）在 `1200s` 上限处截断（普通串行为 `0/30` 超时）。因此，E2 未能提供与原三臂完全可比的受控对照：它与普通串行的 `3` 题差距全部落在这 `13` 对超时任务中（`4/13` vs `7/13`）；按“是否超时”事后分层描述，在未超时的 `17` 对上两组同为 `10/17`（事后分层仅作描述，不能作因果识别）。我们只能审慎总结：本样本内未观察到额外指令与需求透传对串行组的增益。同时，无额外四条指令、无需求共享的普通串行组已取得 `17/30`（与 Tanral `18/30` 仅差 `1` 对），提供了一个不依赖 E2 的强参照；但这些观察仍不能将排队、需求交接与 Git 收敛的各自贡献分解开，同机同时段、按步数限定预算的严格对照留待会议版。
4. **`Patch/Tree/HEAD` 指标差异解释**：表 5 中 `head_identical` 仅比对双容器 `git rev-parse HEAD`（忽略未提交工作树差异），而 `tree_identical` 与 `patch_identical` 包含最终工作树全量改动（`run_paper_c1.py` `_extract_git_state`）。因此 `coop` 基线有 `15/30` 对双方均未创建新提交而同停在 `base_commit`（`HEAD=15`），但工作树各自改写互不相同（`Patch/Tree=0`）；`Tanral 2.5.6 (online)` 中 `28/30` 对共享终态 `HEAD`，其中 `2` 对保留了极小未提交工作树差异，故 `Patch/Tree/HEAD = 26/26/28`。
5. **代价与预算不对称对照**：两表上 `Tanral 2.5.6 (online)` 与普通编排器串行的通过率差（`-5.0pp`, `+3.3pp`）均落入单次运行噪声范围内 [NoiseFloor]，小样本下不作等价宣称。基于未四舍五入均值，表 4 相对串行总输入 `+6.1%`、未缓存输入 `+13.1%`、输出 `+16.6%`、中位墙钟 `+2.3%`；表 5 均值费用较普通串行高 `+14.8%`（较 `coop` 低 `12.3%`，较单智能体 `solo` `$0.171` 高 `2.46×`），中位墙钟较普通串行高 `+1.8%`（较 `coop` 快 `21.2%`），符合 MergeGym [MergeGym] 关于排队消除冲突但墙钟与串行相当的规律。同时表 5 存在预算计时不对称：普通串行组 $B$ 在 $A$ 完成后才启动并享有完整 `1200s`（`0/30` 超时），而 Tanral 组 $B$ 等待计入 `1200s`（`3/30` 超时）。
6. **部署形态差异**：编排器串行由脚本在单机顺序拉起双进程；当无单一编排进程时，Tanral 以云端控制面在本文规模下取得了与编排器串行相近的通过率。尚未与同样不需中心编排的“一律排队”分布式锁对照（见 §6）。

---

### 5.3 RQ1-B：ParallACT v2 跨基准与跨批次清理敏感性对照（含官方 `reconciler`）

#### 表 6：ParallACT v2 跨基准评测及原批次 Tanral 对后续清理基线的跨批次对照（`Codex CLI 0.169.0` + `Claude Code 2.1.327` × `deepseek-v4.1-flash-1017-fast`，`20` 题 / `10` 仓，共 `100` 次运行，启用官方全策略判分）
*（注：上三行为同日原批次 `60` 次，其中两基线保留 `remotes/origin/*` 且各有 `14/20` 题转录中出现宿主镜像路径字符串 `repo_cache/mirrors`（未必读取镜像提交内容），**原批次 `Tanral` 组剥离了 `origin` 仍有 `2/20` 题通过 `team.git/objects/info/alternates` 执行了宿主镜像 Git 查询（另 `NodeBB-da02` 仅在文件列表中出现 `alternates` 文件名而未读取镜像）**；下两行为相隔 2 天剥离工作区 `origin/*` 与 `alternates` 的 E3 跨批次基线重跑 `40` 次，且 E3 采用 `--depth=1` 浅克隆不含 `base_commit` 之前历史，对基线不利。因两批次间两基线墙钟与 Token 整体上升 `45%–83%`，跨批次效率不作比较。）*

| 协作系统与工作区条件 | 官方全策略通过率（含 `reconciler`） | `12` 题未见子集 | 仅 `git-merge` 通过率 | 互补型（`N=10`） | 矛盾型（`N=10`） | `git-merge` 无冲突合并率 | 中位 / 均值墙钟 | 统一口径均值输入 / 未缓存 / 输出 Token | 关键统计对照（10 仓 95% CI & 检验） |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 无协调并行（原批次，保留 `origin/*`，`14/20` 现镜像路径） | `5 / 20` (`25.0%`) | `3 / 12` | `3 / 20` (`15.0%`) | `3 / 10` | `2 / 10` | `9 / 20` (`45.0%`) | `163.1s` / `288.5s` | `2.85M` / `0.20M` / `30.4K` | 同日并行基线（`reconciler` 挽救 `+2` 题） |
| 先后串行（原批次，保留 `origin/*`，`14/20` 现镜像路径） | `14 / 20` (`70.0%`) | `10 / 12` | — | `6 / 10` | `8 / 10` | —（接力） | `354.4s` / `357.1s` | `3.53M` / `0.19M` / `37.2K` | Tanral − 原串行：`-10.0pp [-25.0, 0.0]`, `p=0.6875` |
| **`Tanral 2.5.6 (online)`（原批次，`2/20` 执行镜像 Git 查询）** | **`12 / 20` (`60.0%`)** | **`7 / 12`** | **`11 / 20` (`55.0%`)** | **`6 / 10`** | **`6 / 10`** | **`19 / 20` (`95.0%`)** | **`305.0s` / `282.1s`** | `4.37M` / `0.20M` / `58.4K` | vs 原并行：**`+35.0pp [+15.0, +55.0]`**, McNemar `+8/-1, p=0.0391`（探索性）, 10 仓置换 `p=0.0312` |
| 无协调并行（**E3 跨批次清理版**，`--depth=1`，`queried=0/20`） | **`6 / 20` (`30.0%`)** | **`3 / 12`** | `4 / 20` (`20.0%`) | `3 / 10` | `3 / 10` | `11 / 20` (`55.0%`) | `298.5s` / `376.5s` | `4.12M` / `0.30M` / `45.8K` | **跨批次全集**：`+30.0pp`, 全策略 `+7/-1, p=0.0703`（`git-merge` 无冲突 `19/20 vs 11/20, p=0.0078`）；剔除 `vuls-878` 后 `11 vs 6` (`p=0.125`) |
| 先后串行（**E3 跨批次清理版**，`--depth=1`，`queried=0/20`） | **`10 / 20` (`50.0%`)** | **`7 / 12`** | — | `4 / 10` | `6 / 10` | —（接力） | `520.2s` / `516.7s` | `5.52M` / `0.32M` / `59.4K` | **跨批次全集**：`+3/-1, p=0.6250`；剔除 `vuls-878` 后 `11 vs 10` (`+2/-1, p=1.000`) |

关键实证发现、镜像访问审计与敏感性分析如下（全部由 `reproduce_all_tables.py` 确定性复算）：
1. **原批次 `Tanral` 组宿主镜像读取披露与剔除敏感性分析**：复查原批次 `Tanral 2.5.6 (online)` 全部 `20` 份转录发现，尽管其工作区剥离了 `origin/*`，仍有 **`2/20`** 题的 Agent A 通过 `team.git/objects/info/alternates` 实际执行了针对宿主机 `repo_cache/mirrors` 的 Git 查询（另 `NodeBB-da02` 的 B 方仅在文件列表中出现 `alternates` 文件名而未读取镜像；而原批次两基线各有 `14/20` 题转录中出现 `repo_cache/mirrors` 字符串，包含 `git remote -v` 等列表输出，未必读取镜像提交内容）：其一为互补题 `future-architect/vuls-878`（基准 `e4728e3`，转录第 90–101 行读取 `e4728e3..878c25bf` 差异并明确将 `878c25bf` 识别为上游修复，且该题列入开发未见子集、Tanral 通过而两 E3 基线均失败）；其二为矛盾题 `qutebrowser/qutebrowser-8f46`（Agent A 对宿主镜像执行了多条 `git` 差异查询，Tanral 与 E3 串行均通过、两并行基线均失败）。按剔除规则并列给出敏感性结果：
   - **剔除已确认读取上游修复的 `vuls-878`（`N=19`）**：官方全策略下 `Tanral` `11/19` 对 E3 无协调并行 `6/19`（`+6/−1`, 双侧 exact McNemar $p=0.125$），对 E3 串行 `10/19`（`+2/−1`, $p=1.000$）；开发未见子集为 `6/11` vs E3 串行 `7/11`（E3 并行 `3/11`）；`git-merge` 无冲突合并率为 **`18/19` vs `11/19`**（$p=0.0156$，探索性）。
   - **同时剔除全部 `2` 题镜像查询记录（`N=18`）**：官方全策略下 `Tanral` `10/18` 对 E3 无协调并行 `6/18`（`+5/−1`, $p=0.2188$），对 E3 串行 `9/18`（`+2/−1`, $p=1.000$）；开发未见子集为 `5/10` vs E3 串行 `6/10`（E3 并行 `3/10`）；`git-merge` 无冲突合并率为 **`17/18` vs `11/18`**（$p=0.0313$，精确值 `0.03125`，探索性）。
2. **跨批次波动、浅克隆差异与效率不可比性**：原批次串行到 E3 串行由 `14/20` 降至 `10/20`，逐题为 `4` 题由过转败（`ansible-3790`、`element-web-6961`、`vuls-2923`、`vuls-878`）、`0` 题由败转过（符号检验 $p=0.125$）；但在原批次内，串行组查过上游的题通过 `7/11`、未查过的通过 `7/9`，且同期仅做剥离引用的无协调并行组也有 `5/20` 题结果翻转（`2` 题由过转败、`3` 题由败转过），此外 E3 基线使用 `--depth=1` 浅克隆不含 `base_commit` 之前历史（对基线不利）。因此，**仅凭 E3 无法将 `14/20 → 10/20` 归因于剥离引用，亦不能排除批间波动与浅克隆影响**。同时，E3 批次两基线的墙钟与输入 Token 均较原批次整体抬升（无协调并行墙钟 `+83%`、输入 `+45%`；串行墙钟 `+47%`、输入 `+56%`），而 Tanral 组未在 E3 批次重跑；**故不将旧批次 Tanral 与新批次基线的墙钟/Token 做跨批次效率对比**（同日原批次内，Tanral 相对原串行输入 Token 多 `+23.6%`、中位墙钟快 `13.9%`）。
3. **E3 审计标记与合并质量**：E3 代理日志共 `4,189` 条，放行 `3,189` 条且 **100% 仅限 `api.isoquant.ai:443`**；`e3_origin_audit_summary.json` 报告两基线 `queried_origin_history=0/20`，但仍记录到并行组 `remotes_origin_exposed=1`（`flipt-c129`）及两基线 `mirror_or_alternates_referenced` 为 `4` 与 `7`。因 E3 原始转录未归档且运行于宿主机目录而非容器隔离环境（详见 `experiments/e3_strip_patch_note.md`），上述 `12` 个正则标记无法事后逐条核实。在合并维度上，Tanral 在全集上相对原并行（`9/20 = 45.0%`）和 E3 并行（`11/20 = 55.0%`）保持 `19/20 (95.0%)` 的 `git-merge` 无冲突合并率（$p=0.0020$ 与 $p=0.0078$，探索性；剔除 `vuls-878` 为 `18/19 vs 11/19`, $p=0.0156$，探索性；剔除两题为 `17/18 vs 11/18`, $p=0.0313$，探索性）；真正完全受控的容器隔离同期三臂重跑留待会议版。

---

### 5.4 RQ2：排队式协调下条件式严格范围策略的同版本配对消融（`40` 次运行）

我们在同一 GCP 主机、同一天、同一 **`Tanral 2.5.2 (offline)`**（启用决策引擎：`Fail-Open` 组 `19/20`、`Fail-Closed` 组 `17/20` 进入 `start_wait`）、同一模型与客户端（`OpenHands SDK 1.10.0` + Vertex AI `gemini-3-flash-preview`，单智能体预算 `1200s / 100 步`，温度 `0`）、同一提示词与同一 Git 工作流下，对 `manifest_c3_20.json` 全部 `20` 对硬冲突任务执行了**按对反平衡启动、并发执行（`max_run=3`）**的配对消融（`40/40` 完成、`0` 次 `429`、`0` 失败）。

**处理变量的精确语义**：在 `Tanral 2.5.2 (offline)` 服务端实现中，`admission_mode=fail_closed` 执行**条件式严格范围拒绝**——在 `task_plan` 阶段，仅当仍有开放态同伴或本次上报的 `touched` 已含未声明路径时拒绝扩域并返回 `409 SCOPE_VIOLATION`；当上述条件解除后允许将新路径并入计划，随后的 `task_done` 按当前 `t.paths` 校验；决策引擎不可达时亦保守 `WAIT`。全部 `26` 次 `scope_enforcement_failure` 事件均发生在交付与扩域阶段（`14` 次 `done`、`12` 次 `plan_amend`），`0` 次为 `judge_unavailable`。

#### 表 7：`Tanral 2.5.2 (offline)`（`OpenHands SDK 1.10.0` + `gemini-3-flash-preview`，`1200s / 100 步`）默认告警策略 vs. 条件式严格范围策略（`fail_closed`）配对消融（`20` 对 × `2` 臂 = `40` 次运行）

| 策略配置（同一 `Tanral 2.5.2 (offline)`、同模型/提示词、反平衡启动） | 官方通过率（`N=20`） | 严格无冲突 | $F_1$ / $F_2$ 通过 | `scope_enforcement_failure` 拦截 | 真实测试 / 源码拦截 | 同 `11` 对被拦路径在终版补丁出现数 | `1200s` 预算下观测墙钟（中位 / 均值） | 均值步数 / 均值费用 | 含 `1200s` 超时对数 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **`Tanral 2.5.2 (offline)`（默认告警 `fail-open`）** | **`8 / 20` (`40.0%`)** | `6 / 20` | `12/20` / `10/20` | `0 / 20` (`0` 次) | `0 / 20` | **`6 / 11` (`54.5%`)** | `1226.9s` / `1129.5s` | `154.1` / `$0.341` | `13 / 20` |
| **`Tanral 2.5.2 (offline, fail-closed)`（条件式严格范围）** | **`7 / 20` (`35.0%`)** | `6 / 20` | `13/20` / `9/20` | **`11 / 20` (`55.0%`, `26` 次)** | **`11 / 20` (`9` 测试 + `2` 源码)** | **`2 / 11` (`18.2%`)** | `1208.9s` / `1156.6s`（均值 `+2.4%`，中位 `-1.5%`） | `169.6 (+10.1%)` / `$0.369 (+8.1%)` | `10 / 20` |

审慎解读上述数据，得出三项核心发现与严格边界：
1. **过半任务遭遇真实开发文件拒绝，且绝大多数落在先发方单独工作时**：条件式严格范围策略在三层口径下的计数分别为：**任务对级 `11 / 20 (55.0%)` 对触发拦截、事件级累计 `26` 次拒绝（`14` 次 `done`、`12` 次 `plan_amend`，`0` 例 `AGENTS.md` 拦截）、文件级覆盖 `11` 个真实文件（每对取主被拦文件：`9` 份测试文件 + `2` 份源码 `dspy/clients/__init__.py` 与 `tree.go`）**，通过率无提升（`8/20` vs `7/20`, McNemar $p=1.0000$）。**按角色与同伴状态进一步拆分（已纳入 `reproduce_all_tables.py`）**：`26` 次拒绝中有 **`20` 次落在先发任务 `T-1`**（`9/11` 对：`11` 次 `done`、`9` 次 `plan_amend`），仅 `6` 次落在 `T-2`（`3/11` 对：`3` 次 `done`、`3` 次 `plan_amend`）；**且 `T-1` 的 `20` 次拒绝中有 `18` 次发生时控制面记录后发任务 `T-2` 正处于等待状态（`start_wait`/`wait_need`）**。也就是说，在本文“重叠即排队”的运行方式下，条件式严格范围拒绝的多是控制面记录同伴正在等待时的先发扩域；**表 7 衡量的是在已近乎串行的协调上再叠加严格范围的摩擦，不能推广为“严格范围在允许选择性并发的调度下没有收益”**。
2. **精确四格留存与“被拒—再申报—交付”生命周期**：按 manifest 特性编号 `agent{fid}.patch` 逐对核查被拦 `11` 对，精确四格分布为：两臂均有 `1` 对（`dirty_equals/43/f3_f7` `tests/test_other.py`）、仅 `Fail-Open` 有 `5` 对（含 `go_chi:27` `tree.go` 及 4 份测试文件）、仅 `Fail-Closed` 有 `1` 对（`dspy/8394/f4_f5` `dspy/clients/__init__.py`）、两臂均无 `4` 对（总计 `6/11` vs `2/11`, 描述性 exact McNemar $p=0.2188$）。Closed 臂仍含被拦路径的 `2` 例均为 `T-2` 先被拒、待扩域条件满足后重新申报计划（文件数分别由 `4→5` 与 `2→3`）并交付；而在 `go_chi:27` 上，核心源码 `tree.go` 在 `Fail-Open` 保留并通过、在 `Fail-Closed` 被拒后终态缺失并失败。
3. **预算截断、超时判分规则与跨批次敏感性**：当容器触及 `1200s` 超时，评测脚本仍提取该容器当前工作树全量 diff（`git add -A && git diff --cached <base_commit>`）并送入官方 Docker 测试评分（超时对中 `Fail-Open` 有 `5/13`、`Fail-Closed` 有 `1/10` 仍通过 `both_passed`）。本批 `80` 个 Agent 中共 `42` 个超时（`Fail-Open` `24`、`Fail-Closed` `18`），**两臂均未超时的仅有 `4/20` 对，其通过率为 `2/4` vs `2/4`**。同一 `fail_closed` 配置在早期本机批次通过 `11/20`（`2/20` 超时、中位 `795.9s`、步耗时中位数 `8.97s`），而在本次 GCP 批次为 `7/20`（`10/20` 超时、中位 `1208.9s`、步耗时中位数 `13.37s`）。全集墙钟（`+2.4%`, $p=0.6310$）与费用（`+8.1%`, $p=0.3475$）均不显著；被拦 `11` 对均值墙钟 `+13.9%`（$p=0.0868$）、未拦 `9` 对 `-10.1%`（$p=0.0428$）。因此表 7 的核心证据是 `26` 次真实文件拒绝的协作摩擦，通过率与墙钟仅作描述。

---

### 5.5 RQ3：控制面端到端微基准与 `Accept` 扩展实践教训

#### 表 8：`Tanral 2.5.2 (offline)` 空载环回端到端微基准实测
*（由作者在闭源离线控制面 `Tanral 2.5.2 (offline)` 上于空载 2-vCPU Intel Xeon Platinum、Node v24.21.0、SQLite WAL 模式（落盘于宿主机 `ext4` 磁盘 `/tmp`，默认 `PRAGMA synchronous=FULL`）下实测；事件驱动写盘唤醒处于 `~20 ms` 量级，低毫秒级（`2–3 ms`）特性单列于已连接 MCP 读查询。全部 MCP 用例均在真实绑定工作区断言 `isError === false` 并校验返回任务 ID 与预置 Cloud Spec 契约正文，原始样本存档于 [`bench_control_plane_results.json`](../experiments/bench_control_plane_results.json)。）*

| 测量项与精确计时边界 | 样本数 `N` | `p50` 延迟 | `p95` / `max` 延迟 | 均值 | 工程意义与说明 |
|---|---:|---:|---:|---:|---|
| 进程内事件内核唤醒（`store.call('task_done')` 前 → 收到 `GO`） | `50` | **`20.4 ms`** | `p95 = 22.3 ms` / `max = 25.6 ms` | `20.6 ms` | 含完成写盘 `ext4` WAL fsync + 等待回调，消除轮询 |
| 环回 HTTP 端到端唤醒（发出 `POST /v1/task_done` → 等待端收 `GO`） | `50` | **`23.8 ms`** | `p95 = 63.7 ms` / `max = 103.5 ms` | `31.1 ms` | 环回交接处于数十毫秒量级 |
| 短租约过期后释放延迟（服务端 `lease_expires_at` → 收 `GO`，`lease=5s`, `sweep=25ms`） | `5`（探索性） | **`24.0 ms`** | `max = 29.0 ms`（`N=5` 不报 `p95`） | `24.6 ms` | 紧贴 `25ms` 清道夫周期；`N=5` 仅作探索性延迟量级参考 |
| 路径仲裁 `task_plan` 环回 HTTP 延迟（`ext4` WAL + 逐路径边写入） | `100` | `111.1 ms` | `p95 = 201.4 ms` / `max = 223.1 ms` | `118.4 ms` | 基准循环向同一任务累增至 `80` 路径且 `upsertEdge` 未合批事务，故受 `ext4` 同步刷盘影响显著高于单路径 `task_done` |
| 已连接 MCP 端到端调用 `tanral_task_status`（`handleMcpRequest` → HTTP → SQLite 读） | `50` | **`2.56 ms`** | `p95 = 4.98 ms` / `max = 15.67 ms` | `3.02 ms` | 真实链路校验正确任务 ID，毫秒级返回 |
| 已连接 MCP 2 跳 Cloud Spec 图谱查询 `tanral_impact` | `100` | **`2.04 ms`** | `p95 = 3.44 ms` / `max = 7.81 ms` | `2.32 ms` | 真实链路命中预置契约正文，毫秒级检索 |

**实践教训：可选 `Accept` 扩展的实测负结果**。在 CooperBench OpenHands 同 `15` 对平衡子集（附录表 A1）上，三种 `Tanral 2.5.2 (offline, Accept)` 变体分别取得 `8/15`（`1164.2s`）、`5/15`（`1095.9s`）与 `8/15`（`1259.9s`），并伴随测试正文上传与显著下游时间挤占（注：默认组 `9/15` 运行于 `Tanral 2.5.6 (online)` 而三组 Accept 运行于 `Tanral 2.5.2 (offline)`，不做跨版本因果归因）。基于延迟与摩擦权衡，线上默认关闭 `Accept` 扩展。

---

## 6. 效度威胁、局限性与利益冲突声明（Threats to Validity & Disclosures）

1. **内部效度（Internal Validity）**：
   - **工作区 Git 初始化不对称、镜像标签与宿主镜像可达性**：（i）表 5 五臂并非完全对称：`solo` 保留镜像原 Git、`coop` 保留原 `origin` 并增设 `team`，仅其余三臂替换 `origin` 为干净裸仓；只读检查 `17` 个可用容器镜像（覆盖 `24/30` 对）确认镜像原 `origin` 引用及标签可超前基准（如 `Click 2068` 领先 `219` 提交），`coop` 中 `16/30` 对打印过额外 `remotes/origin/*`（`5/16 → 10/16`，其余 `14` 对 `3/14 → 8/14`）；会议版须从同一仅含基准对象的工作区初始化各臂并归档对象可达性核验。（ii）表 6 原批次中两基线各有 `14/20` 题转录中出现宿主镜像路径字符串 `repo_cache/mirrors`（未必读取镜像提交内容），而 `Tanral 2.5.6 (online)` 有 `2/20` 题（`vuls-878` 明确识别上游修复、`qutebrowser-8f46`）经 `team.git/objects/info/alternates` 实际执行了宿主镜像 Git 查询（另 `NodeBB-da02` 仅在文件列表中出现 `alternates`）；E3 虽剥离工作区引用，但采用 `--depth=1` 浅克隆不含 `base_commit` 之前历史（对基线不利）、仅重跑两基线、未归档原始转录且 `e3_origin_audit_summary.json` 仍有 `1`、`4` 与 `7` 条正则标记，故表 6 并列给出剔除 `vuls-878`（`19` 题）与剔除全部 `2` 题（`18` 题）的敏感性，并将容器隔离同期三臂重跑留待会议版。（iii）表 4（CooperBench CLI）仍为未剥离原批次。此外，E1/E2 与 E3 分别晚主批次 3 天、2 天在 GCP 补跑，跨批次步耗时与 Token 漂移使跨批次效率不可比。
   - **表 4 PyPI 访问**：本机时间窗因测试依赖安装放行了 `321` 次 PyPI 请求，个别 Agent 安装过被测库发布版（如 `tiktoken==0.9.0`）；表 5（含 E1/E2）、表 6（含 E3）、表 7 均严格禁止 PyPI。
   - **预算计时不对称与预算截断**：表 5 普通串行组 $B$ 享有完整 `1200s` 而 Tanral 组 $B$ 等待计入预算；`arm2_serial_matched` 因跨日 GCP 单步耗时翻倍（`10.56s` vs `5.33s`）在 `13/30` 对触发 `1200s` 截断；表 7 仅 `4/20` 对双臂未超时，且跨批次观察差（`4` 对）大于同批配对差（`1` 对）。
   - **开发/冒烟暴露与双版本分工**：CooperBench `5/30` 与 ParallACT `8/20` 已拆报（附录 B）。主表 4–6 评测 `Tanral 2.5.6 (online)`，表 7–8 与 TLA+ 针对 `Tanral 2.5.2 (offline)`；两者服务端源码均不开源，且均启用了服务端语义决策引擎。
2. **构念效度（Construct Validity）**：
   - **提示词与需求共享因素的归因边界**：针对表 5 中 Tanral 提示词多出四条指令且透传先发方需求原文的混杂，补跑的 `arm2_serial_matched`（附录 C.4）因单步耗时翻倍致 `13/30` 对超时，未能完成严格受控归因（未超时 `17` 对 `10/17` vs `10/17` 属事后分层，仅作描述）；无额外指令、无需求共享的普通串行组已取得 `17/30`（与 Tanral `18/30` 相近）提供了强参照，但现有数据仍无法定量分解排队、需求交接与 Git 收敛各自的边际贡献。
   - **排队程度、无选择性并发证据与缺少“一律排队”锁基线**：表 5 全部 `30/30` 对（**包括全部 `10/10` 对名义非冲突任务**）均触发了 `start_wait`，决策引擎在本基准上未判出 `independent`，因此本文**没有任何选择性并发的实证证据**；先发交付前按对等待占比中位为 `97.6%`，`gate_pull_first` 仅触发 `1/30`。同模型 `solo` 基线（`14/30`，跨批次且仅单智能体预算、未做算力匹配 [PACE]）与 Tanral（`18/30`）之差未达统计显著（$p=0.2188$），且普通串行同样高出 `solo`（`17/30`）；同时本文尚未包含不需中心编排的“一律排队”分布式锁对照，故不能宣称优于简单分布式锁，亦无法将总收益拆解至单个子模块。
   - **表 7 消融条件**：表 7 是在排队式运行下测量条件式文件级严格范围的摩擦（`20/26` 次拒绝落在先发方 `T-1`，其中 `18` 次发生时控制面记录 `T-2` 正在等待），与允许选择性并发并支持 contingent 提升的 `Claim Plane (dynamic, fail-closed)` 处理变量不同，不可视为同一算法的直接复现。
   - **共同终态评分**：收敛后双方补丁一致（表 5 `26/30`）使 CooperBench 走 `skip-merge-identical`，测试的是双方合并后的共同终态。在最终提交物上，Tanral 的两项特性测试分别通过 `F1 22/30` 和 `F2 20/30`，普通串行为 `F1 23/30` 和 `F2 20/30`，自由消息组为 `F1 17/30` 和 `F2 9/30`；两项分项指标均高于自由消息组，各 Agent 合并前的补丁未单独评分。
3. **外部效度与计划偏离（External Validity & Scope Adjustment）**：
   - 全部实验均为单次运行（温度 `0`）、双智能体、单机隔离容器/工作目录模拟；跨品牌 CLI 未做角色互换（A 固定 Codex、B 固定 Claude Code）；尚未在真实双物理主机跨公网及网络分区条件下评测。
   - 早期内部实验规划原计划执行 `3` 轮重复、4 项留一消融与 Claim Plane 同题对照；本预印本已完成双基准主评测、核心配对消融及 `solo` / 对齐串行 / E3 跨批次清理敏感性对照，将“一律排队”分布式锁对照、容器隔离同期三臂对照、算力匹配 `solo-2×`、跨物理主机实测与多轮重复留待会议正式版。
4. **结论效度（Conclusion Validity）**：
   - 3 项共主要终点按 Bonferroni $\alpha=0.0167$ 检验时，表 4 与表 5（$p=0.0020$；未校正 $\alpha=0.05$ 下脆弱性 `2` 对，Bonferroni $\alpha=0.0167$ 下翻转 `1` 对即 $p=0.0215$）保持显著，表 6 原批次（$p=0.0391$）与 E3 跨批次对照（全集 $p=0.0703$、剔除 `vuls-878` 后 $p=0.125$、剔除全部 `2` 题镜像访问后 $p=0.2188$）均属探索性；相对 `solo`（$p=0.2188$）与串行组差异未达显著，小样本下不作等价或统计优效推断；表 7 通过率（$p=1.00$）与留存四格（$p=0.2188$）均不显著。
5. **利益冲突与公开归档范围声明（Disclosures）**：
   - 本文作者为 Tanral 项目的研发与运营成员；主实验对接的 **`Tanral 2.5.6 (online)`** 与离线实验版 **`Tanral 2.5.2 (offline)`** 的服务端实现均不开源，全部实验由作者执行。
   - 本仓库共归档 **`427`** 次运行记录（正文 `350` 次主实验、补充对照与消融 + `45` 次 Accept + `20` 次早期本地 `c3_ablation` + `12` 次 `smoke2`）与 `6` 批共 `55,583` 条客户端出网审计日志，覆盖表 5（含 E1/E2）、表 6（含 E3 与 `e3_origin_audit_summary.json`、`e3_strip_patch_note.md`）、表 7 及附录的评测输出与补丁；表 4 归档全部 `60` 份评测 JSON、`60` 份 `manifest.json` 与脱敏 `origin_audit_summary.json`（未归档 `.patch` 与原始转录；E3 亦仅归档评测/清单/补丁与审计摘要，不含原始转录）。已归档日志中由 Agent `env` 打印的密钥均已替换为 `[REDACTED]`，`tanral.json` 内部环境标识已统一脱敏为 `online-hosted`，全仓经自动化扫描均为零残留。

---

## 7. 相关工作（Related Work）

- **多智能体并发编码基准与噪声/算力评估**：**SWE-bench**（`ICLR 2024`）确立了仓库级单智能体评测范式；**CooperBench v0.0.19**（`arXiv:2601.13295`）与 **ParallACT v2**（`arXiv:2611.00314`）揭示双智能体自由通信的协作退化；**Shepherd**（`arXiv:2605.10913`，以 Haiku 4.5 为工人，Opus 元智能体监督将 CooperBench 由 `28.8%` 提至 `54.7%`，仍低于同工人 `solo` 的 `57.2%`）与 **Relic**（`arXiv:2609.32965`，Opus 4.6 在全量 `469` 对上达 `79.1%`，全量参照为官方 GPT-5.5 `solo` 轨迹 `66.3%`；同模型 Opus 4.6 的 `47` 对子集上为 `28/47` vs 官方 `solo 26/47`、`peer 13/47`）展示了近期在 CooperBench 上的前沿协调探索；**MergeGym**（`arXiv:2610.04779`）量化了 FIFO 排队消除冲突与中位完工时间 `+167.3%` 的代价参照；**AI Agent PR 冲突实证**（`arXiv:2607.04697`）与 **STALE**（`arXiv:2609.25396`）刻画了真实仓库并发冲突频次与跨厂商占比（`0.50%`）；近期方法学研究亦强调单次运行噪声底（[NoiseFloor] `arXiv:2606.20695`）与算力匹配基线（[PACE] `arXiv:2611.17610`）。
- **写前准入、并发控制与跨品牌协调（最接近工作）**：（1）**写前准入**：**Claim Plane**（`arXiv:2607.21909`, `2608.00947`）揭示了 `static` 高串行化（`96.7%`）与 `dynamic fail-closed` 高拦截率（`51.1%`）；**ATM**（`arXiv:2607.00041`）通过内容标识（CID）代理执行写前准入；（2）**工具/状态层并发控制**：**CoAgent**（`arXiv:2606.15376`）在工具调用层对比 2PL/OCC 与投机撤销修复；**STORM**（`NeurIPS 2026`, `arXiv:2605.20563`）通过中介共享文件读写并拒绝基于过期视图的写入，在 Commit0-Lite 上优于单智能体与 GitWorktree（代表细粒度乐观并发路线，但需中介共享文件系统，而 Tanral 不需共享文件系统、代价是退化为排队）；**Co-Coder**（`NeurIPS 2026`, `arXiv:2606.00953`）按依赖聚类将强耦合任务退化为串行；（3）**跨品牌与去中心化协调**：**AgentRoom**（`NeurIPS 2026`, `arXiv:2608.23740`）通过 MCP 在共享 CRDT 工作区内协调多品牌非交互 CLI，得出“协调而非 CRDT 合并是关键”的结论；**Nerveplane**（`arXiv:2610.07261`）提供开源本地跨品牌 MCP 守护进程；**grite**（`arXiv:2606.19616`）基于 Git 与租约/CRDT 实现无服务器协调层（合成 Agent 评测）；**CAID**（`arXiv:2603.21489`）、**AECP**（`arXiv:2610.06481`）与 **CoAct**（ICML 2026 Workshop）分别探索异步委派、产物通信与最小协调基底；分布式短租约机制承袭经典租约模型 [Gray & Cheriton 1989]。**Tanral 的核心区别在于**：无需共享文件系统（区别于 AgentRoom 与 STORM）亦无需本地单机守护进程（区别于 Nerveplane），通过云端控制面在不托管业务仓、不持写凭证的前提下，经由重叠排队、需求交接与 Git 祖先单向收敛协调独立客户端。
- **多智能体框架与长程上下文**：**MetaGPT**（`ICLR 2024`）、**ChatDev**（`ACL 2024`）、**AutoGen**（`COLM 2024`）与 **OpenHands SDK 1.10.0**（`ICLR 2025`）提供通用多智能体运行时；**AgentCoder**（`arXiv:2312.13010`）、**SpecBuild**（`arXiv:2610.33129`）与 **TomasuLLM**（`arXiv:2609.38201`）探索测试协同与投机执行；**SWE-ContextBench**（`arXiv:2602.08316`）与 **Mem0** 聚焦长程记忆。

---

## 8. 结论（Conclusion）

本文针对“独立原生编码客户端在缺乏单一本地编排者、不托管业务代码仓且初始范围不完整下的并发协作”问题，设计并评估了云端协同控制面 **Tanral**。综合 CooperBench v0.0.19（OpenHands `5` 臂 `150` 次 + 跨品牌 CLI `60` 次）、ParallACT v2（原批次 `60` 次 + E3 跨批次清理对照 `40` 次）、`Tanral 2.5.2 (offline)` 配对策略消融（`40` 次）、可选 `Accept` 观察（`45` 次）、端到端微基准与实跑 TLA+ 检验，得出三项边界清晰的结论：
1. **云端排队交接与单向收敛可在无中心编排者下达到与编排器串行相近的可靠性**：在 `CooperBench v0.0.19` OpenHands 主评测上，`Tanral 2.5.6 (online)`、普通编排器串行与自由消息 `coop` 分别通过 **`18/30 (60.0%)`**、**`17/30 (56.7%)`** 与 **`8/30 (26.7%)`**（Tanral vs `coop` 配对 `+10/−0`, McNemar $p=0.0020$、12 仓置换 $p=0.0156$，未见子集 `8/25 → 17/25`；打印过额外 `remotes/origin/*` 的 `16` 对上为 `5/16 → 10/16`，其余 `14` 对为 `3/14 → 8/14`；最终提交物分项通过 `F1 22/30、F2 20/30` vs `coop F1 17/30、F2 9/30`）；跨批次单智能体 `solo` 为 `14/30`（未做算力匹配，$p=0.2188$），跨批次对齐串行受步耗时翻倍与 `13/30` 超时影响为 `14/30`。事件日志诚实刻画了其运行机制：表 5 全部 `30/30` 对触发初始等待，先发交付前（窗长中位 `277.0s`）后发方按对计算的等待占比中位数为 `97.6%`（非等待时长中位 `4.8s`），交付后 `28/30` 对单向收敛；唯一未进入 `wait_need` 的 `1/30` 对由 `gate_pull_first` 兜底。在 ParallACT v2 上，跨批次 E3 清理基线与原批次 Tanral 的对比（含剔除 `2/20` 宿主镜像查询后的 `19` 题与 `18` 题敏感性，官方联合通过 18 题上为 `10/18 vs 6/18`, $p=0.2188$）显示 Tanral 在全集上保持了 `19/20 (95.0%)` 的 `git-merge` 无冲突合并率（vs E3 并行 `11/20 = 55.0%`, $p=0.0078$，探索性；剔除 `vuls-878` 后 `18/19 vs 11/19`, $p=0.0156$，探索性；剔除两题后 `17/18 vs 11/18`, $p=0.0313$，探索性），而严格容器隔离同期三臂对照与分布式锁基线留待会议版。
2. **排队式协调下条件式严格范围的摩擦**：在 `Tanral 2.5.2 (offline)` 配对消融中，叠加条件式严格范围策略在 `11/20 (55.0%)` 真实测试/源码文件上触发 `26` 次拒绝，其中 `20/26` 落在先发方 `T-1` 且 `18` 次发生时控制面记录 `T-2` 正在等待，受 `1200s` 截断的运行点上未见通过率提升（`7/20` vs `8/20`；双未超时 `4` 对为 `2/4` vs `2/4`）。因此，对于以排队为主的云端协同控制面，默认采取低摩擦的 `fail-open` 告警路径并关闭 `Accept` 扩展更具工程合理性。
3. **控制面延迟边界与崩溃恢复的形式化界定**：离线控制面实测事件驱动唤醒处于 `~20 ms` 量级（单列 `2–3 ms` 的已连接 MCP 读查询）；经 TLC 实跑与独立枚举双复现的 `StrongConvergenceCounterexample.cfg` 给出了租约到期恢复的 **6 状态 / 5 次转移**强等 HEAD 反例，明确区分了无崩溃路径的等 HEAD 收敛与崩溃恢复路径的活性优先边界。

---

## 参考文献（References）

- `[AECP]` Xue, J., Wang, Y., Li, X., Mo, L., Sengupta, A., Garg, S., Ramanathan, M. K., & Kim, M. *AECP: Artifact-Exclusive Communication Protocol for Multi-Agent Code Generation*. arXiv:2610.06481, 2026.
- `[AgentCoder]` Huang, D., Bu, Q., Zhang, J. M., Luck, M., & Cui, H. *AgentCoder: Multi-Agent-based Code Generation with Iterative Testing and Optimisation*. arXiv:2312.13010, 2023/2024.
- `[AgentPR-Conflicts]` Xu, G., Subramanian, A., & Karthik, N. *AI Agent Pull Requests on GitHub: Frequency, Structure, and Merge Conflict Rates*. arXiv:2607.04697, 2026.
- `[AgentRoom]` Cho, S., & Lee, D. *AgentRoom: Concurrent Multi-Agent Coding in a CRDT-Backed Shared Workspace*. NeurIPS 2026 (arXiv:2608.23740), 2026.
- `[ATM]` Huang, E. *ATM: CID-Brokered Pre-Write Admission for Multi-Agent Code Co-Synthesis*. arXiv:2607.00041, 2026.
- `[AutoGen]` Wu, Q., Bansal, G., Zhang, J., et al. *AutoGen: Enabling Next-Gen LLM Applications via Multi-Agent Conversation*. COLM, 2024.
- `[CAID]` Geng, J., & Neubig, G. *Effective Strategies for Asynchronous Software Engineering Agents*. arXiv:2603.21489, 2026.
- `[ChatDev]` Qian, C., Liu, W., Liu, H., et al. *ChatDev: Communicative Agents for Software Development*. ACL, 2024.
- `[ClaimPlane]` Nikolaev, M. *Claim Plane: Enforceable Change Intents and Dynamic Scope for Parallel Coding Agents*. arXiv:2607.21909, 2026.
- `[ClaimPlane-Conf]` Nikolaev, M. *Claim Plane: Reliability Gains and the Limits of Selective Concurrency for Parallel Coding Agents: A 30-Pair, Three-Seed Confirmatory Study of Deterministic Pre-Write Admission*. arXiv:2608.00947, 2026.
- `[CoAct]` Qi, Z., Fan, J., Hou, K., Lin, D., Chakraborty, S., Kemertas, M., Yao, Y., Han, S. S., Zheng, H., Tang, T., Wang, X., Lakkaraju, H., & Du, Y. *CoAct: A Minimal Coordination Substrate for Decentralized LLM Agents*. ICML 2026 Workshop on Failure Modes in Agentic AI (`https://icml.cc/virtual/2026/77987`; `https://openreview.net/forum?id=AvxJqQW1X5`), 2026.
- `[CoAgent]` Lyu, H., Zhang, D., Wu, M., Wei, X., & Chen, H. *CoAgent: Concurrency Control for Multi-Agent Systems*. arXiv:2606.15376, 2026.
- `[Co-Coder]` Yang, X., Nie, L., Chandra, E., Gannutin, S., Lin, F., & Chaudhuri, S. *When Parallelism Pays Off: Cohesion-Aware Task Partitioning for Multi-Agent Coding*. NeurIPS 2026 (arXiv:2606.00953), 2026.
- `[CooperBench]` Khatua, A., Zhu, H., et al. *CooperBench: Why Coding Agents Cannot Be Your Teammates Yet*. arXiv:2601.13295, 2026.
- `[GrayCheriton1989]` Gray, C., & Cheriton, D. *Leases: An Efficient Fault-Tolerant Mechanism for Distributed File Cache Consistency*. SOSP, 1989.
- `[grite]` Sarkar, D. *Before the Pull Request: Mining Multi-Agent Coordination*. arXiv:2606.19616, 2026.
- `[Mem0]` Chhikara, P., et al. *Mem0: Building Production-Ready AI Agents with Scalable Long-Term Memory*. arXiv, 2025.
- `[MergeGym]` Subramanian, A., Xu, G., & Karthik, N. *Asymmetric Repository Lineage Modeling and Verifier-Guided Coordination in Concurrent AI Coding Agents*. arXiv:2610.04779, 2026.
- `[MetaGPT]` Hong, S., Zhuge, M., Chen, J., et al. *MetaGPT: Meta Programming for A Multi-Agent Collaborative Framework*. ICLR, 2024.
- `[Nerveplane]` Muku, S. *Verifying Coordination in Parallel Coding Agents: NP-Bench and a Scheduling Planner*. arXiv:2610.07261, 2026.
- `[NoiseFloor]` Kaliyev, A. T., & Maryanskyy, A. *How Much Coordination Gain Is Real? A Paired Noise-Floor Protocol for Multi-Agent LLM Benchmarks*. arXiv:2606.20695, 2026.
- `[OpenHands]` Wang, X., Li, B., Song, Y., et al. *OpenHands: An Open Platform for AI Software Developers as Generalist Agents*. ICLR, 2025.
- `[PACE]` Sajjadi Mohammadabadi, S. M. *PACE: More Agents, More Samples, or More Thinking? Untangling Coordination, Ensembling, and Test-Time Compute in Multi-Agent LLMs*. arXiv:2611.17610, 2026.
- `[ParallACT]` Mediratta, R., Xiao, L., Stone, P., Biswas, J., & Stengel-Eskin, E. *Decentralized Multi-Agent Coordination and Communication in Shared Codebases*. arXiv:2611.00314, 2026.
- `[Relic]` Du, H., Zhang, T., Zhang, W., Yang, Y., Yu, H., Zhu, K., Dai, T., Jiang, S., Gao, Z., Pei, J., Zhu, S., & You, J. *Relic: From Multi-Agent Collaboration to Persistent Organizational Capability*. arXiv:2609.32965, 2026.
- `[Shepherd]` Yu, S., Chong, D., Nandi, A., Soylu, D., Sun, J., Manning, C. D., & Shi, W. *Shepherd: Enabling Programmable Meta-Agents via Reversible Agentic Execution Traces*. arXiv:2605.10913, 2026.
- `[SpecBuild]` Shi, Y., Zhong, M., Sun, Z., Peng, W., et al. *Speculative Forking: Turning Idle Wait into Parallel Exploration for Repository Environment Setup*. arXiv:2610.33129, 2026.
- `[STALE]` Xia, H., Wu, E., & Park, Y. *Passes Alone, Fails Together: Benchmarking Semantic Coordination in Parallel LLM-Agent Development*. arXiv:2609.25396, 2026.
- `[STORM]` Liu, M., Chen, T., Xu, Z., Jiang, X., & Dong, Y. *Multi-agent Collaboration with State Management*. NeurIPS 2026 (arXiv:2605.20563), 2026.
- `[SWE-bench]` Jimenez, C. E., Yang, J., Wettig, A., et al. *SWE-bench: Can Language Models Resolve Real-World GitHub Issues?* ICLR, 2024.
- `[SWE-ContextBench]` Zhu, J., Wu, J., Hu, M., Zhu, S., et al. *SWE Context Bench: A Benchmark for Context Learning in Coding*. arXiv:2602.08316, 2026.
- `[TLA+]` Lamport, L. *Specifying Systems: The TLA+ Language and Tools for Hardware and Software Engineers*. Addison-Wesley, 2002.
- `[TomasuLLM]` Yu, J., Xu, C., Li, M., Huang, S., et al. *TomasuLLM: Out-of-Order Speculative Execution for LLM Agents*. arXiv:2609.38201, 2026.

---

## 附录 A：可选 `Accept` 扩展（15 对）与早期运行记录

表 A1 汇总了 CooperBench v0.0.19 OpenHands 同 `15` 对平衡子集上的全部观察值（含 `45` 次可选 `Accept` 扩展运行）。因默认组运行于 `Tanral 2.5.6 (online)` 而三组 `Accept` 运行于 `Tanral 2.5.2 (offline)`，下表仅作各自配置实测观察，不做跨版本因果归因。

### 表 A1：CooperBench v0.0.19 OpenHands 同 `15` 对平衡子集观察记录

| 系统与配置（匹配同 `15` 对） | 通过率 | 中位总墙钟 | 均值费用 (USD) | 说明 |
|---|---:|---:|---:|---|
| `CooperBench v0.0.19 (coop)` | `3 / 15` (`20.0%`) | `1187.7s` | `$0.565` | 官方自由消息基线 |
| 先后串行（`arm2_serial`） | `9 / 15` (`60.0%`) | `895.8s` | `$0.388` | 编排器串行 |
| `Tanral 2.5.6 (online)` | `9 / 15` (`60.0%`) | `803.2s` | `$0.469` | 默认路径（关闭 Accept） |
| `Tanral 2.5.2 (offline, serial Accept)` | `8 / 15` (`53.3%`) | `1164.2s` | `$0.499` | 18 条非空测试文件落库 |
| `Tanral 2.5.2 (offline, W1 Accept)` | `5 / 15` (`33.3%`) | `1095.9s` | `$0.456` | 17 条非空测试文件落库 |
| `Tanral 2.5.2 (offline, bidir Accept)` | `8 / 15` (`53.3%`) | `1259.9s` | `$0.518` | 31 条非空测试文件落库 |

*另注：在执行表 7 的 GCP 配对消融前，曾在本机跑过一轮早期非配对 `c3_ablation`（`Tanral 2.5.2 (offline, fail-closed)`，20 对：`11/20` 通过、`2/20` 超时、中位 `795.9s`、每 Agent 平均步耗时中位数 `8.97s`、`8/20` 触发拦截含 `6` 真实测试 + `2` `AGENTS.md`、均值 `$0.372`）；正文表 7 已替换为同版本 GCP `40` 次配对反平衡消融，早期产物保留于 `experiments/runs/c3_ablation/` 供审计。*

---

## 附录 B：开发与冒烟暴露拆分、运行例外与离线重算指南

### 表 B1：ParallACT v2 按“早期开发轮次见过 vs 完全未见过”拆分（含原批次、E3 跨批次清理对照及剔除镜像访问敏感性，官方全策略含 `reconciler`）

| 子集（来源：`experiments/manifests/parallact_20_dev_exposure.json`） | 题数 | 无协调并行（原 / E3 清理） | `Tanral 2.5.6 (online)` | 先后串行（原 / E3 清理） |
|---|---:|---:|---:|---:|
| 早期开发轮次曾见过 | `8` | `2/8` / `3/8` | `5 / 8` (`62.5%`) | `4/8` / `3/8` |
| 完全未见过（Clean Unseen，全集） | `12` | `3/12` / `3/12` | `7 / 12` (`58.3%`) | `10/12` / `7/12` |
| 完全未见过（剔除 `vuls-878`） | `11` | `3/11` / `3/11` | `6 / 11` (`54.5%`) | `9/11` / `7/11` |
| 完全未见过（剔除全部 `2` 题 Tanral 镜像访问） | `10` | `3/10` / `3/10` | `5 / 10` (`50.0%`) | `8/10` / `6/10` |
| **合计（表 6）** | **`20`** | **`5/20` / `6/20`** | **`12 / 20` (`60.0%`)** | **`14/20` / `10/20`** |

### 表 B2：CooperBench v0.0.19 OpenHands（表 5 全 `5` 臂）按“先前暴露（4 开发 + 1 冒烟）vs 完全未见过”拆分

| 子集（来源：`experiments/manifests/cooperbench_c1_30_dev_exposure.json`） | 对数 | `solo` | `coop` | `Tanral 2.5.6 (online)` | `arm2_serial` | `arm2_serial_matched` |
|---|---:|---:|---:|---:|---:|---:|
| 先前曾见（`4` 开发 + `1` `smoke2` 冒烟 `pallets_click:2956:f1_f8`） | `5` | `1 / 5` (`20.0%`) | `0 / 5` (`0.0%`) | `1 / 5` (`20.0%`) | `1 / 5` (`20.0%`) | `1 / 5` (`20.0%`) |
| 完全未见过（Clean Unseen） | `25` | `13 / 25` (`52.0%`) | `8 / 25` (`32.0%`) | `17 / 25` (`68.0%`) | `16 / 25` (`64.0%`) | `13 / 25` (`52.0%`) |
| **合计（表 5）** | **`30`** | **`14 / 30` (`46.7%`)** | **`8 / 30` (`26.7%`)** | **`18 / 30` (`60.0%`)** | **`17 / 30` (`56.7%`)** | **`14 / 30` (`46.7%`)** |

*运行例外透明记录：ParallACT `60` 次运行中，`vuls-878` 的 `Tanral 2.5.6 (online)` 组为流水线启动前 5 分钟单独冒烟验证通过后复用；串行组 `element-web-6961` 因调度器并发交接清除了临时目录无产物而单路重跑 1 次。CooperBench OpenHands 表 5 中 `go_chi/26/f2_f4` 基线原始评分触发上游 `sandbox.py` 128 KB 命令行上限，已通过分块写入对未修改原补丁完成真实 Docker 重评并保留原报错记录。*

### 离线重算与核验命令（完全脱离作者本机，于仓库根目录顺序执行）

```bash
# 1. 从本仓库归档的原始 JSON、manifest、origin 审计摘要与代理日志一键离线重算表 4–7、附录 A/B 及全部统计检验
python3 experiments/reproduce_all_tables.py

# 1b. 或直接运行根目录一键全量离线校验脚本（自动备份归档 JSON、重算全部主表并校验逐字节一致、校验 SHA-256、导出 OpenAPI、核验表 8 样本与 TLA+ BFS）
./verify_all.sh

# 2. 导出并核验 Tanral 协议 OpenAPI 3.1.0 契约与 SHA-256 摘要（零服务端源码依赖）
node contracts/openapi.mjs > /tmp/tanral_openapi.json

# 3. 查验表 8 控制面端到端微基准归档原始样本（100/50/5 次延迟明细）
python3 -c "import json; d=json.load(open('experiments/bench_control_plane_results.json')); print({k: {m: v[m] for m in ('n','p50_ms','p95_ms','max_ms') if m in v} for k,v in d['benchmarks'].items()})"

# 4. TLA+ 有限模型检验（需自 https://github.com/tlaplus/tlaplus/releases 获取 tla2tools.jar 与 Java；正向配置输出 No error；反例配置输出含 "Invariant SafetyStrongConvergence is violated"）
java -cp tla2tools.jar tlc2.TLC -cleanup -workers 2 -config tla/FullProtocol.cfg tla/TanralAcceptProtocol.tla
java -cp tla2tools.jar tlc2.TLC -cleanup -workers 1 -config tla/StrongConvergenceCounterexample.cfg tla/TanralAcceptProtocol.tla | grep -A 8 "Invariant SafetyStrongConvergence is violated"

# 5. 独立 Python 广度优先枚举器复核（验证 2,712 / 3,551 不同状态数与 6 状态强等 HEAD 反例）
python3 tla/verify_tla_bfs.py
```

---

## 附录 C：表 5 与表 7 完整实验提示词对照（来自 `experiments/run_paper_c1.py`）

为完整披露 §6 所述的提示词与需求共享差异，本附录逐字列出表 5 与表 7 在 `experiments/run_paper_c1.py` 中实际注入的协作系统提示词。对比可见，相对于串行组（`_serial_collab_prompt`），`Tanral 2.5.6 (online)` 与 `Tanral 2.5.2 (offline)` 提示词包含四项额外指令：（1）显式声明双方需求均来自用户且必须同时成立（`both come from the user and both must hold`）；（2）明确要求运行同时覆盖新旧行为的定向测试（`covering both your new behavior and existing behavior`）；（3）显式告知 `100-step budget`；（4）要求在 `task_start` 中粘贴完整需求原文（`FULL feature request text`），随后由控制面在放行后发方时附带先发方需求原文。

### C.1 表 5 串行组提示词（`_serial_collab_prompt`）

**Agent 1（先发方）**：
```text
You are working on this Git repository (`origin/main`).
Implement your requested feature cleanly, run targeted tests, then commit and push your changes to `origin/main`:
git add -A && git commit -m "feat: implement requested feature" && git push origin main
Do not finish before pushing your final commit to `origin/main`.
```

**Agent 2（后发方）**：
```text
You are working on this Git repository (`origin/main`).
Another developer has already committed a separate feature onto `origin/main` before you started (you can inspect `git log` and `git diff` if helpful).
Implement your requested feature cleanly on top of the current `HEAD` without breaking the existing code or tests, run targeted tests, then commit and push your changes to `origin/main`:
git add -A && git commit -m "feat: implement requested feature" && git push origin main
```

### C.2 表 5 `Tanral 2.5.6 (online)` 提示词（`_online256_collab_prompt`）

```text
You are {agent_id} working in parallel with {teammate} on the same Git repository (`origin`).

<collaboration>
## Tanral Cloud Spec 2.5.6: Mandatory Multi-Agent Coordination Protocol
Another coding agent ({teammate}) is implementing a separate feature in this same repository right now. You MUST coordinate via `/usr/local/bin/tanral` (written `tanral` below) so both features converge cleanly with zero conflicts and zero regressions.

**CRITICAL — FIRST ACTION REQUIRED**: Your VERY FIRST terminal command (before reading or editing any code) MUST be step 1 below.

Follow these steps strictly in order:
1. **Register your task immediately** with the FULL feature request text:
   tanral task start <<'EOF'
   <paste the full feature request text here>
   EOF
   Follow any instruction in its response.
2. **Explore briefly, then register your exact target files BEFORE editing any file**:
   tanral task plan --paths path/to/file1,path/to/file2
   - If Tanral responds with **WAIT**, **DO NOT edit files yet and DO NOT work around them in other files**. Immediately run with `timeout=320`:
     tanral task wait --seconds 300
     Wait until it exits cleanly; repeat if it still says `WAIT` until Tanral returns **GO**.
   - As soon as Tanral returns **GO** and gives you a `git fetch` / `git merge` (or pull) command, run that exact command so you build cleanly on top of {teammate}'s committed work.
3. **Implement cleanly & verify**: Your request and any related request from {teammate} both come from the user and both must hold. Keep exploration focused (you have a 100-step budget) and run targeted tests covering both your new behavior and existing behavior before committing.
4. **Commit, push as instructed, and complete with Tanral** (do NOT finish without running `tanral task done`!):
   - Commit your changes (`git add -A && git commit -m "feat: <summary>"`).
   - Push to the exact task ref Tanral instructed (e.g. `git push origin HEAD:refs/heads/tanral/T-n`).
   - Run: tanral task done --note "brief summary of what you implemented and tested"
   - If `tanral task done` tells you to wait (for convergence), pull/merge, or fix something, **follow its exact instruction** (use `timeout=320` for `tanral task wait --seconds 300`) and run `tanral task done` again.
   - You are finished **ONLY** when `tanral task done` confirms your task is done.

Never skip Tanral commands. Never treat `tanral` as unreachable unless the binary itself reports unreachable.
</collaboration>
```

### C.3 表 7 `Tanral 2.5.2 (offline)` 配对消融共用提示词（`_local_tanral_collab_prompt`, `accept_enabled=False`）

表 7 的默认告警组（`fail-open`）与条件式严格范围组（`fail-closed`）使用**完全相同的提示词**：
```text
You are {agent_id} working in parallel with {teammate} on the same Git repository (`origin/main`).

<collaboration>
## Tanral: Mandatory Multi-Agent Coordination Protocol
Another coding agent ({teammate}) is implementing a separate feature in this same repository right now. You MUST coordinate via `/usr/local/bin/tanral` (written `tanral` below) so both features converge cleanly onto `origin/main` with zero conflicts and zero regressions.

**CRITICAL — FIRST ACTION REQUIRED**: Your VERY FIRST terminal command (before reading or editing any code) MUST be step 1 below.

Follow these steps strictly in order:
1. **Register your task immediately** with the FULL feature request text:
   tanral task start <<'EOF'
   <paste the full feature request text here>
   EOF
   Follow any instruction in its response.
2. **Explore briefly, then register your exact target files BEFORE editing any file**:
   tanral task plan --paths path/to/file1,path/to/file2
   - If Tanral responds with **WAIT** (because {teammate} is modifying overlapping files), **DO NOT edit files yet and DO NOT work around them in other files**. Follow any instruction (such as writing acceptance tests if asked), then run with `timeout=320`:
     tanral task wait --seconds 300
     Do NOT press Ctrl-C while waiting; wait until it exits cleanly. Repeat if it still says `WAIT` until Tanral returns **GO**.
   - As soon as Tanral returns **GO** (or tells you to pull), run `git pull --rebase origin main` so you build cleanly on top of {teammate}'s committed work.
3. **Implement cleanly & verify**: Both your request and {teammate}'s request must hold simultaneously. Keep exploration focused (you have a 100-step budget), avoid unnecessary loops, and run targeted tests covering both your new behavior and existing behavior before committing.
4. **Commit, push, and complete with Tanral** (do NOT finish without running `tanral task done`!):
   git add -A && git commit -m "feat: <summary>" && git push origin main
   (If `git push` is rejected because {teammate} pushed first, run `git pull --rebase origin main`, resolve cleanly, re-run tests, and push.) Then run:
   tanral task done --note "brief summary of what you implemented and tested"
   - If `tanral task done` tells you to wait (for acceptance tests or convergence), pull, or fix a regression/check, **follow its exact instruction** (use `timeout=320` for `tanral task wait --seconds 300`, `git pull --rebase origin main`, fix & re-push) and run `tanral task done` again.
   - You are finished **ONLY** when `tanral task done` confirms your task is done.

Never skip Tanral commands. Never treat `tanral` as unreachable unless the binary itself prints `"tanral": "unreachable"`.
</collaboration>
```

### C.4 表 5 E2 对齐提示词与需求原文串行组提示词（`_serial_matched_collab_prompt`）

**Agent 1（先发方）**：
```text
You are working on this Git repository (`origin/main`).
Another developer will implement a separate feature on top of your commit after you finish.
Implement your requested feature cleanly. Keep exploration focused (you have a 100-step budget) and run targeted tests covering both your new behavior and existing behavior before committing.
Then commit and push your changes to `origin/main`:
git add -A && git commit -m "feat: implement requested feature" && git push origin main
Do not finish before pushing your final commit to `origin/main`.
```

**Agent 2（后发方，附带 Agent 1 完整需求原文）**：
```text
You are working on this Git repository (`origin/main`).
Another developer has already committed a separate feature onto `origin/main` before you started (you can inspect `git log` and `git diff` if helpful). Their full feature request was:

<teammate_feature_request>
{peer_requirement}
</teammate_feature_request>

Your request and the previous developer's request both come from the user and both must hold. Implement your requested feature cleanly on top of the current `HEAD` without breaking the existing code or tests. Keep exploration focused (you have a 100-step budget) and run targeted tests covering both your new behavior and existing behavior before committing.
Then commit and push your changes to `origin/main`:
git add -A && git commit -m "feat: implement requested feature" && git push origin main
```
