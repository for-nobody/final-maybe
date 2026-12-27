# FinalMaybe · M0 双平台开发环境（历史示例）

> 本文保留独立检查包时期的说明。以下安装步骤、示例地址、旧目录、双桌面会话及“待验证”清单仅供追溯，不授予安装、改配置或连接权限。现行入口为[开发指南](README.md)、[Ubuntu 部署](Ubuntu.md)和[单主会话协作](Codex-Collaboration.md)。实际结果见 [M0B3](../tasks/archive/M0B3-Integration.md)。

**目标**　坐在 Windows 桌面前，同时推进 Windows 原生开发和 Ubuntu 原生开发。把“能写代码”“能编译测试”和“两个平台能读对方的数据”分开验收。这里提供的是独立环境检查包，尚未实现快照、仓库、导入导出或恢复功能。

包内的 `tools/envcheck` 可独立运行，无需先创建 GitHub 仓库。检查脚本只处理自带测试源码和合成文件。已有仓库请按需合并 `tools/envcheck` 和可选的 `.github/workflows/finalmaybe-env.yml`，保留原仓库的 README 和 AGENTS.md。M0 是本次建议的名称。

## 1. 先选运行方式

| 目标 | 使用方式 | 必要条件 |
|---|---|---|
| 同时在两地开发 | Windows 桌面端开本地和 SSH 远程两个项目，各开一个会话 | Windows 能连 Ubuntu，Ubuntu 已登录 Codex，两端各自有源码 |
| 一次命令跑两端环境检查 | 在 Windows 本机运行第 5 节的 Python 脚本 | 普通用户下的 SSH 和 SCP 可用、密钥已解锁，Windows 有 Python 3.9+。远程无需为此命令登录 Codex |
| 只验证单端，或命令网络受限 | 两个会话各跑自己的本地命令 | 该端有工具链及检查包 |
| 同一提交自动回归 | 在 GitHub 仓库启用可选工作流 | GitHub Actions 可用。工作流不登录 Codex，也不需要你的 VM 开机 |

同一聊天的“移交”适合换主机接着做，会中断当前回复。想同时工作就开两个会话。普通子代理可以在各自会话里协助检查，不能凭角色名认定它已在另一台机器运行。实际执行环境以系统、编译器和测试输出为准。

## 2. 准备 Windows 11 宿主机

历史配置示例为 32 GB 内存的宿主机，给 Ubuntu 26.04 LTS Desktop x86-64 虚拟机分配 4 个虚拟 CPU、8 GB 内存和约 80 GB 动态磁盘。使用 VMware NAT，保留默认宿主虚拟网卡，不做公网端口转发。工程放在 Windows 本地 NTFS 和 Ubuntu 本地 ext4。共享目录仅作文件转运，避免两边操作同一个 .git、构建目录或测试仓库。

1. 现有桌面版 ChatGPT / Codex 保持 Windows 原生执行。准备 Git for Windows 和 Windows 的 OpenSSH **客户端**。
2. 检查 Visual Studio Installer 的现有安装。使用包含 x64/x86 MSVC、Windows SDK、C++ CMake 工具的 C++ 桌面开发组件即可。可使用单独的 Build Tools。要求 CMake 3.25+、Ninja。GUI 阶段再装 Qt 和 QML。
3. 可选的本机双端协调脚本用 Python 3.9+ 标准库。若只有 `python` 命令，先用 `python --version` 核实版本，再把示例中的 `py -3` 换成 `python`。

在 PowerShell 中检查常用命令。

```powershell
Get-Command git, ssh, scp, ssh-keygen
git --version
ssh -V
py -3 --version
```

普通 PowerShell 找不到 cl.exe 不代表缺少 MSVC。包里的 check-windows.cmd 通过 vswhere 查找 VS 并调用 VsDevCmd。若自动定位失败，在 x64 Native Tools Command Prompt 里执行 `where.exe cl cmake ctest ninja`，确认组件齐全后再跑单端检查。

## 3. 准备 Ubuntu 和 SSH

