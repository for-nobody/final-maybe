# M0B2 · Ubuntu 部署、原生验证与独立开发

> 2026-12-27 用户验收通过并授权归档。下文保留实施时的分工与验证记录，最终交接见文末。现行状态见[任务索引](../README.md)。

## 谁来执行

仅在完整实施阶段按[总卡](M0B-Coordination.md)执行。W 在 Windows 通过已有 SSH 连接完成部署、构建、Git 操作和证据核对。U 是由 W 按需启动的 Ubuntu Codex 任务，只处理分配的文件或复核范围。此卡不依赖远程桌面聊天。[Ubuntu 上手指南](../../development/Ubuntu.md)区分正式检出与独立副本。项目路径为 `$HOME/GithubProjects/FinalMaybe`，保留大小写，不多套同名子目录。

## 先核对路径和基线

用 `id -un`、`uname -sm`、`cat /etc/os-release`、`pwd -P`、`findmnt -T "$HOME"`、`df -h "$HOME"` 识别目标。核对预期普通账户、HOME、父目录归属、实际路径、文件系统、可用空间及挂载点。拒绝非预期重定向、链接、共享工程根、挂载覆盖或未知占用。核对 B 来自 Windows 的正确仓库，确认没有并发写入者。不要在部署前往空目录写探针、任务单或日志。

| 现场 | 允许的操作 |
| --- | --- |
| 路径不存在，父目录安全且可写 | 新建检出，固定到 B |
| 路径已存在，是当前用户拥有的真实空目录 | 包括隐藏项在内再次查空，直接克隆到该目录。保留目录，无需删除或先初始化 |
| 路径已有正确仓库 | 核对根目录、origin 全部获取与推送目标、完整 HEAD、工作区与未跟踪项。匹配 B 且干净才复用，不切换已有分支 |
| 非空非仓库、其他仓库、未完成克隆、检出不符或有改动 | 保留现场，单列差异。不能为继续而清空、强行检出或另选正式路径 |

以下仅为前两种情况的 Bash 示例。前提是身份和目录链已核对，父目录存在，B 已设为完整 SHA。只在新 clone 成功后切换到 B。命令失败须保留现场，不自动反复执行。

```bash
(
  set -eu
  [[ "$B" =~ ^[0-9a-f]{40}$ ]] || exit 2
  repo="$HOME/GithubProjects/FinalMaybe"
  test "$(id -u)" != 0
  test ! -L "$repo"
  if test -e "$repo"; then
    test -d "$repo" && test -O "$repo" && test -w "$repo" || exit 3
    entry=$(find "$repo" -mindepth 1 -maxdepth 1 -printf x -quit)
    test -z "$entry" || exit 4
  fi
  GIT_TERMINAL_PROMPT=0 git clone --no-checkout https://github.com/for-nobody/final-maybe.git "$repo"
  cd -- "$repo"
  test "$(pwd -P)" = "$repo"
  test "$(git rev-parse --show-toplevel)" = "$repo"
  git cat-file -e "$B^{commit}"
  git switch --detach "$B"
  test "$(git rev-parse --verify HEAD)" = "$B"
  changes=$(git status --porcelain --untracked-files=all)
  test -z "$changes"
  git status --short --branch
  findmnt -T .
)
```

正式检出后再次核对仓库身份并读取根规则、[测试约定](../../../tests/AGENTS.md)、[开发指南](../../development/README.md)与[产物规范](../../development/FinalMaybe-Build-Artifacts.md)。区分主机认证、远端联网、GitHub 权限和 B 不可达。严禁转送宿主机私钥、令牌或整份凭据目录。已有目录被占用时回报路径分支与原因。

## 真实 Ubuntu 检查

记录 OS 与架构、实际文件系统、Git、Python 3.9+、CMake 3.25+、Ninja、GCC/G++、Clang/Clang++、登录 Shell 下的 Codex CLI 版本。目标是 Ubuntu 26.04 LTS x86-64，按实况报告。先在 B 检查，再在每个整合候选副本内复测。逐项记录返回码，独立项继续。构建失败不读旧样本。预览仅对成功的构建执行，Clang 缺失单列。

```bash
python3 -B tools/check_workspace.py
python3 -B -m unittest discover -s tests/workspace -v
cmake --workflow --preset linux-gcc
(cd tools/envcheck && cmake --workflow --preset linux-gcc)
python3 -B tools/cleanup.py preview build:linux-gcc envcheck:linux-gcc
cmake --workflow --preset linux-clang
python3 -B tools/cleanup.py preview build:linux-clang
python3 -B tools/cleanup.py status
git diff --check
git diff --cached --check
```

## 两次有边界的远端任务

1. **独立开发。** W 按[集成卡](M0B3-Integration.md)在 Ubuntu 建全新开发副本。通过 `bash -lc` 调用实际登录的 Codex。先用 `codex exec --help` 核对参数。指定 `-C` 为开发副本，使用 `--sandbox workspace-write --json`，标准输入只发送范围明确的任务。仓库已建立，不再跳过 Git 检查。需要嵌套时只使用已验证的非临时模式和子代理选项。不得用更宽松的权限替代失败的任务。
2. **给 U 的任务。** 先读适用规则和开发指南，仅新增 `docs/development/Ubuntu.md`。涵盖首次部署、空目录与已有检出、版本和依赖、最短检查命令、样本预期、常见错误、断线恢复和证据边界。使用通用路径和相对链接。禁止写其他文件、修改索引、调用外部网络或代替 W 记账。完成后返回文件清单、检查结果及风险并退出。可用子代理时可安排只读审查。仅主任务或明确委派的一人写文件。
3. **W 核实并回收。** 用独立 SSH 命令确认文件真实存在、范围正确、无额外修改，检查实际内容、链接和空白。由 W 在该副本制作单文件补丁并传回。远端进程退出 0 但未交付时，开发任务不通过。
4. **独立复核。** 整合后，W 在 Ubuntu 新副本复现候选，核对树 ID 并组织原生测试。另启一个新的 `codex exec --sandbox read-only --json` 任务，显式交代 B、候选树、预期差异和复核要求。让它审查自检、迁移、链接、大小写与范围，按文件位置、证据和严重性回报，禁止写入。W 核对原生测试和模型回执，独立记录 SSH、任务、子代理三层证据。

