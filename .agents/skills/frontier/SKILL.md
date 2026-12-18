---
name: frontier
description: 继续 Frontier AI 网游开发、接收中途需求、核对版本决策和记录交接时使用。
---
1. 读 current_context 或执行 npm run context，再用 git status 和 git log -3 核对交付现场。记录矛盾时优先看用户最新明确要求。
2. 先判断新消息是提问、提议、约束还是替换了原目标。提问不自动变更目标。修订时查 history 或 git log -p -- journal.jsonl，列出受影响的界面、存档、测试和费用；保留未被替换的要求。
3. 用 npm run context -- '{"id":"T9","kind":"task","note":"示例"}' 追加，换成未使用的 ID。替换时加 replaces 指向当前 ID，完成任务时再加 done:true 并在 note 写明验证证据。仅记录必要摘要，不保存凭据、原始对话或玩家提示。
4. 交付前运行 npm test 和 npm run doctor。复查当前要求，写下已验证内容、风险和下一步。未通过的测试或未接通的外部服务不可标记完成。
