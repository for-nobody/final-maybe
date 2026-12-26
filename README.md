# FinalMaybe

> 这版就定了。大概。

FinalMaybe 是为 Windows 和 Linux 设计的本地文件夹快照工具。设想一下，你把 `Avatar.blend` 的长发方案保存为 V2，回到 V1 再试短发并保存为 V3。V2 和 V3 都从 V1 分出，两种方案都能找回。文件名可以一直不变。

**当前为 M0 工作区。** 这里可以检查协作规则、编译工具链和文件样本。快照引擎、CLI、桌面应用与右键菜单尚未实现。请勿用于备份或恢复真实文件。

## 从这里开始

| 需要做什么 | 入口 |
| --- | --- |
| 让 Codex 或其他 AI 接手 | 先读 [AGENTS.md](AGENTS.md)，再查[任务索引](docs/tasks/README.md) |
| 查产品原意 | [项目提案](docs/design/FinalMaybe_Proposal.md) · [最初设计笔记](docs/design/FolderSnapshot-Design-Notes.md) |
| 判断哪些要求已确定 | [工程契约](docs/design/CONTRACT.md) · [后续决定](docs/decisions/README.md) |
| 建立本地环境或并行开发 | [开发指南](docs/development/README.md) · [原 M0 双机说明](docs/development/M0-Environment.md) |
| 统计占用与清理测试输出 | [编译产物管理规范](docs/development/FinalMaybe-Build-Artifacts.md) · [清理工具](tools/cleanup.py) |
| 拆任务与验收 | [任务模板](docs/templates/TASK.md) · [产品验收矩阵](docs/testing/ACCEPTANCE.md) |

## 第一次检查

解压后进入含本文件的 `FinalMaybe` 目录。压缩包不含 Git 历史。在全新、独立的目录里可用 `git init -b main` 建立本地仓库。已有检出保留自己的 `.git`，按差异合入。

只检查文档和任务索引需要 Python 3.9+，使用标准库。编译测试需要 CMake 3.25+、Ninja 及 C17 / C++20 编译器。两项可以分开执行，均无需 Qt。

**Windows · PowerShell**

```powershell
py -3 tools/check_workspace.py
.\tools\check-windows.cmd
```

**Linux · GCC**

```bash
python3 tools/check_workspace.py
cmake --workflow --preset linux-gcc
```

根工程的 CTest 用 C++20 调用 C17 函数，逐项核对二进制样本。旧 `tools/envcheck` 保持独立，供 Unicode 路径、空目录及跨机字节检查使用。命令、结果解释和未验证范围见[开发指南](docs/development/README.md)及 [M0 记录](docs/tasks/archive/M0-Workspace.md)。

## 项目边界

产品按需、离线运行。核心与 CLI 可脱离 Qt 构建，桌面应用计划采用 Qt 6 Quick / QML。源文件、独立快照仓库与可重建的全局索引分离。请先阅读 [src 约定](src/AGENTS.md)和[测试隔离规则](tests/AGENTS.md)。

本项目采用 [MIT License](LICENSE)。
