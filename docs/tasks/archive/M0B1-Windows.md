# M0B1 · Windows 环境与工程入口

> 2026-12-27 用户验收通过并授权归档。下文保留实施时的分工与验证记录，最终交接见文末。现行状态见[任务索引](../README.md)。

## 目标与边界

由 Windows 本地主会话 W 执行。对照[总卡](M0B-Coordination.md)先确立共同起点，再把文档、任务目录、自检和回归用例一起迁移。已存在首次提交和远端，保留已有历史及本地修改。无需重建 Git 仓库。本轮不写 U 专属的 Ubuntu 指南。

## 核对工作区，再并行

1. 阅读[根规则](../../../AGENTS.md)、原[任务索引](../README.md)、[开发指南](../../development/README.md)及适用的目录规则。记录真实系统、目录、分支、`git status --short --branch`、`git rev-parse --verify HEAD` 和未跟踪项。私下核对 origin 的所有获取与推送目标，报告时去掉凭据、账户及本机路径。
2. 确认仓库为 `for-nobody/final-maybe`。以真实完整 HEAD 为本轮 B，先与总卡的源包标识比对。若已前进，核实差异、任务号冲突和远端可取性，卡片仍适用才采用新 B。若有本地改动，保留它们，用独立干净副本确定范围，禁止混入他人成果。若无法一致，只做不依赖 B 的项目并报告。
3. 核对既有卡片编号与本轮文件，遇到同名或已有旧轮次时先查差异，避免重复登记或覆盖。Windows 真实检出必须在当前可写范围内。完整实施可在已忽略的 `.local/` 下新分配本轮目录验证写入，不覆盖已有文件。不要把切换目录当成授权。实际写入受限时记录原因，继续独立检查。
4. W 从自己的命令环境按需申请 SSH 操作，使用既有别名、批处理、严格主机校验、禁用代理转发和其他转发。执行 [Ubuntu 卡](M0B2-Ubuntu.md) 的部署和检查。Linux 独立开发任务与本地工作可并行，W 直接回收执行结果，禁止同时启动另一套长期接单流程。
5. 在原始 B 或清楚标识的独立副本先做基线检查。卡片放入仓库前记录原结果，防止新卡尚未登记造成假失败。

## Windows 原生检查

用同一执行环境检查 Windows 版本与架构、实际文件系统、剩余空间、Git、Python 3.9+、OpenSSH 客户端和 SCP。记录实际 MSVC x64、Windows SDK、CMake 3.25+ 与 Ninja 版本。普通 PowerShell 找不到 cl 时先使用已有开发环境或项目脚本。Codex 桌面会话和可选的命令行可执行文件分别记录。没有 Qt 不影响 M0。

在仓库根按项执行，逐条记录退出码。`py` 缺失或找不到解释器时可用经确认的 Python 3。构建成功后才预览相应目录，失败后不能使用旧样本抵充。

```powershell
py -3 -B tools/check_workspace.py
py -3 -B -m unittest discover -s tests/workspace -v
.\tools\check-windows.cmd
.\tools\envcheck\check-windows.cmd
py -3 -B tools/cleanup.py preview build:win-msvc envcheck:win-msvc
py -3 -B tools/cleanup.py status
git diff --check
git diff --cached --check
```

## 文件分工与实施

以下改动先统一在 W 从 B 建立的独立整合副本内进行，参见[集成卡](M0B3-Integration.md)。文档子代理与 W 先约定迁移后的文件名、链接与本次分工。W 在整合副本把四张卡直接放在 `docs/tasks/` 并登记，原索引按差异更新。

