# 自定义 Agent 开发教程

这篇教程会带你从零写一个最小可工作的自定义 Agent。

和 [快速开始](./02_快速开始.md) 的区别是：

- 快速开始只追求跑通
- 本文会把“配置、工具、编排、测试”完整串起来

读完后，你应该知道：

- `QFAConfig` 应该怎么组装
- `QFAOS` 应该怎么实例化
- `@agent.pytool` 怎么注册工具
- `@agent.custom_execute` 里应该怎么写主流程
- `model_ask()` 的最常见用法是什么

## 1. 最终效果

我们要实现一个最小账单助手，它可以：

- 接收用户发来的文本
- 调用一个账单录入工具
- 自动把工具执行结果回给模型
- 最终把回复返回给调用方

## 2. 先准备 imports

```python
from pathlib import Path
import sys
from typing import Annotated

from pydantic import Field

sys.path.append(str(Path(__file__).parent.parent))

from src.qfaos import QFAOS
import src.qfaos.config as Config
from src.domain.orchestration import ExecutionEvent
from src.orchestration_engine.context.execution_context import ExecutionContext
from src.domain.types import Serializable
```

为什么要这些 import：

- `QFAOS`：Agent 主入口
- `Config`：所有公开配置对象入口
- `ExecutionEvent` / `ExecutionContext`：编排处理器的两个入参类型
- `Serializable`：工具返回值的推荐契约
- `Annotated + Field`：为工具参数提供清晰描述

## 3. 第一步：准备配置

我们先用 HTTP 调试模式，原因很简单：本地跑通最快。

```python
channel_cfg = Config.channel.HTTP(
    host="127.0.0.1",
    port=18080,
    route="/send",
    default_user_id="bill-agent-user",
    request_timeout_seconds=120.0,
)

model_cfg = Config.model.LitellmProvider(
    clients=[
        Config.model.litellm.MiniMax(
            model_name="minimax/MiniMax-M2.7",
            api_key="YOUR_API_KEY",
        )
    ]
)

memory_cfg = Config.memory.Memory(
    backend=Config.memory.Backend.InMemory,
)

log_cfg = Config.observability.Jsonl(log_dir="./agent_logs")

tools_cfg = Config.tools.Pytool(enable=False)

config = Config.QFAConfig(
    channel=channel_cfg,
    model=model_cfg,
    memory=memory_cfg,
    observability=log_cfg,
    tools=tools_cfg,
)
```

这里有两个非常重要的点：

- `QFAConfig` 当前字段名是 `model`，不是旧写法里的 `models`
- `MiniMax` 的入口是 `Config.model.litellm.MiniMax(...)`，不是 `Config.model.MiniMax(...)`

## 4. 第二步：实例化 `QFAOS`

```python
agent = QFAOS(config)
```

这一步会完成：

- channel gateway 初始化
- model provider 初始化
- memory / observability 初始化
- 编排层执行上下文准备

但它本身不会开始监听，真正启动要等 `agent.run()`。

## 5. 第三步：注册一个工具

先做一个最小版账单工具：

```python
bills: list[dict[str, Serializable]] = []


@agent.pytool(tool_id="add_bill")
async def add_bill(
    category: Annotated[str, Field(description="账单分类，例如餐饮、交通")],
    amount: Annotated[float, Field(description="账单金额")],
    date: Annotated[str, Field(description="账单日期，格式 YYYY-MM-DD")],
    remark: Annotated[str, Field(description="备注信息")] = "",
) -> Annotated[Serializable, Field(description="录入账单后的结果")]:
    """录入一条账单记录。"""
    bill = {
        "category": category,
        "amount": amount,
        "date": date,
        "remark": remark,
    }
    bills.append(bill)
    return {
        "ok": True,
        "bill": bill,
        "count": len(bills),
    }
```

这个工具示例说明了三件事：

- 用 `@agent.pytool` 装饰器就可以注册工具
- 参数最好都用 `Annotated[..., Field(description=...)]` 提供描述
- 返回值应保持可序列化，避免返回运行期对象

## 6. 第四步：编写主编排逻辑

这是整个 Agent 的核心：

```python
@agent.custom_execute
async def execute(event: ExecutionEvent, ctx: ExecutionContext) -> None:
    if event.type != Config.channel.Event.TextMessage:
        return

    session_ctx = ctx.get_session_ctx(event.logic_id, event.session_id)

    await session_ctx.set_system_prompt(
        "你是一个简洁的账单助手。"
        "当用户要记账时，优先调用 add_bill 工具。"
        "当信息不完整时，先追问缺失字段。"
    )

    model_output = await session_ctx.model_ask(
        model_name="minimax/MiniMax-M2.7",
        prompt=event.payload,
        all_tools=True,
        auto_call=True,
    )

    if model_output.success:
        answer = model_output.content or "处理完成。"
        await session_ctx.send_message(event.channel, answer)
    else:
        await session_ctx.send_message(
            event.channel,
            f"模型执行失败: {model_output.error_message or '未知错误'}",
        )
```

这里的关键流程是：

