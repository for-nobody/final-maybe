# 开发与验证

从含 `AGENTS.md` 的仓库根目录运行以下命令。首次接手先看[任务索引](../tasks/README.md)，核对 `git status --short --branch` 和 `git rev-parse --verify HEAD`。首次部署或复用 Ubuntu 检出见 [Ubuntu 指南](Ubuntu.md)。需要并行开发时，先按[双端协作指南](Codex-Collaboration.md)确定共同提交、独立副本和写入人。

## 一、工作区自检

Python 3.9+，只用标准库。在 Windows 上可将 `python3` 换为 `py -3` 或已核实版本的 `python`。

```bash
python3 -B tools/check_workspace.py
python3 -B -m unittest discover -s tests/workspace -v
```

第一条命令只读检查关键入口文件、MIT 正文、两份原始文档的 SHA-256、任务登记与目录对应、项目文档中的行内相对链接及大小写。链接检查跳过外部网址、代码块与章节锚点。在 Git 检出中还会遍历完整索引，检查项目 `.gitignore` 已排除却被跟踪的文件、既有禁入项和跨平台名称冲突。解包源码缺少索引时仍执行文档检查，留意缺项提示。交接前先按[协作指南](Codex-Collaboration.md)预检拟合入的完整路径集合。脚本不会替你判断业务逻辑、隐私或任务是否验收。

源码路径按 UTF-8 读取，各级保留原始拼写，用 Unicode NFC 规范化后再做 `casefold()` 比较。拒绝文件重名、同一目录的不同拼写、文件与目录冲突，以及 Windows 保留设备名、非法字符、控制字符、尾点与尾空格。允许中文、空格、emoji 和合法混合大小写。这是项目源码的保守约定，可能拒绝特定系统上可共存的名称，也不能模拟所有文件系统的大小写表、短文件名或路径长度限制。它不规定未来产品如何处理用户文件名。

第二条命令在临时目录中构造工作区、SSH 替身和清理工具的回归案例。缺 Git 或系统不支持某类链接时，记录跳过的用例与原因。修改任务布局、校验脚本或原始文档引用后重跑。原文校验失败时核对文件和换行，保留原文与新修改，勿为通过而重算基准。

## 二、根工程

需要 CMake 3.25+、Ninja 与支持 C17 / C++20 的编译器。当前无 Qt、数据库或网络依赖。预设执行配置、构建和 CTest，任一步失败都应查看首个错误。

| 环境 | 从根目录执行 | 说明 |
| --- | --- | --- |
| Windows x64 · MSVC | `.\tools\check-windows.cmd` | 使用已有 x64 开发环境，或经 vswhere 加载。需要 C++ 桌面工具与 Windows SDK。 |
| Windows x64 开发终端 | `cmake --workflow --preset win-msvc` | 已能定位 cl、cmake 和 ninja 时直接运行。 |
| Linux · GCC | `cmake --workflow --preset linux-gcc` | 使用 gcc 和 g++。 |
| Linux · Clang | `cmake --workflow --preset linux-clang` | 使用 clang 和 clang++，需配套 C++20 标准库。 |

三套预设均在 `out/build/<预设名>/` 中独立构建 Release。`toolchain.c17_cpp20` 逐一比较 C17 函数和 C++20 标准库对二进制前缀中每种字节的计数，预期 1/1。验证增量构建时保持源码和工具链不变，重跑原工作流并核对 Ninja 输出。只重跑测试可用 `ctest --preset linux-gcc` 等。当前没有产品可执行文件。

## 三、独立 M0 环境探针

此工具保留自己的入口、预设与输出目录。它会在当前执行目录内创建样本，务必经下表的预设在构建目录内运行。不要从用户目录直接执行探针的写入模式。

| 环境 | 命令 | 本机 `local.bin` |
| --- | --- | --- |
| Windows · MSVC | `.\tools\envcheck\check-windows.cmd` | `win-msvc`，279 字节 |
| Linux · GCC | `(cd tools/envcheck && cmake --workflow --preset linux-gcc)` | `linux-gcc`，277 字节 |

