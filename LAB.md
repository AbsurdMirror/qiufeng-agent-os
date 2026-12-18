# Frontier 开发实验工具

需要 Node 24.12+ 和 npm，使用仓库根目录。版本锁定在 package-lock.json。运行以下命令无需模型凭据，首次安装需要访问 npm。

    npm ci --ignore-scripts
    npm run health
    npm test
    npm run lab

## 工具选择与实测

| 领域 | 现成工具 | 本地验证与使用边界 |
| --- | --- | --- |
| 交接与变更 | [MiniSearch](https://github.com/lucaong/minisearch)、[ts-morph](https://ts-morph.com/) | 中英文分词找回新旧需求，按状态区分。TypeScript 引用由编译器解析，入口限具名函数声明。支持 Frontier MCP 的 recall 和 function_refs。 |
| 策划与经济 | [Game Studios](https://github.com/Donchitos/Claude-Code-Game-Studios)、[simple-statistics](https://simple-statistics.github.io/) | 引入 14 份静态模板，含经济模型、难度曲线、关卡、美术、事故和复盘。用 100 个种子重复比较三组掉落概率。 |
| 地图与像素素材 | [rot.js](https://ondras.github.io/rot.js/)、[Pixelarticons](https://github.com/halfmage/pixelarticons)、[resvg-js](https://github.com/yisibl/resvg-js) | 生成四向迷宫、用 A* 求路，输出 Tiled JSON 地图、PNG 图集和路线预览。图标许可见 knowledge/licenses/pixelarticons.LICENSE。已验证 JSON 回读与渲染，未用 Tiled 桌面打开。 |
| Agent 评测 | [Vercel AI SDK](https://ai-sdk.dev/)、[gpt-tokenizer](https://github.com/niieani/gpt-tokenizer)、Zod | 使用 SDK 模拟模型，分别检验合法动作、未知地点、多余字段、管理命令、无效 JSON。分词值只用于比较输入长度，无法推算厂商额度。 |
| 运营与质量 | [DuckDB](https://duckdb.org/docs/stable/clients/node_neo/overview)、[fast-check](https://fast-check.dev/) | 逐日核对金币来源、消耗和存量。测试覆盖 500 组随机经济参数及 20 个地图种子。 |
| 定时巡检与恢复 | [Croner](https://croner.56k.guru/)、[Node SQLite](https://nodejs.org/api/sqlite.html) | 只对独立样本定时写入两次、备份、清空源表、恢复到新库、完整性检查、重复写入与新增写入。无需真实游戏数据。 |

## 日常使用

    npm run handoff
    npm run recall -- 公平
    npm run impact -- R3
    npm run refs -- classify
    npm run kb -- 经济
    npm run kb -- 复盘

交接文件在 .local/handoff.md。历史匹配结果只用于查证，最新明确需求优先。复盘时按 [模板](knowledge/studio/post-mortem.md) 记录观察、修正和后续验证，确认后的结论写入 journal.jsonl。没有自动改写用户偏好。

## 示例解读

每组 12 名模拟玩家，每天每人一次掉落机会，成功获得 10 枚，随后最多消耗 4 枚，无负债。30 天后，掉落概率 40%、50%、60% 对应期末人均库存约 20.23、39.75、65.90。低余额时消耗不足，哪怕期望产出等于名义消耗仍可能积累库存。此处未模拟交易或价格，不能据此认定通胀。实验参数在 lab/run.ts，规则在 lab/balance.ts。

种子 77 的另一次基准运行共有 360 次行动。每日汇总见 .local/lab/daily.json。总结果在 .local/lab/results.json。地图文件 map.tmj 和 tiles.png 应保持同目录。route.png 上黄色点线仅标记示例路线。每次演练的临时数据库保存在独立的 drill-* 目录。

## 运维边界

npm run health 单次检查交接和本地环境，状态写入 .local/health.json。npm run watch-health 为可选前台进程，立即检查后每 15 分钟重复，Ctrl+C 结束。只检查本地状态，不唤醒模型、不发布、不接管真实服。云实例暂停会中断进程。当前未开启常驻任务。正式运营仍需持久化环境、独立备份位置、明确的唤醒周期及费用预算。

## 社会模拟与多 Agent 验证

本轮分工为上游资料核查、实验实现和独立复测。主开发者负责修复、扩充指标和集成。参阅 [五个项目的源码与论文](knowledge/agents/research.md)、[评审教训](knowledge/agents/lessons.md)。npm run retro 汇总当前版本、验证状态、未关闭事项和经验到 .local/retro.md。经验经人工或开发者复核后进入知识库，工具不会自行改写指令。

npm run social 可复现实验。每种环境有 200 对世界，每世界 8 人、60 轮、12 矿点。全员随机与全员成功后回访共用同一组物资和冲突优先级。重复选点计为总行动数减不同矿点数。下表均按每百次行动计，区间按配对世界差值估算。

| 环境 | 随机采集量 | 回访采集量 | 差值及约 95% 区间 | 重复选点变化 |
| --- | ---: | ---: | --- | --- |
| 固定富矿 | 37.73 | 51.49 | +13.76 [13.43, 14.09] | 24.88 → 19.86 |
| 每轮重排 | 37.58 | 39.04 | +1.46 [1.22, 1.69] | 24.88 → 22.07 |

成功玩家来自不同矿点，回访会改变拥挤程度。比较的是全员切换脚本后的群体表现。要单独估计个人信息优势，应固定其余玩家策略，再改变单个焦点玩家的记忆条件。没有用真实模型进行对照。
