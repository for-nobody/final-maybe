# 工具索引

从工程根目录运行。命令中的 `python3` 在 Windows 可替换为 `py -3` 或已验证的 `python`。完整步骤见[开发指南](../docs/development/README.md)。

| 入口 | 用途 | 写入边界 |
| --- | --- | --- |
| [check_workspace.py](check_workspace.py) | `python3 -B tools/check_workspace.py` 核对入口、MIT、原文、任务卡、链接与 Git 索引。接收前用 `--paths0` 校验合并后的 UTF-8 路径清单，见[协作指南](../docs/development/Codex-Collaboration.md) | 只读。留意跳过项 |
| [check-windows.cmd](check-windows.cmd) | 加载已有 MSVC x64 环境，运行根工程预设 | `out/build/win-msvc/` |
| [envcheck](envcheck/CMakePresets.json) | [Windows 脚本](envcheck/check-windows.cmd)或在 `tools/envcheck/` 运行 `cmake --workflow --preset linux-gcc` | `tools/envcheck/out/<预设>/` |
| [check_pair.py](envcheck/check_pair.py) | 经授权后从 Windows 运行 `python -B tools/envcheck/check_pair.py <已确认别名>`，实测 SSH、SCP 与两端原生探针 | 在两端临时目录构建、交换并核验样本，确认退出与归属后收尾。状态不明时按运行号定位保留的目录，先核对进程 |
| [cleanup.py](cleanup.py) | `python3 -B tools/cleanup.py status` 统计，`preview` 只读核对指定目标 | `new` 创建独占临时运行，`apply` 须另按[产物规范](../docs/development/FinalMaybe-Build-Artifacts.md)核对授权与确认码 |

清理工具的[文件系统保护](_cleanup_fs.py)与[构建识别](_cleanup_build.py)只供内部调用。新增目标、平台源或 CTest 时按[产物登记规则](../docs/development/FinalMaybe-Build-Artifacts.md)同步维护声明和正反例。回归入口为 `python3 -B -m unittest discover -s tests/workspace -v`。探针只证明合成样本的结果，产品行为另看[验收矩阵](../docs/testing/ACCEPTANCE.md)。
