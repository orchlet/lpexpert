# 目标
Linux kernel的cve越来越多，对于下游Android内核安全补丁带来了巨大压力，需要借助agent判断每个上游内核cve是否影响下游的Android GKI内核。

# 术语
- 上游内核：指Linux kernel
- 下游内核：指Android使用的Linux kernel，也称作[Android Common Kernel (ACK)](https://android.googlesource.com/kernel/common/)
- GKI内核：Android发布的GKI内核，版本号通常为rN，是从ACK特定分支构建出，每个release都有一个tag，和版本号对应

# 工作过程
1. 从[Linux kernel CVE announcements](https://lore.kernel.org/linux-cve-announce/)中获取Linux内核发布的CVE，包括CVE编号、标题、description、引入版本、affected versions，patch链接
2. 对于每一个CVE，使用agent判断：给定的若干ACK分支是否受当前CVE影响，这个判断要基于Android arm64的默认配置/GKI采用的配置
3. 如果上一步判断影响关注的ACK分支，再用一个agent，判断是否具有实现本地权限提升（LPE）的潜力

# 实现细节
1. 使用[orchlet](https://github.com/orchlet/orchlet)编排多个agent
2. 使用rich做log
3. 用配置文件记录可配置项
4. 本地下载ACK，然后根据关注的分支，拉出来若干个git worktree，方便agent分析。每次工具启动要更新ACK git仓库和worktree
5. agent暂定使用claude
# 环境要求
- Linux，x86_64：Cuttlefish 的 host 包、NDK、SDK 的构建工具都只有这个平台的版本
- Python 3.14 及以上
- git
- QEMU（aarch64），见下一节
- JDK（`javac`）和 openssl：打包 runner app
- util-linux（`sfdisk`）和 lz4：制作磁盘和 vendor ramdisk
- adb，在 PATH 上即可；lpexpert 自己起一个 adb server，端口 5038
- bubblewrap 和 socat：Claude Code 的沙箱在 Linux 上靠它们，沙箱不可用时 lpexpert 不启动 agent
- Claude Code CLI（`claude` 在 PATH 上），已登录
- 磁盘：`data/` 下 ACK 的克隆加每个分支一个 worktree 约 12 GB，每个 Cuttlefish 镜像 3.7 GB，NDK 2 GB，每个 lab 约 5 GB
- 网络要能访问 android.googlesource.com、ci.android.com、dl.google.com、lore.kernel.org、source.android.com；要走代理就设置 `HTTPS_PROXY`

# QEMU
lpexpert 用 QEMU 在 TCG 下运行 arm64 的 Android。`knowledge/` 里关于时间的结论（一次加锁持续多久之类）都是在 QEMU 11.1.4 加 lpexpert 自己的五个提交上测出来的，它在 [orchlet/qemu-ack](https://github.com/orchlet/qemu-ack) 的 `lpexpert` 分支：

```bash
git clone -b lpexpert https://github.com/orchlet/qemu-ack qemu
cd qemu && mkdir -p build/aarch64 && cd build/aarch64
../../configure --target-list=aarch64-softmmu --disable-docs --disable-guest-agent --disable-sdl --disable-gtk --enable-slirp
make -j"$(nproc)"
```

构建需要 C 编译器、Ninja、Python（含 venv）、glib、pixman、libslirp 的开发包，以及 flex 和 bison。

默认配置找的就是 `~/qemu/build/aarch64`；放在别处的话改 `lpexpert.toml` 里的 `[device] qemu`。发行版自带的 QEMU 没有试过。

# 安装
```bash
python3.14 -m venv .venv
source .venv/bin/activate
pip install -e .
```

[orchlet](https://github.com/orchlet/orchlet) 不在 PyPI 上，`pyproject.toml` 里写的是它 GitHub 仓库某个 commit 的归档，pip 会自己下载。

# 使用
```bash
lpexpert update                                  # 同步 CVE 列表和内核仓库
lpexpert image                                   # 下载 [device] images 里各个分支的 Cuttlefish 镜像，并说明每个是什么
lpexpert report                                  # 列出影响各个分支的 CVE 及其 LPE 潜力
lpexpert analyze --cve CVE-2026-XXXXXXX          # 用 agent 判断某个 CVE 是否影响各个分支、有无 LPE 潜力
lpexpert exploit --cve CVE-2026-XXXXXXX          # 让 agent 写 exploit，并在模拟器里验证
lpexpert show CVE-2026-XXXXXXX                   # 查看一个 CVE 的判断、依据和 exploit 的结果
lpexpert tasks                                   # 查看队列和 daemon
lpexpert stop                                    # 停止队列里的任务
```

不带参数的 `lpexpert` 等于 `lpexpert analyze`，处理所有还没有结论的 CVE。`analyze` 和 `exploit` 把任务交给后台的 daemon，daemon 没有任务时会自己退出。

配置文件是 `lpexpert.toml`，仓库根目录有一份带注释的，每一项的含义见 [docs/implementation.md](docs/implementation.md)。