## 验收与交接

- [x] 正式检出的位置、身份、完整 B、文件系统和现有改动有证据。明确新检出是否处于游离 HEAD。
- [x] U 在独立副本实际写入指定文件，W 审核后取回。独立复核基于整合候选。
- [x] 复查正式检出仍位于 B，报告实际占用和保留副本。W 追加脱敏命令、结果、风险与下一步。真实子代理参与另记。

### 2026-12-27 · 部署与原始 B

- W 通过既有受信 SSH 别名和登录 Shell 确认 Ubuntu 26.04.1 LTS x86_64，原生 ext4，约 109 GiB 可用。普通用户、HOME、父目录和目标的属主、实际路径、写权限、挂载均匹配。目标已有目录，含隐藏项共 0 项。原地 `git clone --no-checkout` 返回 0，仅在这份新检出 `git switch --detach` 到[总卡 B](M0B-Coordination.md)。正式 Git 根、origin 全部获取与推送目标及干净工作树已核实，未修改原有分支。两端基线规则与开发规范内容一致。
- Git 2.53.0、Python 3.14.4、CMake 4.2.3、Ninja 1.13.2、GCC/G++ 15.2.0、Clang/Clang++ 21.1.8、Codex CLI 0.180.0。逐项执行上列命令均返回 0。自检通过，工作区单测 27/27，GCC 与 Clang 根工程各 1/1，GCC 探针 3/3，无改动重建均无待编译项且重测通过。Python 另核对 277 字节一致。两个预览、统计及两项 Git 空白检查通过。

### 2026-12-27 · 指南交付

1. W 对 `dev/` 以 B 为起点执行非临时 `codex exec --sandbox workspace-write --subagents --no-read-memories --web-search disabled --json -C <开发副本> -`。U1 父任务和 SSH、CLI 成功，记录到创建独立子线程、子代理活动和完成事件。U1 只新增指定指南，无其他工作区改动。子代理具体检查计数未独立核验。
2. W 首次制包前的别名检查返回 1，原文实际为带示例后缀的占位名。独立复核另发现断线段建议恢复旧聊天，与本轮约定冲突。未暂存 U1。将原文件摘要交还开发方，另起 U2，统一占位别名，改成确认进程已退出后按交接新建任务，并使部署示例与已验证的 `--no-checkout` 流程一致，区分正式与副本的 origin。两次开发任务各自 SSH 和 CLI 均为 0，均已退出。U2 未再派生。
3. W 经独立 SSH 确认无在写进程，指南 12,456 字节，SHA-256 为 `b4acbba8edb88b9f49b2b105be9d9a116e3df6dab42bc1d71a1b14fab1aecccf`。仅在开发副本暂存该文件。SCP 返回 0，`x/U2.patch` 为 12,829 字节，SHA-256 为 `17f655001ac58b5dacf3485a32f15677af4d7e28b4bdc832ac60a9661dfd89ac`。在 Windows `ucheck/` 核实长度、摘要、增删类型、补丁正文并按集成卡应用。双方树均为 `11aa908f22862939a0a742e59789e6f9f7bae3a2`，仅新增 `docs/development/Ubuntu.md`。自检与空白检查通过。W 仅取该文件纳入整合副本。

W 与未执笔的 Windows 复核者均采纳 U2。第 2、3 节区分空目录与已有检出的保护条件，第 4 节与实际预设、探针源码和独立字节计算一致，第 5、6 节区分进程状态与验收证据。保留一项跨轮提醒，首次部署和已有检出示例都使用本次 B，换轮要同时核对两处。未通过重新克隆来测试文档。

### 2026-12-27 · 复核与保留

W 在 Ubuntu 分别从 B 新建 `C1/`、`C2/` 和 `C3/`，各自应用该轮完整补丁。使用上文 CLI 的只读模式另起三次独立审查。U1 开发与 C1 审查均有派生成功事件、不同子线程及与父线程关联的完成记录。子会话历史中也有中止事件，按本轮实际完成与交付核对，不把继承上下文计作独立命令。C2 的派生事件和父任务回执也表明独立子代理参与，未逐条复核其命令。U2 修订和 C3 增量复审未派生。最终复审与空间见 [M0B3](M0B3-Integration.md)。

正式检出 `$HOME/GithubProjects/FinalMaybe` 保持无改动的分离 HEAD，未写入候选。检查 C3 时进入本机正式根下的 `.local/M0B-261227a/C3/`。后续同步须先获得同步授权并核对新的共同提交与工作树，不直接重放补丁或覆盖正式目录。

### 2026-12-27 · 验收与归档

用户验收通过并授权将 Ubuntu 正式检出同步到归档后的共同提交。归档前已确认该检出在 B 且干净，保留开发与验证副本。同步以 GitHub 实际推送结果为准，先核对身份、路径、来源、基线和改动，再核对提交与工作树。复用指南按当轮 B 执行，历史 B 仅用于复现。

归档时将现行部署指南中的固定提交号改为显式核验本轮 B，区分首次部署、已有检出和获准后的快进同步。实施阶段的基线和工具版本保留在本卡，勿作为后续任务的同步目标。
