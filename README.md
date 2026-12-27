# FinalMaybe

> 这版就定了。大概。

FinalMaybe 是为 Windows 和 Linux 设计的本地文件夹快照工具。设想一下，你把 `Avatar.blend` 的长发方案保存为 V2，回到 V1 再试短发并保存为 V3。V2 和 V3 都从 V1 分出，两种方案都能找回。文件名可以一直不变。

**[M0C](docs/tasks/archive/M0C4-Workspace-Integration.md) 已验收归档。** [Windows 与 Ubuntu 双端协作](docs/development/Codex-Collaboration.md)已完成一次 C++ 演练。仓库现可检查跨平台路径、预览已登记的构建产物，并通过 [GitHub Actions](docs/development/README.md) 验证工具链与合成样本。

[M1](docs/tasks/M1-Snapshot-Roundtrip.md) 仍为草案，快照引擎、产品 CLI、桌面应用与右键菜单尚未实现。请勿用于备份或恢复真实文件。

## 取得源码

已有检出请直接进入仓库根，运行 `git status --short --branch` 和 `git rev-parse --verify HEAD`，核对工作区与任务起点。首次获取可在可写的父目录中执行以下命令，目标目录名须未被占用。

```bash
git clone https://github.com/for-nobody/final-maybe.git FinalMaybe
cd FinalMaybe
```

受托部署 Ubuntu 或复用已有目录时，按 [Ubuntu 指南](docs/development/Ubuntu.md)核对路径、归属和共同提交。

## 第一次检查

文档自检需要 Python 3.9+ 标准库。编译测试需要 CMake 3.25+、Ninja 及支持 C17 / C++20 的编译器。两项可分开执行，均无需 Qt。

**Windows x64 · PowerShell 与 MSVC**　若 `py -3` 找不到解释器，确认 `python --version` 后可改用 `python`。

```powershell
py -3 -B tools/check_workspace.py
.\tools\check-windows.cmd
```

**Ubuntu x86-64 · GCC**

```bash
python3 -B tools/check_workspace.py
cmake --workflow --preset linux-gcc
```

自检应输出 `PASS`，另查 `SKIP`。根工程用 C++20 调用 C17 函数，预期 CTest 通过 1 项。工作区回归、独立探针和跨机样本检查见[开发指南](docs/development/README.md)。

## 继续阅读

| 需要做什么 | 入口 |
| --- | --- |
| 接手工作、查实际进度 | [AGENTS.md](AGENTS.md) · [任务索引](docs/tasks/README.md) · [双端协作](docs/development/Codex-Collaboration.md) |
| 查产品原意与现行要求 | [项目提案](docs/design/FinalMaybe_Proposal.md) · [设计笔记](docs/design/FolderSnapshot-Design-Notes.md) · [工程契约](docs/design/CONTRACT.md) · [决策记录](docs/decisions/README.md) |
| 找文档、工具和测试 | [目录指南](docs/README.md) · [工具索引](tools/README.md) · [产物管理规范](docs/development/FinalMaybe-Build-Artifacts.md) · [产品验收矩阵](docs/testing/ACCEPTANCE.md) |

产品目标为按需、离线运行。核心与 CLI 应可脱离 Qt 构建，桌面应用计划采用 Qt 6 Quick / QML。源文件、独立快照仓库与可重建的全局索引分离。请先阅读 [src 约定](src/AGENTS.md)和[测试隔离规则](tests/AGENTS.md)。

本项目采用 [MIT License](LICENSE)。