| 写入者 | 独占范围 | 应交付的内容 |
| --- | --- | --- |
| W | 根 `AGENTS.md`、`docs/tasks/`、`docs/decisions/README.md` | 登记四张卡、迁移 M1、修正索引和路径、写明用户决定及实际证据 |
| W 的工程检查子代理 | `tools/check_workspace.py`、`tests/workspace/test_check_workspace.py` | 同步目录规则和反例，保留原文、MIT、Git 及链接检查 |
| W 的文档子代理 | 根 README、`docs/README.md`、`docs/development/README.md`、`docs/development/Codex-Collaboration.md`、`docs/templates/`、PR 模板 | 入口、目录职责、协作协议及可复用交接模板 |
| W 复核，必要时明确转派 | `docs/AGENTS.md`、`tools/AGENTS.md`、`tools/README.md`、旧 M0 环境说明 | 补齐本目录实际需要的约束和工具索引。指出旧示例的适用范围与现行入口 |

子代理拿到范围后可并行。主会话先约定新文件名与接口，只有一方能写同一个文件。子代理仅跑独立小测试，主会话负责公共构建、最终全测和更新登记。无人可派时按同样边界串行。

### 任务目录迁移

- `docs/tasks/` 直接放 `README.md`、四张 M0B 卡和 M1。草案、就绪、进行中、阻塞、待验收都在这一层。保留四列索引和唯一 ID。交接摘要必须指出下一条可执行动作。
- 将 `drafts/M1-Snapshot-Roundtrip.md` 移到本层，保持草案，修正卡内相对路径和所有入口。移除空的旧层级前检查有无未跟踪内容。M0、M0A 留在 `archive/`。
- 已完成并归档或明确允许直接归档的卡才进入 `archive/`，索引统一写「已归档」。直接归档记录授权依据、原因、验证缺口、保留证据和后续负责人。不能因为受阻自动归档。迁移时改卡内、卡外相对链接和索引，归档前统计空间。
- 在自检中更新 `LOCATIONS` 和相应入口检查。用明确预期编写测试，不能仅遍历被测映射。覆盖六种状态和对应位置、旧 drafts、错放 archive、嵌套目录、正常及直接归档链接、重复编号、漏登、缺卡、大小写错误。失败用例在临时目录构造。确认原有 CI 会执行新增回归。

### 文档与目录

- README 面向新开发者和已检出仓库，给出正确远端、当前能力、两端最短验证入口和 M0B 状态。历史 D002 保留，在决策记录追加本轮已确定事项。区分用户决定和可调工程默认值。
- `docs/README.md` 用一张表说明设计、决策、开发、任务、测试、模板、工具、证据和发布物分别放哪里。保留已有 `src/AGENTS.md` 和 `tests/AGENTS.md` 的职责划分。未来 core、platform、cli、desktop、shell 在出现实际内容时建目录。避免无用占位和重复规则。
- 开发指南链接到 U 的 `docs/development/Ubuntu.md` 和协作指南。U 文件尚未集成期间单列临时缺链，最终必须消除。旧说明中的安装、示例地址和旧路径需明显标为历史示例。
- 长期协作指南按 [D004](../../decisions/README.md) 采用 Windows 单入口，按实测记录独立远端任务和可选子代理。按总卡固化分工、启动、文件接管、超时、恢复、补丁验真和证据等级。补充一个真实开发示例，展示共同头文件归属、两端分别开发平台实现和交叉复核。新增 `docs/templates/HANDOFF.md`，与任务模板、PR 模板对齐。公开文件只用 `$HOME/GithubProjects/FinalMaybe` 和占位别名。首次接手能从根规则找到所有入口。

## 交付检查

- [x] 记录 W 的真实身份、原始 B 检查、SSH 与文件传输能力、启用的子代理及裁决。
- [x] 对照文件所有权审阅改动和新增文件。原文、协议、历史、未分配文件及本地配置都保持原状。
- [x] 自检能拒绝旧布局和错误归档。正式全量检测和跨端对照交给 [M0B3](M0B3-Integration.md)。

W 追加实际命令、结果、失败证据、空间和下一步。命令行 SSH、远端模型和实际交付逐项判断，不能只看总退出码。

### 范围补充 · 2026-12-27

