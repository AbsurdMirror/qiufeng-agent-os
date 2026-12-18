# Frontier 开发工具

在仓库根目录使用。仓库内的 Skill 和 MCP 配置可随 Git 迁移。宿主未加载时直接读相应 SKILL.md 或运行 CLI。当前聊天没有热加载工具的能力。

| 开发任务 | 按需选择的技能 | 在本项目的用法 |
| --- | --- | --- |
| 需求与交接 | frontier、context-compression、plan-writing | 区分候选方案和承诺，拆出可验证的任务 |
| 游戏系统 | game-design、multiplayer、web-games | 检查成长、同回合资源竞争、断线重连和服务器裁决 |
| 地图和美术 | 2d-games、game-art | 对照镜头、图层、地图移动和素材预算 |
| 网页体验 | design-spec、vue-best-practices、vue-pinia-best-practices | 先定界面规范，再拆组件和状态 |
| 后端 | architecture、database-design、api-patterns | 校验存档、幂等和接口版本 |
| 验证 | systematic-debugging、test-driven-development、vue-testing-best-practices、verification-before-completion | 复现、修复、回归并记录证据 |

## 变更演练

如果收到“先取消玩家之间的交易”，先查历史确认它是否已是明确需求。若仍只是提案，更新提案并标注推迟范围。保留玩家自主探索、公平调度和网页展示。若修改 R3，则运行以下命令定位 T3 和 T4 两项关联工作。修订后任务引用自动跟随新 ID。关联来自手工登记的 links，无法自动发现遗漏的语义关系。

    npm run context
    npm run impact -- R3
    npm run kb -- 游戏平衡
    npm run kb -- pixel RPG
    npm run kb -- 无障碍
    npm run doctor

检索按英文词和常用中文别名排序，返回文件路径、行号和片段。查游戏 UI 可先搜 game，结合 knowledge/ui 的颜色、动效、图表和排版表，再按需阅读 knowledge/impeccable 下的适配、审核、交互加固资料。第三方内容为精选文档和数据，未安装其命令执行器、钩子和脚本。来源仓库、固定提交及原文件名见 knowledge/sources.json，许可在 knowledge/licenses。

## 四个 MCP

- frontier 提供 current_context、history、change_impact、knowledge_search。每次查当前记录。
- frontier_memory 使用官方 Memory 服务。启动时根据 journal.jsonl 重建 .local/graph.jsonl，项目配置仅启用读接口。记录更新后重启该服务刷新图谱。
- context7 用于查公开库的最新接口。查询会传给外部服务。仅传库名和公开技术问题，受网络及服务配额影响。
- frontier_ui 使用 Playwright MCP 和独立 Firefox 配置，仅配置本机 3000 端口来源。仅用于可信测试页面。允许来源列表不构成安全隔离。

新机器运行 npm ci --ignore-scripts，再运行 npm run install-browser 安装对应版本的 Firefox。npm run check-tools 检查协议和本地查询。npm run check-tools -- live 额外查询公开 Vue 文档并在空闲的 127.0.0.1:3000 上启动临时测试页，检查无障碍树里的标题，之后关闭。云内层沙箱限制 Firefox 访问 /proc，实测浏览器检查需外层执行权限。未禁用浏览器自身沙箱。

六批开发工具的复现步骤、资料来源和验证边界见 [实验工具](LAB.md)。
