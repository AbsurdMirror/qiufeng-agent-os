from __future__ import annotations

from collections.abc import Mapping, Sequence
import json
from src.model_provider.litellm.litellm_lib import litellm
from typing import cast

from src.domain.context import ContextBudget
from src.domain.models import (
    AssistantMessage,
    ConversationMessage,
    ContextBlockLike,
    ModelRequest,
    SystemPromptPartLike,
    ToolResultMessage,
    SystemMessage,
    ToolCallRequest,
    UserMessage,
)
from src.domain.errors import ModelTokenOverflowError
from src.domain.types import Serializable


def build_context_budget(
    model_name: str,
    *,
    max_context_tokens: int | None = None,
    reserved_output_tokens: int = 4096,
    trim_ratio: float = 0.75,
) -> ContextBudget:
    """
    根据模型名称和配置构建上下文预算。
    """
    def _resolve_context_window() -> int:
        if isinstance(max_context_tokens, int) and max_context_tokens > 0:
            return max_context_tokens
        try:
            # 尝试从 litellm 获取物理窗口
            entry = cast(object, litellm.model_cost.get(model_name)) # pyright: ignore[reportUnknownMemberType]
            assert isinstance(entry, Mapping)

            value = cast(Mapping[str, object], entry).get("max_tokens")
            if isinstance(value, int) and value > 0:
                return value
            return 128 * 1024  # 默认 128k
        except Exception:
            return 128 * 1024

    max_input = int(_resolve_context_window() * trim_ratio)
    max_input = max(0, max_input - reserved_output_tokens)

    return ContextBudget(
        max_input_tokens=max_input,
        reserved_output_tokens=reserved_output_tokens,
        trim_ratio=trim_ratio,
    )


def build_system_message(model_name: str, content: str) -> SystemMessage:
    """
    构造系统消息，并在创建时直接写入 token_count。
    """
    message = SystemMessage(content=content, token_count=0)
    return SystemMessage(
        content=content,
        token_count=estimate_messages_token_count(model_name, (message,)),
    )


def build_user_message(model_name: str, content: str) -> UserMessage:
    """
    构造用户消息，并在创建时直接写入 token_count。
    """
    message = UserMessage(content=content, token_count=0)
    return UserMessage(
        content=content,
        token_count=estimate_messages_token_count(model_name, (message,)),
    )


def build_assistant_message(
    model_name: str,
    content: str | None,
    tool_calls: tuple[ToolCallRequest, ...] = (),
) -> AssistantMessage:
    """
    构造助手消息，并在创建时直接写入 token_count。
    """
    provisional = AssistantMessage(content=content, tool_calls=tool_calls, token_count=0)
    return AssistantMessage(
        content=content,
        tool_calls=tool_calls,
        token_count=estimate_messages_token_count(model_name, (provisional,)),
    )


def build_tool_result_message(
    model_name: str,
    *,
    call_id: str,
    tool_name: str,
    output: Serializable,
    is_error: bool,
    error_code: str | None,
    error_message: str | None,
    requires_user_approval: bool,
    ticket_id: str | None,
) -> ToolResultMessage:
    """
    构造工具结果消息，并在创建时直接写入 token_count。
    """
    content = json.dumps(output, ensure_ascii=False)
    provisional = ToolResultMessage(
        call_id=call_id,
        tool_name=tool_name,
        content=content,
        output=output,
        is_error=is_error,
        error_code=error_code,
        error_message=error_message,
        requires_user_approval=requires_user_approval,
        ticket_id=ticket_id,
        token_count=0,
    )
    return ToolResultMessage(
        call_id=call_id,
        tool_name=tool_name,
        content=content,
        output=output,
        is_error=is_error,
        error_code=error_code,
        error_message=error_message,
        requires_user_approval=requires_user_approval,
        ticket_id=ticket_id,
        token_count=estimate_messages_token_count(model_name, (provisional,)),
    )


def merge_system_prompt_parts(
    model_name: str,
    parts: Sequence[SystemPromptPartLike],
) -> SystemMessage | None:
    """
    将多个系统提示词片段合并为一条系统消息。
    """
    if not parts:
        return None

    contents = [part.content for part in parts if part.content]
    if not contents:
        return None

    return build_system_message(model_name, "\n\n".join(contents))


def estimate_messages_token_count(
    model_name: str,
    messages: Sequence[ConversationMessage],
) -> int:
    """
    使用 LiteLLM 统一估算消息 token。
    """
    if not messages:
        return 0
    return litellm.token_counter(  # pyright: ignore[reportUnknownMemberType]
        model=model_name,
        messages=[to_provider_message(message) for message in messages],
    )


def estimate_block_token_count(model_name: str, block: ContextBlockLike) -> int:
    """
    按目标模型口径重新估算整个上下文块的 token。

    说明：
    - 块上保存的 `token_count` 主要服务于存储加载。
    - 真正发模型前，仍需按目标模型 tokenizer 复算一次，
      以避免“历史估算模型”和“当前调用模型”不一致带来的漂移。
    """
    return estimate_messages_token_count(model_name, block.messages)


def compact_request_messages(request: ModelRequest) -> tuple[ConversationMessage, ...]:
    """
    在模型层内部对请求执行最终裁剪，并返回扁平消息序列。
    """
    budget = build_context_budget(
        request.model_name,
        reserved_output_tokens=request.max_tokens,
    )
    system_message = merge_system_prompt_parts(request.model_name, request.system_parts)
    current_tokens = 0
    final_messages: list[ConversationMessage] = []

    if system_message is not None:
        current_tokens = system_message.token_count
        if current_tokens > budget.max_input_tokens:
            raise ModelTokenOverflowError(
                f"System message tokens ({current_tokens}) exceed budget ({budget.max_input_tokens})",
                budget=budget.max_input_tokens,
                actual=current_tokens,
            )
        final_messages.append(system_message)

    kept_blocks: list[ContextBlockLike] = []
    for block in reversed(request.context_blocks):
        block_tokens = estimate_block_token_count(request.model_name, block)
        if current_tokens + block_tokens > budget.max_input_tokens:
            break
        current_tokens += block_tokens
        kept_blocks.insert(0, block)

    for block in kept_blocks:
        final_messages.extend(block.messages)
    return tuple(final_messages)


def to_provider_message(message: ConversationMessage) -> dict[str, object]:
    """
    将内部消息对象转换为 LiteLLM 兼容字典。
    """
    if isinstance(message, SystemMessage):
        return {"role": message.role, "content": message.content}
    if isinstance(message, UserMessage):
        return {"role": message.role, "content": message.content}
    if isinstance(message, AssistantMessage):
        payload: dict[str, object] = {
            "role": message.role,
            "content": message.content or "",
        }
        if message.tool_calls:
            payload["tool_calls"] = [
                {
                    "id": tool_call.call_id,
                    "type": "function",
                    "function": {
                        "name": tool_call.tool_name,
                        "arguments": json.dumps(dict(tool_call.arguments), ensure_ascii=False),
                    },
                }
                for tool_call in message.tool_calls
            ]
        return payload

    return {
        "role": message.role,
        "content": message.content,
        "tool_call_id": message.call_id,
        "name": message.tool_name,
    }
