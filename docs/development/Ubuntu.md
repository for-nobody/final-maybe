# FinalMaybe · Ubuntu 上手指南

Ubuntu 使用普通用户和独立的本地检出 `$HOME/GithubProjects/FinalMaybe`。上游为 GitHub 的 `for-nobody/final-maybe`。先读[协作规则](../../AGENTS.md)、[任务索引](../tasks/README.md)和[开发指南](README.md)。

**先确定本轮共同提交 B。** 由 Windows 主会话核对正式仓库的 `git rev-parse --verify HEAD` 与目标远端引用，把确认的完整提交号交给 Ubuntu。在运行下面两个示例的 Bash 会话中先设置 `B='<本轮核实的 40 位小写提交号>'`，替换整个占位符。未设置或格式错误会在写入前停止。历史基线见 [M0B2](../tasks/archive/M0B2-Ubuntu.md)。

首次部署命令仅在获准后使用。已分配独立副本时只在指定副本内核验和工作，跳过部署，不进入正式检出。

## 1. 认清机器和权限

Windows 保持一个主会话，按需下发 RUN、完整 B、工作目录、允许写入的文件和验收范围。Ubuntu 不另开常驻主会话。两端独立检出，分别保管 Git 元数据、构建树和测试数据。

- `example-ubuntu` 仅代表已经授权的 SSH 别名。首次连接先从可信控制台核对机器和主机密钥指纹。无人值守连接使用严格主机密钥检查、批处理模式，并关闭代理、X11 和其他转发（`ForwardAgent=no`、`ForwardX11=no`、`ClearAllForwardings=yes`）。指纹变化或身份不明时停止。
- 远端 Codex 用同一普通账户的**登录 Shell**。在授权的远端可用 `bash -lc 'command -v codex && codex --version'` 确认可见性。Windows 主会话（W）按需调度非临时的 `codex exec`，勿用 `--ephemeral`。远端普通会话可保留记录，不接管聊天，不复制凭据。
- 在 Ubuntu 登录终端用 `id -un && id -u && uname -sm && pwd -P` 核对账户、非零 UID、系统架构和物理目录。核对 `$HOME` 是该账户预期的绝对路径。以下 Bash 示例分步执行，任一步失败、结果不明或与分工不符就停，勿整页串跑。

| 用途 | 要求 | Ubuntu 26.04.1 LTS x86_64 的版本参考 |
| --- | --- | --- |
| 源码 | Git，支持 `git switch` | Git 2.53.0 |
| 工作区 | Python 3.9+，仅标准库 | Python 3.14.4 |
| 构建与测试 | CMake 3.25+、配套 CTest、Ninja | CMake / CTest 4.2.3、Ninja 1.13.2 |
| 原生编译 | GCC / G++ 支持 C17、C++20。根工程另可用 Clang / Clang++ 和 C++20 标准库 | GCC / G++ 15.2.0、Clang / Clang++ 21.1.8 |

用 `git --version && python3 -B --version && cmake --version && ctest --version && ninja --version` 核对基础工具，再看 `gcc --version && g++ --version`，使用 Clang 时另看 `clang --version && clang++ --version`。版本参考仅说明工具可见。缺项交回主会话，不提权、不改系统。当前无须 Qt 或数据库。

## 2. 首次部署前逐级核对

1. 在任何创建操作前，先用 `namei -lnx -- "${HOME:?}/GithubProjects/FinalMaybe"` 查看从 `/` 开始的每一级，禁止跟随链接。逐级核对拼写、大小写、类型、属主、权限和挂载。系统祖先应可信，从家目录起各级应归当前用户所有，不能有不可信写入者。遇到链接（包括悬空链接）、非目录、权限错误或其他会话正在写入，立即停止。
2. 对每个已存在的祖先和目标分别运行 `findmnt -T "$HOME" -o TARGET,SOURCE,FSTYPE,OPTIONS`，将参数换成刚核对的那一级。确认预期的本地可写文件系统，留意同设备绑定挂载。遇到共享盘、网络盘、意外挂载或无法确认边界时停止。不要在另一仓库内套建正式检出。
3. 在最近的已核实目录用 `df -hP . && df -iP .` 查可用空间和 inode。预留 Git 历史、工作树、各构建树和合成样本的同时占用及余量。空间或配额不足就停，保留现有数据。
4. 若 `namei` 在缺少的一级停止，先确认其直接父目录可读、可写、可进入，并核实没有同名项或悬空链接。只有获准创建时，才用 `mkdir -- "${HOME:?}/GithubProjects"` 或 `mkdir -- "${HOME:?}/GithubProjects/FinalMaybe"` 单独创建缺少的一级。每次创建后从第 1 步复查。不能把检查失败当作目录不存在。
5. 目标存在后，本地查看 `ls -la -- "${HOME:?}/GithubProjects/FinalMaybe"`，包括全部隐藏项。**只有 `.` 和 `..`** 才走空目录流程。有任何内容就跳过克隆，按第 3 节判断。

