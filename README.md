# Frontier · AI 网游实验准备仓库

本分支独立维护，不与默认分支合并。公开版 journal.jsonl 为示例记录。

    git clone --single-branch --branch frontier https://github.com/AbsurdMirror/qiufeng-agent-os.git frontier
    cd frontier

本地首次启动使用 Node 24.12+，在项目根运行以下命令。云端默认 npm 缓存不可写，已为本项目指定本地缓存。

    npm ci --ignore-scripts
    npm run context
    npm run doctor
    npm test

## 交接与进度

journal.jsonl 按行追加，保留旧决定，当前视图排除已完成和被替换项。Git 管理代码和变更历史。项目技能见 .agents/skills/frontier/SKILL.md。MCP 使用官方 TypeScript SDK 和标准输入输出，提供当前需求、变更历史、代码引用与知识检索等只读工具。客户端以仓库为工作目录启动 node src/mcp.ts。Codex 项目配置见 .codex/config.toml，是否自动加载取决于宿主信任和配置。当前云会话可直接用 npm run context。不要把 npm 的启动横幅写入 MCP 协议流。

## 订阅接入边界

先按控制台确认产品名、地区、订阅专用地址、支持的客户端、是否有积分或余额自动扣费。只使用明确允许自建玩家的套餐。优先用运行环境私密变量，备选为在自己控制的机器上创建权限 600 的 .env.local，变量名见 .env.example。每个套餐独立密钥，不向浏览器或玩家传递。不要将密钥发到聊天、日志、命令行参数或 Git。仅检查是否配置可使用 node --env-file=.env.local src/doctor.ts。当前没有任何联网调用模型的代码。

| 来源                                                                                                                                      | 接入判断                                                                                                                     |
| ----------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------- |
| [MiniMax FAQ](https://platform.minimaxi.com/docs/coding-plan/faq) 和 [错误码](https://platform.minimaxi.com/docs/api-reference/errorcode) | 核对旧 Token Plan 和 M Plan 的实际权益、积分设置。2062 含义依接口而异，信息不足时暂停。2067 表示额度已用完且未开启自动消耗。 |
| [智谱 FAQ](https://docs.bigmodel.cn/cn/coding-plan/faq) 和 [错误码](https://docs.bigmodel.cn/cn/api/api-code)                             | Coding Plan 限指定工具，自建游戏不使用该订阅。保留离线诊断，1309 到期、1308 和 1310 周期限额、1305 服务繁忙、1302 速率限制。 |
| [Kimi Code](https://www.kimi.com/code/docs/kimi-code/faq.html) 和 [MiMo](https://platform.xiaomimimo.com/)                                | 需核对具体套餐和自动化用途。暂用通用错误文字和 HTTP 状态，尚无真实样本验证。                                                 |

## 调度器的范围

src/plans.ts 供单进程调度，每家一个订阅通道，同时最多一个请求。调用方先 acquire，完成后 finish，失败时传入 HTTP 状态、已解析错误体和 Retry-After。即使 HTTP 200 也需上游识别业务失败。仅保存分类和恢复时间。没有可靠重置时间的额度、到期、鉴权、扣费、权限或不明错误会保持暂停，核实后 resume。明确的并发、繁忙和速率限制分别至少冷却 10、30、60 秒。没有自动重发或模型切换。默认内存数据库，长期运行要传入持久 SQLite 路径。ready 仅表示本地无暂停，不代表已授权或有余额。

## 运行边界与下一步

本次云端实测 4 核、16 GiB 内存上限、约 29 GiB 可用盘，Node 24 和 SQLite 可运行。未验证常驻服务、跨实例持久性或供应商可达性。代码快照保存在独立的 frontier 分支，运行数据需另行备份。部署前需持久卷、异机备份及恢复演练。停服应先停止派单，按唯一行动编号结算，保存世界时钟、玩家记忆和未完成行动。恢复测试需证明停机期间不推进世界且不重复发奖。多通道不可用时保留只读观察页。

首个网页原型先用模拟玩家。实接前补充请求超时、流式错误、单次与周期预算、调用统计和手动总开关。不要将未知余额当作零或无限，也不要假定所有窗口都是五小时。自动运营需要独立运行的调度服务和明确的开发任务触发方式。

## 技能、资料库和 MCP

详见 [开发工具与交接演练](TOOLKIT.md)。