在 Ubuntu 桌面终端运行。以下安装会改变虚拟机的软件包，使用自己的开发账户，不以 root 运行 Codex。

```bash
sudo apt update
sudo apt install build-essential cmake ninja-build git openssh-server curl ca-certificates
ip -br -4 addr
ss -ltn 'sport = :22'
ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub
g++ --version
cmake --version
ninja --version
```

记录虚拟机普通用户名、NAT 网卡的 IPv4 和 SSH 主机指纹。如果没有监听，检查 `systemctl status ssh.socket ssh.service`。Ubuntu 可能使用 socket 激活。若有防火墙，优先确认私有网卡和必要的窄范围规则，避免关闭整个防火墙。

在 Windows 普通 PowerShell 中把下列示例变量替换为真实值。用内置虚拟机控制台确认首次连接显示的指纹与对应算法的主机公钥一致。示例地址不代表你的实际 IP。

```powershell
$GuestIP = '192.0.2.10'
$GuestUser = 'dev'
$Guest = "$GuestUser@$GuestIP"
Test-NetConnection $GuestIP -Port 22
ssh $Guest 'id -un; uname -sm'
```

如果已经能用密钥登录，复用可用配置即可。若尚无可用密钥且 Ubuntu 允许首次密码登录，可创建项目专用密钥，设置口令，只上传公钥。

```powershell
$Key = Join-Path $HOME '.ssh\example_key'
if (Test-Path $Key) { throw 'Key already exists. Use the existing key or a different filename.' }
ssh-keygen -t ed25519 -f $Key
if ($LASTEXITCODE -ne 0) { throw 'Key creation failed.' }
Get-Content "$Key.pub" | ssh $Guest "umask 077 && mkdir -p ~/.ssh && chmod 700 ~/.ssh && { printf '\n'; tr -d '\r'; } >> ~/.ssh/authorized_keys && chmod 600 ~/.ssh/authorized_keys"
```

如果密码登录不可用，在虚拟机控制台将 .pub 文件的一整行追加到该账户的 ~/.ssh/authorized_keys。不要传私钥。Windows 的 ssh-agent 如尚未启用，可在管理员 PowerShell 中运行下面两行，然后回到原普通账户。

```powershell
Get-Service ssh-agent | Set-Service -StartupType Automatic
Start-Service ssh-agent
```

普通 PowerShell 中运行 `ssh-add "$HOME\.ssh\example_key"`。把下面这一段加到 Windows 用户目录的 `.ssh\config`，保留已有配置。改好 HostName、User、IdentityFile，避免同名 Host，也避免保存为 config.txt。

```sshconfig
Host example-ubuntu
    HostName 192.0.2.10
    User dev
    IdentityFile ~/.ssh/example_key
    IdentitiesOnly yes
    ForwardAgent no
```

验证无人值守连接。若失败，先解决密钥、代理、主机指纹或网络。不要关闭主机指纹校验。虚拟机 IP 变更时先核对地址和指纹。

```powershell
ssh -o BatchMode=yes example-ubuntu 'id -un; uname -sm; cmake --version; ninja --version'
```

## 4. 让桌面端连接远程 Codex

在 Ubuntu 桌面中以同一个开发账户安装并登录官方 CLI。已安装时先看版本和登录状态。下面的下载方式将安装脚本保存在临时目录，方便执行前查看。

```bash
installer=$(mktemp)
curl -fsSL https://chatgpt.com/codex/install.sh -o "$installer" && less "$installer"
# 确认下载和内容后执行
sh "$installer"
rm -f -- "$installer"
```

按安装器提示刷新 PATH 或重新打开登录终端。

```bash
command -v codex
codex --version
codex login
codex login status
```

有桌面浏览器时可直接在 Ubuntu 内完成登录。Windows PowerShell 再检查 SSH 用户的登录 shell。

```powershell
ssh example-ubuntu "bash -lc 'command -v codex && codex --version && codex login status'"
```

