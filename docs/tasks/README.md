# 任务索引

本表是任务状态的唯一登记处。开始时先看用户指定的编号和卡片末尾的交接。只有草案或归档时，没有自动续做的任务。用户直接交办的工作可以即时登记并开始。

| 编号 | 状态 | 任务卡 | 交接 |
| --- | --- | --- | --- |
| M0 | 已归档 | [工作区、协作规则与工具链](archive/M0-Workspace.md) | 归档时仅完成本地检查。目标机和互传结果见 M0B3。 |
| M0A | 已归档 | [编译产物与选择性清理](archive/M0A-Build-Artifacts.md) | 已纳入 M0。归档时实测 Linux GCC，后续原生结果见 M0B3。 |
| M0B | 已归档 | [Windows 单会话调度与 Ubuntu 独立开发](archive/M0B-Coordination.md) | 用户验收通过。双端协作模式见 D004，后续任务另行授权。 |
| M0B1 | 已归档 | [Windows 环境与工程入口](archive/M0B1-Windows.md) | 工程入口及 MSVC 预览修复通过。两项符号链接用例受权限限制。 |
| M0B2 | 已归档 | [Ubuntu 部署、原生验证与独立开发](archive/M0B2-Ubuntu.md) | Ubuntu 部署、指南及独立复核通过。后续按当轮共同提交核对检出。 |
| M0B3 | 已归档 | [交叉复核与同一版本联测](archive/M0B3-Integration.md) | C3 同树验证和双向样本通过。托管 CI、产品恢复和桌面交互未测。 |
| M0C1 | 已归档 | [GitHub Actions 与独立验证分支](archive/M0C1-GitHub-Actions.md) | 用户验收通过。两套工作流已在验证分支实测，保留分支供追溯。 |
| M0C2 | 已归档 | [可扩展的构建产物登记与清理保护](archive/M0C2-Build-Inventory.md) | 用户验收通过。五种原生构建组合及未登记产物的拒绝测试通过。 |
| M0C3 | 已归档 | [共享接口与双端 C++ 协作演练](archive/M0C3-Dual-Platform-Exercise.md) | 用户验收通过。E2 已双端复现，临时工程仅在本地留存。 |
| M0C4 | 已归档 | [跨平台路径、SSH 异常处理与全轮验收](archive/M0C4-Workspace-Integration.md) | 用户已验收交接版 H。路径检查、SSH 异常处理与双端联测通过。 |
| M1 | 草案 | [无 Qt 的最小快照与分叉验证](M1-Snapshot-Roundtrip.md) | 尚未启动。获准后按提案 §9 确定隔离数据和验证顺序。 |

## 如何新增、接手和收尾

1. 从[任务模板](../templates/TASK.md)建卡。使用唯一编号，如 `M1`、`M1A`、`M1A1`。文件名以编号和短横线开头，第一行采用 `# M1A · 任务名称`，保留正文。按表中四列登记，使用大小写一致的相对链接。
2. 「草案」「就绪」「进行中」「阻塞」「待验收」均直接放在本目录。获准启动时更新索引，无需移动文件。交接指出下一步、负责人、阻塞原因和最后可靠证据。每个文件同一时段只有一个写入者。跨端用[交接模板](../templates/HANDOFF.md)核对基线、改动、实际测试版本和未覆盖项。
3. 仅已完成且进入归档流程或明确获准直接归档的任务移到 `archive/`，索引统一写「已归档」。受阻不得自动归档。直接归档须记录授权依据、原因、验证缺口、保留证据和后续负责人。归档不代表用户已验收。
4. 移动前按[产物规范](../development/FinalMaybe-Build-Artifacts.md)统计空间，核对新旧路径与未跟踪项。同步修正索引、卡内相对链接和其他入口。从根目录执行 `python3 -B tools/check_workspace.py` 和 `python3 -B -m unittest discover -s tests/workspace -v`。
