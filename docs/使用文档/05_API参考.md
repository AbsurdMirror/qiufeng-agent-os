# API 参考

这篇文档面向“查手册”的读者。

适合你：

- 已经知道自己要用什么能力
- 只想确认字段、默认值、方法签名和返回语义
- 不想从教程里翻信息

如果你还没跑通过最小示例，建议先看 [快速开始](./02_快速开始.md)。

## 1. `QFAConfig`

`QFAConfig` 是 SDK 的总配置入口。

```python
class QFAConfig:
    def __init__(
        self,
        channel: channel.Feishu | channel.HTTP | channel.CLI,
        model: model.LitellmProvider | model.OpenaiSdkProvider,
        memory: memory.Memory,
        observability: observability.Jsonl,
        tools: tools.Pytool,
    ): ...
```

一级字段：

| 字段 | 类型 | 必填 | 说明 |
| :--- | :--- | :---: | :--- |
| `channel` | `channel.Feishu \| channel.HTTP \| channel.CLI` | 是 | 渠道配置入口 |
| `model` | `model.LitellmProvider \| model.OpenaiSdkProvider` | 是 | 模型 provider 配置入口 |
| `memory` | `memory.Memory` | 是 | 记忆与上下文加载配置 |
| `observability` | `observability.Jsonl` | 是 | 日志与观测配置 |
| `tools` | `tools.Pytool` | 是 | 内置工具开关 |

使用时要注意：

- 当前真实字段名是 `model`，不是旧写法 `models`
- `QFAConfig` 是手写聚合对象，不是 `BaseModel`
- `channel` 的类型签名虽然包含 `CLI`，但当前实现会在 `QFAOS` 初始化时拒绝它

## 2. `QFAConfig.model`

### 2.1 `LitellmProvider`

```python
class LitellmProvider(BaseModel):
    clients: list[litellm.MiniMax | litellm.Custom]
```

常用的 client 是 `Config.model.litellm.MiniMax(...)`：

| 字段 | 类型 | 默认值 | 说明 |
| :--- | :--- | :--- | :--- |
| `model_name` | `str` | - | 模型名 |
| `api_key` | `str` | - | API Key |
| `base_url` | `str` | `"https://api.minimax.chat/v1"` | 请求基地址 |
| `cfg` | `LitellmMinimaxConfig` | `LitellmMinimaxConfig()` | 默认生成配置 |

`LitellmMinimaxConfig` 字段：

- `temperature=0.0`
- `top_p=1.0`
- `max_tokens=4096`
- `max_retries=3`

`Config.model.litellm.Custom(...)` 额外支持：

- `max_tokens=204800`
- `input_cost_per_token=0.0`
- `output_cost_per_token=0.0`

### 2.2 `OpenaiSdkProvider`

```python
class OpenaiSdkProvider(BaseModel):
    clients: list[openai_sdk.Client | openai_sdk.DeepSeekClient]
```

`openai_sdk.Client` 常用字段：

- `model_name`
- `api_key`
- `base_url=None`
- `organization=None`
- `project=None`
- `cfg=OpenaiSdkClientConfig()`

`OpenaiSdkClientConfig` 常用字段：

- `temperature=0.0`
- `top_p=1.0`
- `max_tokens=4096`
- `max_retries=3`
- `max_context_tokens=None`
- `reserved_output_tokens=4096`
- `trim_ratio=0.75`

`openai_sdk.DeepSeekClient` 在此基础上提供 DeepSeek 专属配置，常用扩展字段包括：

- `thinking`
- `frequency_penalty`
- `presence_penalty`
- `response_format_type`
- `stop`
- `tool_choice`
- `logprobs`
- `top_logprobs`

何时看这部分：

- 你在选 provider 或模型
- 你想覆盖默认生成配置
- 你需要确认某个模型配置类是否支持特定字段

## 3. `QFAConfig.memory`

`Config.memory.Memory` 用于控制记忆后端和上下文加载上限。

| 字段 | 类型 | 默认值 | 说明 |
| :--- | :--- | :--- | :--- |
| `backend` | `Backend` | - | `in_memory` / `redis` / `jsonl` |
| `redis_url` | `str \| None` | `None` | Redis 地址 |
| `jsonl_storage_dir` | `str` | `".storage"` | JSONL 存储目录 |
| `load_context_token_count` | `int` | `1000000` | 初始化运行时上下文时允许加载的最大历史 token 数 |

注意：

- `load_context_token_count` 不是模型单次输出上限
- 它表示运行时上下文工作集的历史加载上限

## 4. `QFAConfig.observability`

`Config.observability.Jsonl` 控制本地 JSONL 日志输出：

| 字段 | 类型 | 默认值 | 说明 |
| :--- | :--- | :--- | :--- |
| `log_dir` | `str` | `"logs"` | 日志目录 |
| `max_bytes` | `int` | `10485760` | 单文件最大字节数 |
| `backup_count` | `int` | `5` | 轮转备份数量 |

## 5. `QFAConfig.tools`

`Config.tools.Pytool` 当前只有一个开关字段：

| 字段 | 类型 | 默认值 | 说明 |
| :--- | :--- | :--- | :--- |
| `enable` | `bool` | `False` | 是否启用全部内置工具 |

## 6. `QFAOS`