1. Windows 桌面端进入“设置 → 连接 → SSH”，添加或启用 example-ubuntu。客户端通过 SSH 启动远程 Codex app server，无须向局域网公开服务端口。
2. 本地打开 Windows 工作目录，远程打开 Ubuntu 工作目录。建议命名为 FinalMaybe · Windows 和 FinalMaybe · Ubuntu。远程目录可以在仓库创建后再选。
3. 各开一个对话。Windows 端报告 `[System.Environment]::OSVersion.VersionString`、`Get-Location` 和 Git 提交，Ubuntu 端报告 `cat /etc/os-release`、`uname -sm`、`pwd` 和 Git 提交。使用下文的环境检查确认编译器。
4. 若远程项目入口不可用，直接在 Ubuntu 桌面终端进入工程并运行 `codex`，两端仍可并行。不要把 Windows 的凭据目录复制到虚拟机。图形桌面、文件管理器右键和 Wayland 实测需要真实桌面会话，仅凭 SSH 命令成功不能判通过。

## 5. 跑 M0

从本包根目录运行。Windows 与 Ubuntu 的单端命令可同时执行。

**Windows 单端**

```powershell
.\tools\envcheck\check-windows.cmd
```

**Ubuntu 单端**

```bash
(cd tools/envcheck && cmake --workflow --preset linux-gcc)
```

每端应显示操作系统、编译器和三项测试结果。它们覆盖包含中文、空格与 emoji 的路径、空目录、无扩展名空文件，以及带 NUL、换行和所有字节值的二进制样本。单端输出只放在 tools/envcheck/out 下。

**Windows 一条命令联测两端**

```powershell
py -3 .\tools\envcheck\check_pair.py example-ubuntu
```

只在可信任的 Ubuntu 开发机上运行。协调脚本把 main.cpp、CMakeLists.txt 和 CMakePresets.json 复制到两端的临时目录并核对源码，随后并行原生构建、执行 CTest，再通过 SCP 双向交换 local.bin。每端用自己的可执行程序核对来自另一端的来源标记和全部字节。预期结果有 Windows → Linux 279 bytes、Linux → Windows 277 bytes，以及最终 PASS。脚本不会提交、推送、安装或同步正式工程，不会调用模型，通常会自动清理这次生成的临时目录。若中途断网，按终端记录检查 Ubuntu 家目录里相应的 .finalmaybe-m0.* 目录。

只有在该进程有权限使用 SSH、SCP 和密钥时，一条命令才有效。如果普通 PowerShell 能连但 Codex 命令环境的网络策略不允许，不要关闭沙箱。开发仍用桌面端 SSH 项目分别跑单端检查，或用下文的 CI。两边单独通过并不等于双向联测通过。

## 6. 正式工程如何并行

仓库建立后，在两端分别 clone 同一远端。工作副本彼此独立，可分别位于 Windows 的 `<Windows 工作区>` 和 Ubuntu 的 `$HOME/GithubProjects/FinalMaybe`。不要共享 .git、.codex、构建产物、数据库或正在写入的快照库。使用仓库的 .gitattributes 固定文本换行，二进制样本按字节处理。真实平台差异样本应由测试程序在对应文件系统生成。

| 事项 | Windows 主会话 | Ubuntu 远程会话 |
|---|---|---|
| 共同约定 | 先提交核心接口、测试约定和任务范围 | 确认相同起点，发现冲突先反馈 |
| 并行修改 | 主分支以外的功能分支，负责共享核心与 Windows 适配 | 独立功能分支，负责 Linux 适配与测试 |
| 汇总 | 整合改动，生成一个候选提交 | 在独立干净检出中验证该提交 |
| 发布前 | 真机 Windows 11、NTFS、资源管理器 | Ubuntu Desktop、ext4、Nautilus、Wayland |

分工是建议，关键是同一时段只给一个会话写同一组共享文件。普通 Git 工作区的未提交修改不会自动出现在另一端。只在获得授权后提交或推送。若不用托管仓库，可通过 Git bundle 传递已提交的历史。最终验收时在两端分别跑下面几条命令，确认提交哈希一致且没有待测源码之外的修改。不要通过重置他人工作区来达成一致。