1. 判断事件是不是文本消息
2. 通过 `ctx.get_session_ctx(...)` 取到当前会话上下文
3. 用 `set_system_prompt()` 注入系统提示词
4. 用 `model_ask()` 调模型
5. 用 `send_message()` 把结果回给当前调用方

## 7. `model_ask()` 这里最容易写错什么

当前实现里：

- `model_ask()` 正常返回的是 `ModelResponse`
- 不是旧教程里那种额外包了一层 `model_response` 的对象
- 常用字段是：`success`、`content`、`tool_calls`、`error_message`

所以上面的正确访问方式是：

```python
if model_output.success:
    answer = model_output.content or "处理完成。"
```

而不是旧写法里的：

```python
# 这是旧写法，当前实现不应再这样使用
# model_output.model_response.success
# model_output.response_text
```

## 8. 第五步：启动运行

```python
if __name__ == "__main__":
    print("HTTP 调试模式已启动: POST http://127.0.0.1:18080/send")
    agent.run()
```

## 9. 第六步：测试它

用 `curl` 发送一条消息：

```bash
curl -X POST http://127.0.0.1:18080/send \
  -H "Content-Type: application/json" \
  -d '{"text": "帮我记一笔账，今天午饭 30 元"}'
```

如果模型判断需要调用 `add_bill`，在 `all_tools=True` 且 `auto_call=True` 时，框架会：

1. 自动执行对应工具
2. 把工具结果再送回模型
3. 把最终回复下发给用户

## 10. 完整示例

下面是一份可以作为起点的完整脚本：

```python
from pathlib import Path
import sys
from typing import Annotated

from pydantic import Field

sys.path.append(str(Path(__file__).parent.parent))

from src.qfaos import QFAOS
import src.qfaos.config as Config
from src.domain.orchestration import ExecutionEvent
from src.orchestration_engine.context.execution_context import ExecutionContext
from src.domain.types import Serializable


bills: list[dict[str, Serializable]] = []

channel_cfg = Config.channel.HTTP(
    host="127.0.0.1",
    port=18080,
    route="/send",
    default_user_id="bill-agent-user",
    request_timeout_seconds=120.0,
)

model_cfg = Config.model.LitellmProvider(
    clients=[
        Config.model.litellm.MiniMax(
            model_name="minimax/MiniMax-M2.7",
            api_key="YOUR_API_KEY",
        )
    ]
)

config = Config.QFAConfig(
    channel=channel_cfg,
    model=model_cfg,
    memory=Config.memory.Memory(
        backend=Config.memory.Backend.InMemory,
    ),
    observability=Config.observability.Jsonl(log_dir="./agent_logs"),
    tools=Config.tools.Pytool(enable=False),
)

agent = QFAOS(config)


@agent.pytool(tool_id="add_bill")
async def add_bill(
    category: Annotated[str, Field(description="账单分类，例如餐饮、交通")],
    amount: Annotated[float, Field(description="账单金额")],
    date: Annotated[str, Field(description="账单日期，格式 YYYY-MM-DD")],
    remark: Annotated[str, Field(description="备注信息")] = "",
) -> Annotated[Serializable, Field(description="录入账单后的结果")]:
    """录入一条账单记录。"""
    bill = {
        "category": category,
        "amount": amount,
        "date": date,
        "remark": remark,
    }
    bills.append(bill)
    return {"ok": True, "bill": bill, "count": len(bills)}


@agent.custom_execute
async def execute(event: ExecutionEvent, ctx: ExecutionContext) -> None:
    if event.type != Config.channel.Event.TextMessage:
        return

    session_ctx = ctx.get_session_ctx(event.logic_id, event.session_id)
    await session_ctx.set_system_prompt(
        "你是一个简洁的账单助手。"
        "当用户要记账时，优先调用 add_bill 工具。"
        "当信息不完整时，先追问缺失字段。"
    )

    model_output = await session_ctx.model_ask(
        model_name="minimax/MiniMax-M2.7",
        prompt=event.payload,
        all_tools=True,
        auto_call=True,
    )

    if model_output.success:
        answer = model_output.content or "处理完成。"
        await session_ctx.send_message(event.channel, answer)
    else:
        await session_ctx.send_message(
            event.channel,
            f"模型执行失败: {model_output.error_message or '未知错误'}",
        )


if __name__ == "__main__":
    agent.run()
```

## 11. 常见错误

- `QFAConfig` 里写成 `models=[...]`：当前真实字段是 `model=...`
- 把 HTTP 请求字段写成 `message`：当前真实字段是 `text`
- 继续按旧结构访问 `model_output.model_response`：当前不应这样写
- 使用 `Config.model.MiniMax(...)`：当前真实入口是 `Config.model.litellm.MiniMax(...)`

## 12. 下一步

- 想细看 channel 配置：看 [Channel 接入与配置](./03_Channel接入与配置.md)
- 想查类和方法签名：看 [API 参考](./05_API参考.md)
- 想看当前限制与边界：看 [常见问题与限制](./06_常见问题与限制.md)