**仅在已核实的空目录中原地克隆。** 需要另有联网和写入授权。运行前先人工核对上述路径、挂载、空间、空目录和授权，确认 Git 配置和模板可信，环境变量没有重定向仓库、工作树、索引或对象目录。以下操作在子 Shell 内复查物理位置和空目录，`git ls-remote --get-url` 仅在本地检查地址重写。`git clone` 才联网，目标 `.` 避免多套一层目录。仅在本次新检出中核实 Git 根和提交 B 可达后才切换到 B。

```bash
(
    [[ $EUID -ne 0 && ${HOME-} == /* && $HOME != / ]] || exit 1
    for var in GIT_DIR GIT_WORK_TREE GIT_COMMON_DIR GIT_INDEX_FILE GIT_OBJECT_DIRECTORY \
               GIT_ALTERNATE_OBJECT_DIRECTORIES GIT_TEMPLATE_DIR GIT_CONFIG; do
        [[ ! -v $var ]] || exit 1
    done
    repo="$HOME/GithubProjects/FinalMaybe"
    url=https://github.com/for-nobody/final-maybe.git
    [[ ${B-} =~ ^[0-9a-f]{40}$ ]] || exit 1
    namei -lnx -- "$repo" || exit 1
    for dir in "$HOME" "$HOME/GithubProjects" "$repo"; do
        [[ ! -L $dir && -d $dir && -O $dir && -x $dir ]] || exit 1
        findmnt -T "$dir" -o TARGET,SOURCE,FSTYPE,OPTIONS || exit 1
    done
    cd -P -- "$repo" && [[ $PWD == "$repo" && -w . ]] || exit 1
    pwd -P && df -hP . && df -iP . || exit 1
    occupied=$(find . -mindepth 1 -maxdepth 1 -printf x -quit) || exit 1
    [[ -z $occupied ]] || exit 1
    actual=$(git ls-remote --get-url "$url") && [[ $actual == "$url" ]] || exit 1
    GIT_TERMINAL_PROMPT=0 git clone --origin origin --no-checkout -- "$url" . || exit 1
    top=$(git rev-parse --show-toplevel) && [[ $top == "$repo" ]] || exit 1
    commit=$(git rev-parse --verify "${B}^{commit}") && [[ $commit == "$B" ]] || exit 1
    ref=$(git for-each-ref --contains="$B" --count=1 --format='%(refname)' refs/remotes refs/tags) || exit 1
    [[ -n $ref ]] || exit 1
    git switch --detach "$B" || exit 1
    head=$(git rev-parse --verify HEAD) && [[ $head == "$B" ]] || exit 1
)
```

克隆失败、B 不可达或任一步核验失败时，保留现场并报告，不切到默认分支继续。成功后预期为分离 HEAD。子 Shell 退出时外层目录不变，首次部署成功后另用 `cd -P -- "${HOME:?}/GithubProjects/FinalMaybe" && pwd -P` 进入检出根并核对位置。

## 3. 核验新检出或保护已有检出

非空目录先确认来源。只有归属明确、可信且根下有独立真实 `.git` 目录的检出才做下列只读检查。发现半成品、陌生文件、嵌套检出、外接 Git 元数据、链接或指向别处的 Git 环境变量就停。不在原处初始化、重复克隆、拉取、切换分支、改远端或覆盖修改。

以下脚本**仅用于正式检出**。独立副本的 `origin` 应指向同一机器上的正式检出，在副本内按分工核对该本地地址，跳过下方脚本。从**已核对的正式检出根**运行。先将 `pwd -P` 与获准目录逐字比较。以下检查逐条比对 `origin` 配置及所有生效的拉取、推送地址，仅接受示例中的 GitHub HTTPS 和 SSH 写法，避免打印可能含凭据的地址。

```bash
(
    set -o pipefail
    [[ ${B-} =~ ^[0-9a-f]{40}$ ]] || exit 1
    [[ $EUID -ne 0 && ! -L .git && -d .git && -O .git ]] || exit 1
    for var in GIT_DIR GIT_WORK_TREE GIT_COMMON_DIR GIT_INDEX_FILE GIT_OBJECT_DIRECTORY \
               GIT_ALTERNATE_OBJECT_DIRECTORIES GIT_TEMPLATE_DIR GIT_CONFIG; do
        [[ ! -v $var ]] || exit 1
    done
    here=$(pwd -P) && top=$(git rev-parse --show-toplevel) && [[ $here == "$top" ]] || exit 1
    check_finalmaybe_urls() {
        awk '$0 != "https://github.com/for-nobody/final-maybe.git" &&
             $0 != "git@github.com:for-nobody/final-maybe.git" {bad=1}
             END {exit (NR == 0 || bad)}'
    }
    git config --get-regexp '^remote\.origin\.(url|pushurl)$' |
        cut -d ' ' -f 2- | check_finalmaybe_urls || exit 1
    git remote get-url --all origin | check_finalmaybe_urls || exit 1
    git remote get-url --push --all origin | check_finalmaybe_urls || exit 1
    head=$(git rev-parse --verify HEAD) || exit 1
    printf 'HEAD %s\n' "$head"
    [[ $head == "$B" ]] || exit 1
    git --no-optional-locks status --short --branch --untracked-files=all || exit 1
    changes=$(git --no-optional-locks status --porcelain=v1 --untracked-files=all) || exit 1
    [[ -z $changes ]] || exit 1
    printf '%s\n' 'origin、完整 B 与初始工作区核验通过'
)
```