```text
git rev-parse HEAD
git status --short
git diff --check
```

**给 Windows 会话的起始提示**

> 你负责 FinalMaybe 的 Windows 原生环境和集成。先报告执行主机、工作目录、Git HEAD 和已有改动。运行 tools/envcheck/check-windows.cmd，按实际输出报告编译器和测试数量。若当前环境已授权访问 example-ubuntu，可运行双端检查。没有证据就把 Ubuntu 状态标为未验证。共享接口变更先记录约定，避免与 Linux 端同时改同一文件。不要自行推送或发布。

**给 Ubuntu 会话的起始提示**

> 你负责 Ubuntu 原生构建、ext4 行为与平台测试。报告系统版本、架构、当前路径、Git HEAD、工作区状态和文件系统类型。进入 tools/envcheck 执行 cmake --workflow --preset linux-gcc，报告失败项、退出状态和编译器。仅使用合成数据，在分配范围内修改。共享接口问题列出可复现条件交回集成端。不要自行推送或发布。

### CI 的边界

可选的 .github/workflows/finalmaybe-env.yml 可在默认分支上手动触发，也会在改动检查包或该配置的拉取请求中触发。两个 GitHub 托管作业分别用 windows-2025 和 ubuntu-26.04 构建同一工作流检出的代码，第三个作业用 Python 独立验证两份合成样本。仅上传 local.bin，保留两天。使用前确认仓库的 Actions 权限与额度。Windows 作业使用 Windows Server 2025。该工作流没有执行本地 SSH 联测，也没有覆盖实际产品。以后需要将正式工程及跨系统导入、恢复测试接入主 CI。

### 第一项产品验收

等待快照核心与 CLI 可用后，Windows 创建 V1 和 V2，Ubuntu 导入后回到 V1 并另存成 V3，再把完整历史导回 Windows 的空目录。逐一核对两个子节点、文件字节和目录结构。增加 Ubuntu 同名不同大小写文件后再验可逆映射。用单个自包含包传递，避免中转文件系统先改掉测试文件名或权限。M0 的合成样本不计入此项。

## 7. 打包前验证范围

- Debian 13 x86-64、GCC 14.2、CMake 4.5.1 与 Ninja 原生构建，三项 CTest 通过。额外检查确认截断、附加字节、错来源和单字节变化会失败。
- CMake Presets 与 GitHub Actions 配置通过结构校验。用本地模拟的传输和 Windows 端检查了协调流程、故障返回及临时目录清理。真实编译只发生在 Linux 上。
- 尚待实际验证的有 Windows 11 MSVC、Ubuntu 26.04 虚拟机、桌面端远程连接、真实 SSH 或 SCP 双向传输和 GitHub 托管运行。

## 8. 核查依据

- [桌面端 SSH 连接与移交](https://learn.chatgpt.com/docs/remote-connections) · [Windows 原生运行](https://learn.chatgpt.com/docs/windows/windows-app) · [子代理](https://learn.chatgpt.com/docs/agent-configuration/subagents)
- [Codex CLI](https://learn.chatgpt.com/docs/codex/cli) · [登录](https://learn.chatgpt.com/docs/auth) · [AGENTS.md](https://learn.chatgpt.com/docs/agent-configuration/agents-md)
- [Ubuntu OpenSSH](https://ubuntu.com/server/docs/how-to/security/openssh-server/) · [Windows 密钥管理](https://learn.microsoft.com/en-us/windows-server/administration/openssh/openssh_keymanagement) · [VMware NAT](https://community.broadcom.com/vmware-cloud-foundation/blogs/jahnin-rajamoni/2026/12/03/understanding-networking-types-in-hosted-products)
- [MSVC Build Tools](https://learn.microsoft.com/en-us/cpp/overview/acquire-msvc) · [CMake Presets](https://cmake.org/cmake/help/latest/manual/cmake-presets.7.html) · [GitHub 托管运行器](https://docs.github.com/en/actions/reference/runners/github-hosted-runners) · [作业间交换产物](https://docs.github.com/en/actions/tutorials/store-and-share-data)
