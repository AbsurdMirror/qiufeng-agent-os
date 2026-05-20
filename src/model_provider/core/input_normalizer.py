from collections.abc import Callable, Sequence
import json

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


def build_system_message(
    model_name: str, 
    content: str,
    token_estimator: Callable[[str, Sequence[ConversationMessage]], int],
) -> SystemMessage:
    """
    构造系统消息，并在创建时直接写入 token_count。
    """
    message = SystemMessage(content=content, token_count=0)
    return SystemMessage(
        content=content,
        token_count=token_estimator(model_name, (message,)),
    )


def build_user_message(
    model_name: str, 
    content: str,
    token_estimator: Callable[[str, Sequence[ConversationMessage]], int],
) -> UserMessage:
    """
    构造用户消息，并在创建时直接写入 token_count。
    """
    message = UserMessage(content=content, token_count=0)
    return UserMessage(
        content=content,
        token_count=token_estimator(model_name, (message,)),
    )


def build_assistant_message(
    model_name: str,
    content: str | None,
    tool_calls: tuple[ToolCallRequest, ...] = (),
    reasoning_content: str | None = None,
    token_estimator: Callable[[str, Sequence[ConversationMessage]], int] | None = None,
) -> AssistantMessage:
    """
    构造助手消息，并在创建时直接写入 token_count。
    """
    provisional = AssistantMessage(
        content=content,
        tool_calls=tool_calls,
        reasoning_content=reasoning_content,
        token_count=0,
    )
    token_count = 0
    if token_estimator is not None:
        token_count = token_estimator(model_name, (provisional,))
        
    return AssistantMessage(
        content=content,
        tool_calls=tool_calls,
        reasoning_content=reasoning_content,
        token_count=token_count,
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
    token_estimator: Callable[[str, Sequence[ConversationMessage]], int],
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
        token_count=token_estimator(model_name, (provisional,)),
    )


def merge_system_prompt_parts(
    model_name: str,
    parts: Sequence[SystemPromptPartLike],
    token_estimator: Callable[[str, Sequence[ConversationMessage]], int],
) -> SystemMessage | None:
    """
    将多个系统提示词片段合并为一条系统消息。
    """
    if not parts:
        return None

    contents = [part.content for part in parts if part.content]
    if not contents:
        return None

    return build_system_message(model_name, "\n\n".join(contents), token_estimator)


def compact_request_messages(
    request: ModelRequest,
    *,
    budget: ContextBudget,
    token_estimator: Callable[[str, Sequence[ConversationMessage]], int],
) -> tuple[ConversationMessage, ...]:
    """
    在模型层内部对请求执行最终裁剪，并返回扁平消息序列。
    """
    system_message = merge_system_prompt_parts(
        request.model_name, 
        request.system_parts,
        token_estimator,
    )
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
        block_tokens = token_estimator(request.model_name, block.messages)
        if current_tokens + block_tokens > budget.max_input_tokens:
            break
        current_tokens += block_tokens
        kept_blocks.insert(0, block)

    for block in kept_blocks:
        final_messages.extend(block.messages)
    return tuple(final_messages)
