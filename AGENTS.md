# 代码准则
1. 使用python + venv，必须通过pylance的strict type checking
2. 拒绝过度设计，拒绝过度防御性编程，使用assert尽早验证后续代码所需的property，后续代码就不必再校验
3. fail-fast
4. 良好的抽象，良好的模块化设计，良好的品味，避免重复造轮子
5. 若非文件内有已经有中文，否则全部使用英文
6. 避免过度注释
7. 测试代码应当从功能角度出发进行设计，拒绝无意义的测试，或者过度迎合业务代码
8. 大型数据存储应当使用数据库

# 开发习惯
1. 使用git
2. 一个功能/feature/bugfix对应一个commit，commit title应该都是{short phrase}:，比如bugfix:, feat:, doc:
3. 每次修改都要在docs/changelog.md内记录，要言简意赅，避免长篇大论
4. 先规划，再实现。整体架构和具体的实现细节，都要在docs目录下记录，放在docs/arch.md和docs/implementation.md里。
5. 通用的经验和教训记录在docs/lessons.md里，避免犯同样的错误