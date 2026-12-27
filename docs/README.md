# 文档与目录指南

从[项目首页](../README.md)进入。接手工作前先读[根规则](../AGENTS.md)、[任务索引](tasks/README.md)和当前任务卡的最后一条交接。修改文档时遵守[本目录规则](AGENTS.md)。下表路径相对仓库根。

| 内容 | 放在哪里 | 用途 |
| --- | --- | --- |
| 设计 | `docs/design/` | 保留[提案](design/FinalMaybe_Proposal.md)和[设计笔记](design/FolderSnapshot-Design-Notes.md)原始字节，在[工程契约](design/CONTRACT.md)查现行边界与待定项。 |
| 决策 | [docs/decisions/README.md](decisions/README.md) | 追加决定、来源、日期及受影响的旧条目，区分用户决定和工程默认值。 |
| 开发 | [docs/development/](development/README.md) | 维护构建、[Ubuntu 部署](development/Ubuntu.md)、[双端协作](development/Codex-Collaboration.md)和[产物管理](development/FinalMaybe-Build-Artifacts.md)的可复现步骤。 |
| 任务 | [docs/tasks/](tasks/README.md) | 当前卡与草案放在本层。索引统一登记状态与下一步，已归档卡放 `archive/`。 |
| 测试 | [docs/testing/ACCEPTANCE.md](testing/ACCEPTANCE.md) 与 [tests/](../tests/AGENTS.md) | 前者定义产品场景与观察标准，后者放可执行测试及隔离规则。工具链和工作区回归分别在 `tests/toolchain/`、`tests/workspace/`。 |
| 模板 | `docs/templates/` 与 `.github/` | 使用[任务卡](templates/TASK.md)、[交接单](templates/HANDOFF.md)和 [PR 模板](../.github/pull_request_template.md)记录范围、复核与实测结果。 |
| 工具 | [tools/](../tools/README.md) | 工作区自检、预设入口、占用统计与选择性清理。独立 M0 探针在 `tools/envcheck/`。 |
| 证据 | `out/evidence/<任务编号>/` | 本机留存必要的脱敏证据，任务卡只写可复现摘要。独立检出和交付补丁另放两端各自的 `.local/<RUN>/`。 |
| 发布物 | `out/release/<版本>/<平台>/` | 按获准发行的版本和平台保留包与配套符号。证据和发布目录均只统计，排除在版本控制之外。 |

产品代码按 [src 约定](../src/AGENTS.md)组织。`core`、`platform`、`cli`、`desktop`、`shell` 各目录随首批实际实现建立。
