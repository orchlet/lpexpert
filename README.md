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
1. 使用[orchlet](/home/ray/agentflow-playground/orchlet)编排多个agent
2. 使用rich做log
3. 用配置文件记录可配置项
4. 本地下载ACK，然后根据关注的分支，拉出来若干个git worktree，方便agent分析。每次工具启动要更新ACK git仓库和worktree
5. agent暂定使用claude