用户在基线检查后授权将 `tools/_cleanup_build.py` 和 `tests/workspace/test_cleanup_build.py` 纳入本轮。仅针对两个 `win-msvc` 预设实测的缓存盘符大小写和 CMake 4.3.1-msvc1 元数据布局补充识别与回归。识别逻辑由预览与清理共用，要求拒绝错路径、异常后缀、混杂版本及额外文件。仅对实际构建执行统计与预览，不执行清理。

### 2026-12-27 · 原始 B 与开发副本

- Windows 11 26H2（26300.10251）x64，NTFS，可用约 399 GiB。桌面主会话在正式 Git 根，已忽略目录独占新建和写入成功。核对 `git status --short --branch --untracked-files=all`、`git rev-parse --verify HEAD` 和 origin 的全部获取、推送目标，`main` 干净，B 与[总卡](M0B-Coordination.md)一致。Git 2.56.1.windows.1，OpenSSH 客户端 9.5p2，SCP 可用。可选本机 Codex CLI 报 0.180.0-alpha.5.1，默认沙箱下临时别名目录访问被拒，不用其调度 Ubuntu。
- `py -3` 未找到解释器，改用已核实的 `python -B`（3.12.10）。按上列命令执行，原版自检、Git 两项空白检查与统计均为 0。默认沙箱回归 27 项跳过 3 项，MSVC 两个脚本初次配置均报 C1902（退出 1），独立副本的 Git 子进程也曾被拒。核对目标后按次获准使用本机环境，副本从 B 新建。回归 27 项中 25 通过，两项符号链接用例因缺创建权限跳过，硬链接用例通过。
- 经项目脚本加载 MSVC x64 19.52.37029、SDK 10.0.26100.0、CMake 4.3.1-msvc1、Ninja 1.13.2。根与探针初建和无改动重建均为 0，CTest 分别 1/1、3/3，重建显示无编译项。Python 独立比对 279 字节一致。原版 `preview build:win-msvc envcheck:win-msvc` 返回 1。两个缓存仅在 `CMAKE_CACHEFILE_DIR` 使用小写盘符，元数据目录带 `-msvc1`，数字版本为 4.3.1。
- 工程检查子代理在原实现加回归后复现两处预期错误。采用其精确匹配和独占清单方案，拒绝对整条路径忽略大小写或合并多版本目录。专项构建识别 9/9，自检 12/12。现有 [CI](../../../.github/workflows/workspace.yml) 在 Windows 和 Ubuntu 均通过 unittest 发现这两组用例。文档子代理独立检查 63 条链接，7 条待 W 与 U 交付后复查，未据此宣告整体验收。

### 2026-12-27 · C3 与落地

W 的文档、自检、构建识别和 Ubuntu 入口经独立审查。两位原作者按 C1 意见补齐命令与测试，专项构建识别 10/10。未执笔复核者核对三份修订，确认两项意见均关闭。已通过全量工作区链接校验，包括此前依赖 U 的入口。原文、许可证、历史归档和未分配路径未变。C3 的 Windows 自检和回归返回 0，36 项中通过 34 项，符号链接和父目录链接两项因 WinError 1314 跳过。MSVC 根工程、探针及重建、两处真实构建的只读预览均通过。SSH 与 SCP 已用于实际交付及双向样本。空间和收尾见 [M0B3](M0B3-Integration.md)。若要补齐两项跳过用例，可在已有符号链接权限的 Windows 环境重跑，不为此改变主机设置。

### 2026-12-27 · 验收与归档

用户验收通过。Windows 归档前自检通过，任务布局改为四张 M0B 卡归档，M1 草案继续放在任务目录顶层。两项依赖创建符号链接权限的 Windows 用例仍需具备相应权限的环境。基础工具链和工程入口的验收范围不含产品行为。

归档后运行 `python -B tools/check_workspace.py`、`python -B -m unittest discover -s tests/workspace -v` 及本卡的两个 Windows 脚本。自检通过，36 项回归中 34 项通过、2 项因符号链接权限跳过。MSVC 主工程 1/1、探针 3/3，重建无编译项。两处只读预览通过。复测后正式检出两类构建共 63 个文件、1,986,404 字节。
