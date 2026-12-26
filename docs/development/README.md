# 开发与验证

从含 `AGENTS.md` 的仓库根目录运行以下命令。首次接手先看[任务索引](../tasks/README.md)，核对 `git status --short --branch` 和 `git rev-parse --verify HEAD`。空仓库尚无 HEAD，单独解压也能运行检查。

## 一、工作区自检

Python 3.9+，只用标准库。在 Windows 上可将 `python3` 换为 `py -3`。

```bash
python3 tools/check_workspace.py
python3 -B -m unittest discover -s tests/workspace -v
```

第一条命令只读检查关键入口文件、MIT 正文、两份原始文档的 SHA-256、任务登记与目录对应、项目文档中的行内相对链接及大小写。链接检查跳过外部网址、代码块与章节锚点。Git 可用且根目录含 `.git` 时，另查索引中误收的构建目录及部分本机文件。出现 `SKIP` 时查看具体缺项。脚本不会替你判断业务逻辑、隐私或任务是否验收。

第二条命令在临时目录中构造错误案例，验证自检能发现问题。缺 Git 时仅跳过索引相关测试。修改任务状态、校验脚本或原始文档引用后重跑。原文校验失败时核对文件和换行，保留原文与新修改，勿为通过而重算基准。

## 二、根工程

需要 CMake 3.25+、Ninja 与支持 C17 / C++20 的编译器。当前无 Qt、数据库或网络依赖。预设执行配置、构建和 CTest，任一步失败都应查看首个错误。

| 环境 | 从根目录执行 | 说明 |
| --- | --- | --- |
| Windows x64 · MSVC | `.\tools\check-windows.cmd` | 使用已有 x64 开发环境，或经 vswhere 加载。需要 C++ 桌面工具与 Windows SDK。 |
| Windows x64 开发终端 | `cmake --workflow --preset win-msvc` | 已能定位 cl、cmake 和 ninja 时直接运行。 |
| Linux · GCC | `cmake --workflow --preset linux-gcc` | 使用 gcc 和 g++。 |
| Linux · Clang | `cmake --workflow --preset linux-clang` | 使用 clang 和 clang++，需配套 C++20 标准库。 |

三套预设均在 `out/build/<预设名>/` 中独立构建 Release。使用 `ctest --preset linux-gcc` 等单独重跑测试。`toolchain.c17_cpp20` 逐一比较 C17 函数和 C++20 标准库对二进制前缀中每种字节的计数。当前没有产品可执行文件。

## 三、独立 M0 环境探针

此工具保留自己的入口、预设与输出目录。它会在当前执行目录内创建样本，务必经下表的预设在构建目录内运行。不要从用户目录直接执行探针的写入模式。

| 环境 | 命令 |
| --- | --- |
| Windows | `.\tools\envcheck\check-windows.cmd` |
| Linux · GCC | `(cd tools/envcheck && cmake --workflow --preset linux-gcc)` |

三项 CTest 检查 Unicode 和空格路径、空目录与空文件、样本生成及本机字节回读。结果在 `tools/envcheck/out/<预设名>/`。远程开发、SSH 和双端脚本的原始说明保存在[旧 M0 指南](M0-Environment.md)。旧指南内容描述当时的独立检查包。其中“本包根目录”对应今天的 Git 工作区根目录，安装示例和远程连接按实际任务选用。

仅在已获准访问对应开发机时使用 `check_pair.py`。该脚本只传输探针源码和合成样本。它不传输完整工程。单端运行、两端分别运行、实机互传与产品的跨机导入恢复是四种不同证据。

## 四、构建产物与测试空间

先看[编译产物与测试数据管理规范](FinalMaybe-Build-Artifacts.md)。运行 `python3 tools/cleanup.py` 只统计占用。临时运行先用 `new` 分配，清理采用 `preview` 和带确认码的 `apply`。旧探针输出由同一工具单独识别。CI 工作区测试在隔离副本中验证清理工具。原生构建成功后，CI 只预览对应的根构建目录。

## 五、协作与交接

- 两端独立检出。先确认起点与公用接口，再划分写入目录。共享头文件、根构建文件和任务表由指定整合者修改。交接列出基准提交或源码标识、改动文件、验证命令、失败与下一步。
- 真正对照时在两端记录最终提交和工作区差异。未提交的文件不会自动出现在另一台机器。没有共同提交时可用同一份源码包及其校验值标识输入。不要共享 `.git`、构建目录、套接字或可写数据仓库。
- [工作区 CI](../../.github/workflows/workspace.yml)可手动或通过拉取请求触发。两端均运行 Python 检查。原生构建在 Linux 使用 GCC 和 Clang，在 Windows 使用 MSVC。[旧环境 CI](../../.github/workflows/finalmaybe-env.yml)独立处理探针与样本。两者均未配置自动发布。托管运行依赖目标仓库的 Actions 和相应运行器。
- 实测结果写入任务卡。原始日志可放 `out/evidence/<任务编号>/`，仅将可复现命令、必要的脱敏摘要和经核对的证据写入版本库。CI 或 SSH 通过不能代替 Windows 11 资源管理器和 Ubuntu 桌面交互验收。
