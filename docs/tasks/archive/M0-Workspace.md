# M0 · 工作区、协作规则与工具链

**2026-12-27 · 本次范围**　交付可独立解压、构建、检查和交接的工程基础。根据用户决定使用 [MIT](../../../LICENSE)。本记录仅归档本次工作区搭建，不代表目标机验收或产品版本发布。没有代用户签署验收。

## 输入与落地

- 保存了[最初提案](../../design/FinalMaybe_Proposal.md)和[设计笔记](../../design/FolderSnapshot-Design-Notes.md)，内容与上传文件逐字节一致。记录了[当前决定](../../decisions/README.md)。
- 从原 M0 环境包保留 `tools/envcheck/` 的七个文件和独立 CI，并将原说明移至 `docs/development/M0-Environment.md`。未带入原构建目录。
- 建立[根规则](../../../AGENTS.md)、源代码和测试的目录规则、[任务入口](../README.md)、任务与 PR 模板、工程契约和 16 项产品验收场景。
- 加入独立根 CMake 构建、预设、Windows 启动脚本、工作区自检与相应 CI。当前没有首次提交、远端或产品版本。

## 本次本地验证

执行环境为 Debian 13 x86-64，GCC / G++ 14.2.0、Ninja 1.13.2、Python 3.12.16。使用本次 M0 源码和合成样本。复现方式见[开发指南](../../development/README.md)。

| 项目 | 执行与结果 |
| --- | --- |
| 根工程 | `cmake --workflow --preset linux-gcc`，CMake 4.5.1，CTest 1/1 通过。比较 7 种长度与 256 种字节值。另用 CMake 3.25.0 独立构建并复测。 |
| 独立探针 | 在 `tools/envcheck` 执行同名 GCC 工作流，CTest 3/3 通过。仅 Linux 本机样本。额外构造截断、追加、改单字节、改来源四种不符样本，验证器全部拒绝。 |
| 工作区 | `python3 tools/check_workspace.py` 已通过，核对 MIT、原文、规则入口、任务和相对链接。回归测试 7/7 通过，命令为 `python3 -B -m unittest discover -s tests/workspace -v`。 |

另将源码包解压到包含中文和空格的新路径，以 CMake 3.25.0 从头运行两套 GCC 工作流。在独立的临时 Git 仓库启用 `core.autocrlf=true` 后入索引并重新检出，逐个文件比对字节，确认原文与两个 Windows 脚本的换行保持不变。再用 CMake 4.5.1 构建复测，结果一致。此项在 Linux 执行。

## 遗留与交接

尚无 Windows 11 / MSVC、Ubuntu 26.04 目标机、Linux Clang、真实 SSH / SCP 双向联测或托管 CI 结果。后续在可用平台按指南复测，记录实际系统、文件系统、工具链、源码标识和命令。不可用时保留未测标记。

[产品验收](../../testing/ACCEPTANCE.md)尚未开始。后续产品工作可在[任务索引](../README.md)查找 M1。
