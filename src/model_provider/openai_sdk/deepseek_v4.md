# 对话补全 (Chat Completion) - DeepSeek API

**接口地址**: `POST https://api.deepseek.com/chat/completions`

根据输入的上下文，来让模型补全对话内容。

## Request (请求参数)

- **Content-Type**: `application/json`

### Body

**messages** (object[], required)
对话的消息列表。
- **system**:
  - `content` (string, required): system 消息的内容。
  - `role` (string, required): `system`。
  - `name` (string, optional): 参与者名称。
- **user**:
  - `content` (string, required): user 消息的内容。
  - `role` (string, required): `user`。
  - `name` (string, optional): 参与者名称。
- **assistant**:
  - `content` (string, nullable, required): assistant 消息的内容。
  - `role` (string, required): `assistant`。
  - `name` (string, optional): 参与者名称。
  - `prefix` (bool, optional): (Beta) 强制模型以此内容开始。需设置 `base_url="https://api.deepseek.com/beta"`。
  - `reasoning_content` (string, nullable, optional): (Beta) 思维链内容输入。
- **tool**:
  - `role` (string, required): `tool`。
  - `content` (string, required): tool 消息的内容。
  - `tool_call_id` (string, required): 响应的 tool call ID。

**model** (string, required)
使用的模型 ID。可能的值: `deepseek-v4-flash`, `deepseek-v4-pro`。

**thinking** (object, nullable)
控制思考模式与非思考模式的转换。
- `type` (string): `enabled` 或 `disabled` (默认 `enabled`)。
- `reasoning_effort` (string): 推理强度。`high`, `max`。

**frequency_penalty** (number, nullable, default: 0)
介于 -2.0 和 2.0 之间。降低模型重复相同内容的可能性。

**max_tokens** (integer, nullable)
限制生成 completion 的最大 token 数。

**presence_penalty** (number, nullable, default: 0)
介于 -2.0 和 2.0 之间。增加模型谈论新主题的可能性。

**response_format** (object, nullable)
指定输出格式。
- `type` (string): `text` 或 `json_object`。

**stop** (string or array, nullable)
停止生成的 token 序列。

**stream** (boolean, nullable)
是否流式发送消息。

**stream_options** (object, nullable)
流式输出相关选项。
- `include_usage` (boolean): 是否在流式结束前包含用量统计。

**temperature** (number, nullable, default: 1)
采样温度，介于 0 和 2 之间。

**top_p** (number, nullable, default: 1)
核采样。

**tools** (object[], nullable)
模型可能调用的工具列表（目前仅支持 function）。
- `type`: `function`
- `function`:
  - `name` (string, required)
  - `description` (string)
  - `parameters` (object)
  - `strict` (boolean, default: false)

**tool_choice** (string or object, nullable)
控制模型调用 tool 的行为。`none`, `auto`, `required` 或特定 function。

**logprobs** (boolean, nullable)
是否返回 token 的对数概率。

**top_logprobs** (integer, nullable)
指定返回 top N 的 token 对数概率。

## Responses (响应参数)

### 200 (No streaming) - OK, 返回一个 chat completion 对象

**id** (string, required)
唯一标识符。

**choices** (object[], required)
- `finish_reason` (string, required): `stop`, `length`, `content_filter`, `tool_calls`, `insufficient_system_resource`。
- `index` (integer, required)
- `message` (object, required):
  - `content` (string, nullable, required)
  - `reasoning_content` (string, nullable): 推理内容。
  - `role` (string, required): `assistant`。
  - `tool_calls` (object[]):
    - `id`, `type`, `function` (`name`, `arguments`)
- `logprobs` (object, nullable, required)

**created** (integer, required)
Unix 时间戳。

**model** (string, required)
生成该 completion 的模型名。

**system_fingerprint** (string, required)
后端配置指纹。

**object** (string, required)
其值为 `chat.completion`。

**usage** (object)
- `completion_tokens`, `prompt_tokens`, `prompt_cache_hit_tokens`, `prompt_cache_miss_tokens`, `total_tokens`
- `completion_tokens_details`: `reasoning_tokens` (推理 token 数量)

### 200 (Streaming) - OK, 返回流式输出

**id** (string, required)
唯一标识符。

**choices** (object[], required)
- `delta` (object, required):
  - `content`, `reasoning_content`, `role`
- `finish_reason` (string, nullable)
- `index` (integer, required)
- `logprobs` (object, nullable)
