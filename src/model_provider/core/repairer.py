from src.domain.models import (
    ModelRequest,
    ModelResponse,
    AssistantMessage,
    ModelRepairStrategy,
    ModelErrorCode,
    UserMessage,
    ContextBlockLike,
)
from src.domain.context import ContextBlock


class ModelRepairBlock:
    """内部追踪结构，用于记录嵌套修复过程。"""

    error_code: ModelErrorCode | str
    strategies: list[tuple[ModelRepairStrategy, int]]
    steps: "list[ContextBlockLike | ModelRepairBlock]"

    def __init__(
        self,
        error_code: ModelErrorCode | str,
        strategies: list[tuple[ModelRepairStrategy, int]],
    ) -> None:
        self.error_code = error_code
        self.strategies = strategies
        self.steps = []

    def resolve_strategy(self, total_attempt: int) -> ModelRepairStrategy | None:
        """根据当前的尝试总次数，解析出当前应该执行的具体策略。"""
        current_sum = 0
        for strategy, max_attempts in self.strategies:
            current_sum += max_attempts
            if total_attempt <= current_sum:
                return strategy
        return None

    def flatten(self) -> list[ContextBlockLike]:
        """递归展开所有步骤，返回扁平的上下文块列表。"""
        result: list[ContextBlockLike] = []
        for step in self.steps:
            if isinstance(step, ModelRepairBlock):
                result.extend(step.flatten())
            else:
                result.append(step)
        return result


class BaseModelRepairer:
    """模型层错误自动修复机制基类。"""

    def repair(
        self, 
        strategy: ModelRepairStrategy, 
        request: ModelRequest, 
        response: ModelResponse,
        history: list[tuple[ModelErrorCode | str, ModelRepairStrategy]]
    ) -> list[ContextBlockLike]:
        """执行修复策略，并自动注入历史经验总结块。"""
        new_blocks: list[ContextBlockLike] = []
        
        # 1. 注入历史经验总结块（如果有历史记录）放在最前面作为约束背景
        if history:
            experience_block = self._summarize_history_experience(request.trace_id, history)
            if experience_block:
                new_blocks.append(experience_block)
        
        # 2. 调用具体的修复策略函数作为最终指令
        if strategy == ModelRepairStrategy.RETRY:
            new_blocks.extend(self.repair_retry(request, response))
        elif strategy == ModelRepairStrategy.CONTINUE:
            new_blocks.extend(self.repair_continue(request, response))
        elif strategy == ModelRepairStrategy.TOOL_CALL_ERROR_PROMPT:
            new_blocks.extend(self.repair_tool_call_error_prompt(request, response))
        elif strategy == ModelRepairStrategy.OUTPUT_SCHEMA_ERROR_PROMPT:
            new_blocks.extend(self.repair_output_schema_error_prompt(request, response))
        else:
            new_blocks.extend(self.repair_none(request, response))
                
        return new_blocks

    def _summarize_history_experience(
        self, 
        trace_id: str,
        history: list[tuple[ModelErrorCode | str, ModelRepairStrategy]]
    ) -> ContextBlockLike | None:
        """根据修复历史生成经验总结提示词块。"""
        if not history:
            return None
            
        lines = [f"当前为第 {len(history) + 1} 次修复尝试。以下是历史尝试记录："]
        for i, (error, strategy) in enumerate(history):
            lines.append(f"{i+1}. 你犯了 '{error}' 错误，我采用了 '{strategy}' 策略指导你。")
        
        lines.append("请吸取以上历史经验，避免重复错误，按照最新策略重新回答：")
        
        experience_text = "\n".join(lines)
        user_message = UserMessage(content=experience_text, token_count=0)
        
        return ContextBlock.message_block(
            source="repair_experience",
            trace_id=trace_id,
            iteration=len(history),
            message=user_message,
        )

    def repair_retry(self, request: ModelRequest, response: ModelResponse) -> list[ContextBlockLike]:
        """重试策略：默认不增加新块。"""
        del request, response
        return []

    def repair_continue(self, request: ModelRequest, response: ModelResponse) -> list[ContextBlockLike]:
        """继续输出策略：将已输出内容作为助手消息放入上下文。"""
        if not response.content:
            return []

        assistant_message = AssistantMessage(
            content=response.content,
            token_count=0,
            tool_calls=(),
            reasoning_content=response.reasoning_content,
        )
        
        partial_block = ContextBlock.message_block(
            source="partial_continue",
            trace_id=request.trace_id,
            iteration=0,
            message=assistant_message,
        )
        return [partial_block]

    def repair_output_schema_error_prompt(self, request: ModelRequest, response: ModelResponse) -> list[ContextBlockLike]:
        """输出 Schema 解析出错的修复提示策略。"""
        error_msg = response.error_message or "未知的 Schema 校验错误"
        user_message = UserMessage(
            content=f"你的回答不符合预定义的 JSON Schema 格式。错误详情：{error_msg}。请严格按照要求的格式重新输出。",
            token_count=0
        )
        return [ContextBlock.message_block(
            source="repair_schema_prompt",
            trace_id=request.trace_id,
            iteration=0,
            message=user_message,
        )]

    def repair_tool_call_error_prompt(self, request: ModelRequest, response: ModelResponse) -> list[ContextBlockLike]:
        """工具调用解析出错的修复提示策略。"""
        error_msg = response.error_message or "未知的工具调用解析错误"
        user_message = UserMessage(
            content=f"你发起的工具调用格式有误，无法解析。错误详情：{error_msg}。请检查参数格式并重新发起正确的调用。",
            token_count=0
        )
        return [ContextBlock.message_block(
            source="repair_tool_prompt",
            trace_id=request.trace_id,
            iteration=0,
            message=user_message,
        )]

    def repair_output_schema_error(self, request: ModelRequest, response: ModelResponse) -> list[ContextBlockLike]:
        """输出 Schema 解析出错的修复函数。"""
        del request, response
        return []

    def repair_tool_call_parse_error(self, request: ModelRequest, response: ModelResponse) -> list[ContextBlockLike]:
        """工具调用解析出错的修复函数。"""
        del request, response
        return []

    def repair_none(self, request: ModelRequest, response: ModelResponse) -> list[ContextBlockLike]:
        """无修复策略。"""
        del request, response
        return []

    def repair_unknown_error(self, request: ModelRequest, response: ModelResponse) -> list[ContextBlockLike]:
        """未知错误修复函数。"""
        del request, response
        return []
