# Channel 接入与配置

这篇文档专门讲两件事：

- QFAOS 当前支持哪些 channel
- 各个 channel 应该怎么配置、怎么接、会表现成什么样

当前可用的 channel 有：

- `HTTP`：本地调试优先使用
- `Feishu`：正式飞书接入使用

当前 `CLI` 仍在类型系统中保留，但 `QFAOS` 初始化阶段会直接拒绝该配置。

## 1. 什么时候选哪个 channel

- 只想本地联调、快速验证 Agent：选 `HTTP`
- 需要接入飞书消息、卡片、图片下载：选 `Feishu`
- 还在摸索阶段：先用 `HTTP`，跑通后再切换飞书

## 2. HTTP 调试模式

`Config.channel.HTTP` 对应本地 HTTP 调试服务。

### 2.1 配置字段

| 字段 | 类型 | 默认值 | 说明 |
| :--- | :--- | :--- | :--- |
| `host` | `str` | `"127.0.0.1"` | 本地监听地址 |
| `port` | `int` | `18080` | 本地监听端口，范围 `[1, 65535]` |
| `route` | `str` | `"/send"` | 接收消息的路由 |
| `default_user_id` | `str` | `"local-debug-user"` | 未显式传 `user_id` 时使用的默认调试用户 ID |
| `request_timeout_seconds` | `float` | `60.0` | 单次请求处理超时，要求大于 `0` |

示例：

```python
channel_cfg = Config.channel.HTTP(
    host="127.0.0.1",
    port=18080,
    route="/send",
    default_user_id="debug-user",
    request_timeout_seconds=60.0,
)
```

### 2.2 `route` 的规范化规则

`route` 会自动做清洗：

- 去掉首尾空白
- 若不以 `/` 开头，会自动补上 `/`
- 非根路径时会移除结尾的 `/`
- 空字符串会直接报错

例如：

- `"send"` 会变成 `"/send"`
- `"/send/"` 会变成 `"/send"`

### 2.3 HTTP 请求体

当前 HTTP 调试请求体对应内部模型 `HTTPDebugRequest`：

```json
{
  "text": "发送给 Agent 的文本内容",
  "user_id": "可选，调试用户 ID",
  "session_id": "可选，显式会话 ID",
  "conversation_id": "可选，调试会话容器 ID"
}
```

字段说明：

- `text`：必填，不能为空
- `user_id`：可选
- `session_id`：可选
- `conversation_id`：可选

典型请求：

```bash
curl -X POST http://127.0.0.1:18080/send \
  -H "Content-Type: application/json" \
  -d '{"text": "帮我记一笔账，午饭 30 元"}'
```

### 2.4 HTTP 响应体

成功时：

```json
{
  "ok": true,
  "trace_id": "trace-xxx",
  "session_id": "default-session",
  "messages": [
    "记录成功"
  ],
  "message_count": 1,
  "event_id": "http-event-xxx",
  "debug": {
    "channel": "http"
  }
}
```

常见失败：

- HTTP 400：请求体非法或缺少 `text`
- HTTP 504：处理超时，错误码是 `request_timeout`
- HTTP 500：业务内部异常

补充说明：

- 当前成功响应里的 `session_id` 是请求缓冲区里回填出来的标识
- 它通常等于请求中的 `session_id`，若请求没传，通常会退回到 `default-session`
- 不应把它理解成“自定义 `session_id resolver` 之后最终上下文键”的严格回显

### 2.5 HTTP 下的会话语义

HTTP 调试请求会被转换成统一事件，内部会构造：

- `platform_user_id = (payload.session_id or "default-session") + "__::__" + (payload.user_id or default_user_id)`
- `conversation_id = payload.conversation_id or payload.session_id or "no-chat-id"`
- `actor_id = platform_user_id + "__::__" + conversation_id + "__::__" + event_id + "__::__" + message_id`

默认的 `session_id resolver` 再基于 `event.platform.value + "__::__" + event.actor_id + "__::__" + logic_id` 生成最终会话键。

如果你准备自定义上下文隔离策略，请同时阅读 [API 参考](./05_API参考.md) 中的 `set_session_id_resolver()` 说明。

### 2.6 HTTP 模式的限制

- 当前只支持文本回复
- 当前不支持图片下载，调用 `download_image()` 会抛 `NotImplementedError`
- `request_timeout_seconds` 只影响 HTTP 调试请求处理超时，不代表底层模型 SDK 的网络超时

## 3. 飞书模式

`Config.channel.Feishu` 负责飞书接入，支持两种模式：

- `Mode.LongConnection`
- `Mode.Webhook`

### 3.1 配置字段

| 字段 | 类型 | 默认值 | 说明 |
| :--- | :--- | :--- | :--- |
| `app_id` | `str` | - | 飞书应用 App ID |
| `app_secret` | `str` | - | 飞书应用 App Secret |
| `mode` | `Mode` | - | 运行模式：`long_connection` 或 `webhook` |
| `verify_token` | `str \| None` | `None` | 事件校验 token |
| `encrypt_key` | `str \| None` | `None` | 事件加密 key |

示例：

```python
channel_cfg = Config.channel.Feishu(
    app_id="YOUR_FEISHU_APP_ID",
    app_secret="YOUR_FEISHU_APP_SECRET",
    mode=Config.channel.feishu.Mode.LongConnection,
)
```

### 3.2 空字符串处理

`verify_token` 和 `encrypt_key` 如果传入空字符串，会被归一化成 `None`。

### 3.3 `LongConnection` 模式

适合：

- 希望通过飞书官方 WebSocket 长连接收消息
- 不想自己处理公开 Webhook 回调入口

行为特点：

- 不向外暴露业务 HTTP 回调路由
- 启动时会创建飞书事件分发器与 WebSocket 客户端
- `app_id` / `app_secret` 同时用于接收链路和发送链路

### 3.4 `Webhook` 模式

适合：

- 你已经准备好以 Webhook 方式接飞书事件
- 希望把消息接收接入现有 Web 入口

行为特点：

- 顶层请求既可能是 URL 验证挑战，也可能是真实消息事件
- 底层依赖 Web 容器接收飞书推送
- `verify_token` / `encrypt_key` 主要属于事件接入链路配置，不是业务处理函数本身直接消费的字段

### 3.5 飞书能力边界

当前飞书链路支持：

- 文本消息收发
- 卡片消息发送
- 图片下载

当前显式支持的消息类型：

- `text`
- `image`

其他消息类型若未额外处理，会在解析阶段报不支持。

## 4. 选型建议

- 本地调试：优先 `HTTP`
- 飞书正式接入：使用 `Feishu`
- 还在验证 `custom_execute` 与工具逻辑：先 `HTTP`
- 需要飞书卡片或图片下载：用 `Feishu`

## 5. 下一步看什么

- 想直接开发一个完整 Agent：看 [自定义 Agent 开发教程](./04_自定义Agent开发教程.md)
- 想查 `QFAConfig`、`QFAOS` 和执行上下文：看 [API 参考](./05_API参考.md)
- 想看限制和常见坑：看 [常见问题与限制](./06_常见问题与限制.md)
