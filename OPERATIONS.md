# Frontier 云端维护与恢复

[云环境说明](https://developers.openai.com/codex/environments/cloud-environments/#reuse-and-update-saved-state)说明同一任务保留自己的文件，新任务从已准备的环境开始。[定时任务说明](https://developers.openai.com/codex/app/automations/)说明已有聊天可以复用上下文。调度记录、工作区文件、后台进程存活需要分别验证。

## 维护入口

在仓库根运行 npm run maintain。它取得互斥锁，遇到未提交改动即停止。通过健康检查和测试后，它把已提交代码和历史写入 .local/maintenance，latest.json 记录提交、待办、文件和 SHA-256。异常退出若遗留 running 目录，先确认没有维护进程，再移除空锁目录。Git 包不包含未跟踪文件、数据库、凭据或依赖缓存。

npm run checkpoint -- 数据库路径 只读打开一个已有 SQLite 库，在线备份到全新 .local/checkpoints 子目录，做完整性检查并生成 SHA256SUMS。实际服涉及多库或外部文件时，在回合边界停止写入并记录游戏版本与回合号，再一起备份。打包前清除敏感信息，存档加密异地保存。本地快照无法抵御整个工作区丢失。

恢复到新目录，保留原工作区。验证来自可信来源的校验值后执行 git clone 路径/frontier.bundle 新目录，在新目录 npm ci --ignore-scripts 并 npm run maintain。独立验证存档 sha256sum -c SHA256SUMS，检查与代码版本兼容，再用副本演练。正式接服前核对最后结算编号，避免重复执行。

## 唤醒与开发边界

单次探针用 .local/wake 内的独立样本，npm run continuity 对照基准摘要和时间。机器 uptime 的变化只能辅助判断重启，不能证明某进程连续运行。探针文件有意排除在 Git 之外。

后续若开启周期开发，先读取最新用户要求与项目记忆，检查 git status 和维护报告。挑选一个未暂停、范围清晰、有验收条件的任务，在独立工作树修改并补测试，检查差异后本地提交，再生成维护快照。遇到代码冲突、密钥需求、付费、发布、回档或外部写入时停止对应操作并报告。每轮报告提交、测试、阻塞和下一项，失败保留现场。当前仅验证唤醒能力，未开启周期开发。

游戏运行时应独立部署在有持久卷、进程管理、健康检查与异机备份的主机上。开发任务可以休眠后再启动，在线服的心跳、关服和恢复由服务自身处理。

## 独立审查后的恢复验证

每次维护都重新导出当前 HEAD、所有本地分支和标签，先恢复到临时镜像，运行 git fsck --full --strict，核对引用列表后原子替换同一提交的备份。若需保留历史标签集合，请把备份另存为不可变版本。SQLite 入口拒绝没有业务表的输入，应用级校验仍取决于实际游戏存档格式。

仓库内 .github/workflows/ci.yml 配置了只读测试工作流，使用 Node 24 和锁文件，不接入玩家密钥。公开备份仅推送至独立的 frontier 分支。不要直接推送本地 main 或私有提交历史。只导出审核过的项目文件，保留示例日志，排除密钥与存档。恢复时在新目录克隆该分支，用 git switch --detach <提交号> 检查目标版本，在本地测试通过后用新增提交恢复所需内容，保留后续历史。裸仓库恢复可使用 git clone --mirror 备份文件 新目录，再从镜像检出所需分支。

## Frontier 推送保护

保护按本地 Git 副本安装。新克隆不会继承 .git/hooks。在独立的全历史发布副本中运行以下命令。

    git clone --single-branch --no-tags --branch frontier https://github.com/AbsurdMirror/qiufeng-agent-os.git frontier-release
    cd frontier-release
    node ops/install-guard.ts publish

普通开发库或验证副本在仓库根运行 node ops/install-guard.ts block。安装器仅写本地配置与独立钩子，遇到其他钩子即停止。所有受保护副本禁用未指定引用的默认推送。发布副本仅允许从当前 frontier 分支向指定 origin 的同名分支推送已存在历史的线性后继。推送前核对 git diff origin/frontier..HEAD。发布命令如下。

    git push origin refs/heads/frontier:refs/heads/frontier

用 node --test tests/guard.test.ts 在临时裸仓库验证拒绝规则。不向真实其他分支试写。远端规则和用户的其他项目不变。GitHub API、网页、未安装钩子的副本或有能力跳过或修改钩子的执行者不受此限制。需要强制身份隔离时应采用单独仓库及仅能写该仓库的凭据。
