## Model推理与工具调用拦截最佳实践

`model_ask` 是 QFAOS 中最核心的 API，它不仅负责发起大模型推理，还内置了自动工具调用循环、上下文管理和拦截机制。为了确保复杂业务场景下的稳定性，建议遵循以下实践规范。

### 1. 基础用法与自动循环

默认情况下，`model_ask` 会自动处理模型发起的工具调用，并将结果反馈给模型，直到获得最终文本回答。

```python
# 简单调用：允许所有工具参与，自动循环
response = await session_ctx.model_ask(
    model_name="gpt-4o",
    prompt="帮我查一下北京的天气并发送邮件给张三",
    all_tools=True
)
print(response.content)
```

---

### 2. 工具调用拦截 (Interceptor)

在涉及敏感操作（如扣费、删除数据、修改 Agent 状态）时，建议使用 `tool_call_interceptor`。

**核心作用**：
- **安全拦截**：在工具执行前请求用户确认。
- **状态同步**：在工具执行前/后修改 Agent 的内部状态。
- **动态调优**：拦截后，可以根据工具调用计划决定是否需要切换更强大的模型来处理后续逻辑。

**拦截与切换模型示例**：
```python
def my_interceptor(tool_calls):
    # 如果发现模型想调用“转账”工具，拦截它
    for call in tool_calls:
        if call.tool_name == "transfer_money":
            return False  # 返回 False 将停止 model_ask 的自动循环
    return True

# 第一次调用，使用较便宜的模型
res = await session_ctx.model_ask(
    model_name="gpt-4o-mini",
    prompt="我要给李四转账100元",
    tool_call_interceptor=my_interceptor
)

if res.is_pytool_call:
    # 逻辑被拦截了，此时我们可以手动处理
    # 例如：切换到更安全的模型来处理支付确认
    confirm_res = await session_ctx.model_ask(
        model_name="gpt-4o",  # 切换到更强大的模型
        prompt=(tool_results, "用户已确认，请继续执行转账")
    )
```

---

### 3. 手动执行工具函数

如果你选择拦截自动循环并自行执行工具，推荐使用 `session_ctx.call_pytool()` 接口。

**优势**：
- **安全一致性**：会自动处理安全原语（Security Primitive）的票据校验。
- **结构标准化**：返回符合规范的 `ToolExecutionResult` 对象。

```python
for call in res.tool_calls:
    # 使用官方接口执行
    result = await session_ctx.call_pytool(model_name="gpt-4o", tool_call=call)
    # result.tool_message 已经包含了符合模型要求的响应格式
```

---

### 4. 手动提交工具结果的规范 (重要)

当你自行执行完工具并准备再次调用 `model_ask` 时，必须遵守以下规范：

1.  **工具响应优先**：`prompt` 参数的第一位必须是工具执行结果。这是因为之前的 `AssistantMessage`（包含工具调用请求）已经进入了上下文历史，根据 LLM 协议规范（如 OpenAI），其后必须紧跟对应的 `tool` 消息。
2.  **避免格式报错**：如果历史末尾是工具请求，但新的调用只传了 `user_text`，某些模型会因为“消息流格式错误”直接抛出异常。

**推荐写法**：
```python
# 正确：将工具结果列表作为 prompt 的第一部分
await session_ctx.model_ask(
    model_name="gpt-4o",
    prompt=(tool_results, "这是工具执行的结果，请据此回答")
)
```

---

### 5. 常见问题预警

- **Warning**: 如果 `model_ask` 检测到上下文末尾存在待响应的工具请求，但本次调用未提供 `tool_results`，系统会打印警告。
- **Error**: 如果提交的工具结果与历史中的请求 ID 不匹配，系统将报错，以防止上下文串扰。