三项 CTest 检查 Unicode 和空格路径、空目录与空文件、样本生成及本机字节回读，预期 3/3。仅在本次成功后从 `tools/envcheck/out/<预设名>/` 取样。独立核对时用 Python 逐字节比较 `b"FinalMaybe M0/" + origin + b"\r\n" + bytes(range(256))`，其中 `origin` 为 `b"Windows"` 或 `b"Linux"`。

双向验证需 Windows 和 Ubuntu 均能原生构建，有 OpenSSH 客户端与 SCP，且 SSH 别名和主机密钥已经核实。仅在获准后从 Windows 候选副本运行 `python -B tools/envcheck/check_pair.py <已确认别名>`，将占位符替换为受信别名。脚本没有默认主机，省略别名时会在连接前退出。脚本在临时目录独立构建探针，传输探针源码和合成样本，双向调用接收端原生程序校验。记录共享源码摘要、两个方向的字节数、退出码和临时目录收尾。SSH 和 SCP 都要求严格主机核验并关闭转发。若超时、失联或无法确认写入已结束，脚本会保留现场。按运行号核对客机家目录下的专属目录和 Windows 临时目录前缀，先查进程退出和目录归属，再按授权处理。不要直接重发任务。确认退出后的清理若失败，保留主任务首错及清理结果，整轮仍判失败。

脚本不部署仓库，也不调用 Codex。同一候选树测试、真实样本互传、产品跨机导入恢复需分别验证。[旧 M0 指南](M0-Environment.md)保留原独立包的历史示例，安装命令、示例地址和旧路径不作为现行部署指令。

## 四、构建产物与测试空间

按[产物规范](FinalMaybe-Build-Artifacts.md)执行 `python3 -B tools/cleanup.py status` 统计占用。成功后只读预览相应构建，示例为 `python3 -B tools/cleanup.py preview build:linux-gcc envcheck:linux-gcc`。Clang 仅预览 `build:linux-clang`，Windows 使用 `build:win-msvc envcheck:win-msvc`。临时大样本先估算空间，再用 `new` 分配。清理前核对归属和授权，预览确认码只校验清单。

## 五、协作与交接

- 私人报告、交接补丁、任务包与本机配置放在已忽略的 `.local/`，凭据保留在工程外。提交前检查 `git status --short --untracked-files=all`、`git diff --cached` 和 `git ls-files -ci --exclude-per-directory=.gitignore`。忽略规则无法移除已经跟踪的内容。
- 本机交接前执行 `git diff --check`、`git diff --cached --check` 和 `git status --short --untracked-files=all`，单独检查新增文件。跨端交接还需核对双方候选树和补丁摘要，按[交接模板](../templates/HANDOFF.md)回报。
- [工作区 CI](../../.github/workflows/workspace.yml)响应手动运行、拉取请求和推送到 `main`。两端均运行 Python 检查，Linux 使用 GCC 和 Clang，Windows 使用 MSVC。原生构建成功后只预览对应根构建目录。
- [探针 CI](../../.github/workflows/finalmaybe-env.yml)可手动运行。拉取请求和 `main` 推送仅在改动 `tools/envcheck/**` 或该工作流自身时触发。两个原生作业各上传一个 `local.bin`，保留两天。第三个作业按运行号和尝试次数取回两个样本，独立逐字节比较。重跑时选择**全部作业**，避免缺少本次附件。
- 普通推送到验证分支不会自动运行这两套工作流。获准后手动指定仓库、工作流文件和分支，按完整提交、事件、运行号与尝试次数检查每个必要步骤和跳过项。两者均未配置自动发布。
- 将命令、脱敏结果、失败与跳过原因写入任务卡。必要证据按 `out/evidence/<任务编号>/` 留存。托管 CI 和桌面交互各自按实测记录。