首次核验应看到通过提示，状态中只有分支或分离 HEAD 行。地址缺失或异常、提交不同、存在暂存、未暂存、未跟踪改动或冲突时停下，保留差异交主会话核实。状态不显示所有忽略项，另核对隐藏配置、输出目录及其各级路径的归属、链接、挂载和占用。未知缓存或其他写入者存在时不要构建。

### 正式检出的后续同步

仅在收到同步授权时执行。先按上节核对当前检出及已知旧基线，确认干净且无其他写入者，再取回目标分支。检查取回的提交与 W 给出的新提交相同、旧提交为其祖先，新增路径没有忽略文件或链接冲突。若要从分离 HEAD 回到本地 `main`，先确认它与原基线一致、跟踪正确且没有被其他工作树使用。仅对已核实的分支做快进更新。遇到分叉、路径冲突或不明修改立即停止，保留现场。最后将 `B` 更新为新的共同提交，复查两端 HEAD、工作树和测试结果。

## 4. 已获准验证时的最短命令

从已核验的根目录按任务逐项选用。先做工作区自检。单元测试会写临时目录，工作流会依次配置、构建和运行 CTest，只读任务跳过这些写入步骤。以下均为**预期**。

| 项目 | 命令 | 成功时核对 |
| --- | --- | --- |
| 工作区 | `python3 -B tools/check_workspace.py` | `PASS`，单列任何 `SKIP` |
| 工作区回归 | `python3 -B -m unittest discover -s tests/workspace -v` | `OK`，核对跳过项 |
| [根工程 GCC](../../CMakePresets.json) | `cmake --workflow --preset linux-gcc` | `out/build/linux-gcc/`，`toolchain.c17_cpp20` 通过 1/1 |
| 根工程 Clang | `cmake --workflow --preset linux-clang` | `out/build/linux-clang/`，同一项通过 1/1 |
| [独立探针](../../tools/envcheck/CMakePresets.json) | `(cd ./tools/envcheck && cmake --workflow --preset linux-gcc)` | `tools/envcheck/out/linux-gcc/`，通过 3/3 |

各预设使用 Ninja 和 Release。[探针测试](../../tools/envcheck/CMakeLists.txt)在 Linux 只用原生 64 位 GCC。`local_unicode_and_bytes` 覆盖中文、空格、emoji、空目录和无扩展名空文件，`produce_sample` 写 `local.bin`，`check_local_sample` 核对本机字节。[探针程序](../../tools/envcheck/main.cpp)会截断同名样本，只通过预设在专用构建树内运行。

Linux 的 `tools/envcheck/out/linux-gcc/local.bin` 应为 **277 字节**，即 ASCII 头 `FinalMaybe M0/Linux\r\n`（末尾为 CR、LF）后接 `00` 到 `FF` 各一个字节，顺序递增。Windows 样本用 `Windows` 替换 `Linux`，共 **279 字节**。核对来源和全部字节，不能只看长度。

## 5. 出错或断线

- 找不到工具、预设或测试时，先核对登录 Shell 的 PATH、版本、`pwd -P` 和所在目录的预设文件。根工程和探针的 `linux-gcc` 同名，输出不同。遇到编译器或 CMake 缓存路径不符、零测试或样本错误，保留首个失败步骤，检查标准库、构建树归属和样本来源。
- 连接或认证异常时停止重试，由 W 复核别名、指纹和普通账户。断线不代表远端任务已退出。重连后先通过登录 Shell 检查原进程和输出文件是否仍在写，核对 RUN、目录、完整 B、所有 `origin` 地址和工作区差异。任务仍在运行就等待。只有 W 核实原任务已退出并核对交接后，才可新建非临时任务，明确工作目录、允许写入的文件和验收范围，仅补缺项，不重放或恢复旧聊天。状态不明时保留现场，不重复派发、不覆盖半成品、不将缺失的退出状态记作通过。

## 6. 分开记录证据

交接给 Windows 主会话时，按[产物规范](FinalMaybe-Build-Artifacts.md)记录脱敏的环境、完整提交、待测差异、命令、退出状态、测试数和未验证项。不附私人路径、凭据或原始日志。仅用合成数据。

- 工作区自检、两种原生构建和本机探针分别记录。两端各自通过只能证明各自的结果。
- 实机双向传输需另获授权，由 Windows 端的[双端协调脚本](../../tools/envcheck/check_pair.py)独立验证 Linux → Windows 277 字节和 Windows → Linux 279 字节。该脚本另建临时环境，只交换探针源码和合成样本。
- CI、SSH 或样本通过均不能代替[产品恢复与桌面交互验收](../testing/ACCEPTANCE.md)。用户验收单独记录。