`QFAOS` 是 SDK 主入口。

直接导出的对象包括：

- `QFAOS`
- `qfaos_pytool`
- `QFAError`
- `QFAInvalidConfigError`
- `QFAUnsupportedChannelError`
- `QFAUnsupportedModelError`

### 6.1 初始化

```python
agent = QFAOS(config)
```

初始化阶段会组装：

- observability
- storage memory
- model provider
- skill hub
- channel gateway
- `ExecutionContext`
- `SimpleOrchestrator`
- orchestration engine

当前限制：

- `Config.channel.CLI` 会在这里被拒绝
- 默认逻辑 ID 固定为 `default_logic`
- 默认模型名来自 `config.model.clients[0].model_name`

### 6.2 `pytool()`

推荐的装饰即注册接口：

```python
@agent.pytool(tool_id="get_weather", domain="tool")
async def get_weather(city: str) -> str:
    ...
```

用途：

- 把 Python 函数注册成模型可调用工具
- 自动生成能力描述
- 注册到 capability hub

### 6.3 `register_pytool_instance()`

当你把多个工具组织成一个类时使用：

```python
agent.register_pytool_instance(instance)
```

### 6.4 `register_pytool()`

注册已经被 `@qfaos_pytool` 打过标记的函数：

```python
agent.register_pytool(func)
```

如果函数没有 `__qfa_capability__` 标记，会抛 `QFAInvalidConfigError`。

### 6.5 `custom_execute()`

注册主编排逻辑：

```python
@agent.custom_execute
async def execute(event: ExecutionEvent, ctx: ExecutionContext) -> None:
    ...
```

这是业务逻辑的主入口。

### 6.6 `set_session_id_resolver()`

用于自定义会话切分规则：

```python
agent.set_session_id_resolver(resolver)
```

其中 `resolver` 的签名是：

```python
Callable[[UniversalEvent, str], str]
```

默认规则：

```python
event.platform.value + "__::__" + event.actor_id + "__::__" + logic_id
```

### 6.7 `register_security_primitive()`

注册安全原语，适合对敏感动作增加审批或策略判断。

### 6.8 `delete_actor()` / `delete_session()`

- `delete_actor(logic_id)`：按当前公开签名，只接收 `logic_id`
- `delete_session(logic_id, session_id)`：删除指定会话历史

### 6.9 `primitives`

`agent.primitives` 返回安全原语命名空间对象。

### 6.10 `run()`

```python
agent.run()
```

它会启动编排引擎并阻塞运行。

## 7. `ExecutionContext`

`ExecutionContext` 是事件级上下文门面，最重要的方法是：

```python
session_ctx = ctx.get_session_ctx(event.logic_id, event.session_id)
```

说明：

- 返回 `SessionExecutionContext`
- 如果找不到对应上下文，会抛 `ValueError`

## 8. `SessionExecutionContext`

这是你在业务逻辑里最常用的对象。

常用属性：

- `event`：当前统一事件对象 `UniversalEvent`
- `logic_id`：当前逻辑 ID
- `state`：当前会话的可变状态字典

常用方法：

### 8.1 记忆相关

- `get_history_blocks()`：获取当前历史块视图
- `append_context_block(block)`：向 `new_blocks` 追加上下文块
- `set_system_prompt(content, source="base_prompt")`
- `clear_history()`
- `persist_memory()`：把 `system_parts` 和 `new_blocks` 写回存储层

### 8.2 模型相关

- `set_model_config(model_name, config) -> bool`
- `model_ask(...)`
- `call_pytool(model_name, tool_call, ticket_id=None)`

`model_ask()` 当前签名核心参数包括：

- `model_name`
- `prompt`
- `output_model`
- `ability_ids`
- `all_tools`
- `auto_call`
- `max_iterations`
- `after_tool_call`

当前返回语义：

- 正常情况下返回 `ModelResponse`
- 如果 `after_tool_call` 要求工具后提前停止，则返回 `list[ToolExecutionResult]`

### 8.3 I/O 相关

- `send_message(_channel, text) -> bool`
- `send_feishu_card_message(template_id, template_variable) -> bool`
- `download_image(file_id) -> str`

说明：

- `send_message()` 的 `_channel` 参数当前更像兼容接口，真实发送目标仍取决于当前上下文绑定事件
- `download_image()` 在 HTTP 调试模式下不可用

### 8.4 可观测性

- `record(event_name, payload, level="INFO")`

## 9. `RuntimeContext`

`RuntimeContext` 是运行时纯数据容器，主要字段包括：

- `trace_id`
- `logic_id`
- `session_id`
- `load_context_token_count`
- `event`
- `memory`
- `state`
- `model_configs`

常用方法：

- `get_state(key, default=None)`
- `set_state(key, value)`
- `snapshot()`

注意：

- `snapshot()` 当前会复制 `state`
- 但 `memory` 仍然是原对象引用，不应把它理解成“所有字段深拷贝”

## 10. 什么时候你应该离开这篇文档

- 想看接入和请求示例：去 [Channel 接入与配置](./03_Channel接入与配置.md)
- 想从头做一个完整 Agent：去 [自定义 Agent 开发教程](./04_自定义Agent开发教程.md)
- 想看限制与坑：去 [常见问题与限制](./06_常见问题与限制.md)
