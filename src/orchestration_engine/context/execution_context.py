from collections.abc import Mapping
from src.skill_hub.exports import SkillHubExports
from src.channel_gateway.exports import ChannelGatewayExports
from src.domain.capabilities import CapabilityDescription, CapabilityRequest, CapabilityResult
from src.domain.context import ContextBlock, SystemPromptPart, SystemPromptPartSource
from src.domain.events import UniversalEvent
from src.domain.errors import format_user_facing_error
from src.domain.models import ModelMessage, ModelResponse, ParsedToolCall
from src.domain.orchestration import (
    ModelExecutionOutput,
    ToolExecutionResult,
)
from src.domain.responses import FeishuReplyCard, ReplyText
from src.domain.translators.schema_translator import SchemaTranslator
from src.domain.types import Serializable
from src.observability_hub.exports import ObservabilityHubExports
from src.orchestration_engine.context.runtime_context import RuntimeContext
from src.orchestration_engine.context.state_context_manager import StateContextManager
from src.model_provider.routing.router import ModelRouter
from src.storage_memory.exports import StorageMemoryExports
import src.qfaos.config as Config

class SessionExecutionContext:
    """编排层默认会话上下文实现。"""

    runtime_context: RuntimeContext
    skill_hub: SkillHubExports
    storage_memory: StorageMemoryExports
    model_router: ModelRouter
    channel_gateway: ChannelGatewayExports
    observability: ObservabilityHubExports

    def __init__(
        self,
        *,
        runtime_context: RuntimeContext,
        skill_hub: SkillHubExports,
        storage_memory: StorageMemoryExports,
        model_router: ModelRouter,
        channel_gateway: ChannelGatewayExports,
        observability: ObservabilityHubExports,
    ) -> None:
        self.runtime_context = runtime_context
        self.skill_hub = skill_hub
        self.storage_memory = storage_memory
        self.model_router = model_router
        self.channel_gateway = channel_gateway
        self.observability = observability

    @property
    def event(self) -> UniversalEvent:
        return self.runtime_context.event

    @property
    def logic_id(self) -> str:
        return self.runtime_context.logic_id

    @property
    def state(self) -> dict[str, Serializable]:
        return self.runtime_context.state

    async def get_history_blocks(self) -> tuple[ContextBlock, ...]:
        return tuple(self.runtime_context.memory.history_blocks + self.runtime_context.memory.new_blocks)

    async def append_context_block(self, block: ContextBlock) -> None:
        self.runtime_context.memory.new_blocks.append(block)

    async def set_system_prompt(
        self,
        content: str,
        source: SystemPromptPartSource = "base_prompt",
    ) -> None:
        part = SystemPromptPart(source=source, content=content)
        current_memory = self.runtime_context.memory
        # 查找并更新现有 part，或添加新 part
        for i, existing_part in enumerate(current_memory.system_parts):
            if existing_part.source == source:
                current_memory.system_parts[i] = part
                return
        current_memory.system_parts.append(part)

    async def clear_history(self) -> None:
        self.runtime_context.memory.history_blocks.clear()
        self.runtime_context.memory.new_blocks.clear()
        self.runtime_context.memory.system_parts.clear()

    async def persist_memory(self) -> None:
        """将内存中的增量上下文（new_blocks）和系统提示词同步到存储层。"""
        current_memory = self.runtime_context.memory
        
        # 1. 持久化系统提示词 (全量覆盖)
        for part in current_memory.system_parts:
            await self.storage_memory.upsert_system_part(
                self.logic_id,
                self.runtime_context.session_id,
                part,
            )

        # 2. 持久化增量历史块
        for block in current_memory.new_blocks:
            await self.storage_memory.append_context_block(
                self.logic_id,
                self.runtime_context.session_id,
                block,
            )

        # 3. 将 new_blocks 合并到 history_blocks 并清空 new_blocks
        current_memory.history_blocks.extend(current_memory.new_blocks)
        current_memory.new_blocks.clear()

    async def model_ask(
        self,
        model_name: str,
        prompt: str,
        ability_ids: list[str] | None = None,
        all_tools: bool = False,
        auto_call: bool = False,
        max_iterations: int = 100,
    ) -> ModelExecutionOutput:
        from src.model_provider.input_normalizer import (
            flatten_context_messages,
            merge_system_prompt_parts,
            trim_context_blocks,
        )
        from src.domain.models import ModelRequest

        iterations = 0
        current_prompt = prompt
        
        # 确保 output 变量在循环外被初始化
        last_output: ModelExecutionOutput | None = None

        while iterations < max_iterations:
            budget = self.model_router.get_context_budget(model_name)
            system_message = merge_system_prompt_parts(self.runtime_context.memory.system_parts)
            current_user_message = ModelMessage(role="user", content=current_prompt) if current_prompt else None
            # 记录到上下文
            if current_user_message:
                await self.append_context_block(ContextBlock.user_block(
                    block_id=f"auto_{self.runtime_context.trace_id}_{iterations}",
                    message=current_user_message,
                    token_count=0,
                ))

            # 合并当前历史和新产生的块
            all_history = self.runtime_context.memory.history_blocks + self.runtime_context.memory.new_blocks
            
            trimmed_blocks = trim_context_blocks(
                model_name=model_name,
                blocks=tuple(all_history),
                budget=budget,
                system_message=system_message,
                current_user_message=current_user_message,
            )
            messages = flatten_context_messages(
                system_message=system_message,
                blocks=trimmed_blocks,
                current_user_message=current_user_message,
            )

            # 准备工具集
            selected_tools: list[CapabilityDescription] = []
            if all_tools:
                selected_tools = [
                    cap for cap in self.skill_hub.capability_hub.list_capabilities()
                    if cap.domain == "tool"
                ]
            elif ability_ids:
                for aid in ability_ids:
                    cap = self.skill_hub.capability_hub.get_capability(aid)
                    if cap:
                        selected_tools.append(cap)

            # 调用模型
            model_request = ModelRequest(
                trace_id=self.runtime_context.trace_id,
                messages=messages,
                model_name=model_name,
                tools=tuple(selected_tools),
            )
            
            response = self.model_router.completion(model_request)
            last_output = self._to_model_output(response)

            # 记录到上下文
            assert last_output.model_response.message is not None, "Model response message is None"
            await self.append_context_block(ContextBlock.assistant_block(
                block_id=f"auto_{self.runtime_context.trace_id}_{iterations}",
                message=last_output.model_response.message,
                token_count=0 
            ))

            if not auto_call or not last_output.is_pytool_call:
                return last_output

            # 自动调用工具逻辑
            # 首先记录 assistant 的 tool_calls 消息
            assistant_msg = ModelMessage(
                role="assistant",
                content=last_output.model_response.content,
                tool_calls=tuple(tc.invocation for tc in last_output.tool_calls) 
            )
            await self.append_context_block(ContextBlock.assistant_block(
                block_id=f"auto_{self.runtime_context.trace_id}_{iterations}",
                message=assistant_msg,
                token_count=0 
            ))

            # 执行工具调用
            for tool_call in last_output.tool_calls:
                tool_result = await self.call_pytool(tool_call)
                # 记录工具执行结果消息
                await self.append_context_block(ContextBlock(
                    block_id=f"tool_{tool_call.call_id}",
                    kind="tool_interaction",
                    messages=(tool_result.tool_message,),
                    token_count=0
                ))

            # 清空当前 prompt，后续轮次通过历史消息继续
            current_prompt = ""
            iterations += 1

        if last_output is None:
            raise RuntimeError("Model execution failed to produce any output")
        return last_output

    async def call_pytool(
        self,
        tool_call: ParsedToolCall,
        ticket_id: str | None = None,
    ) -> ToolExecutionResult:
        tool_metadata = dict(tool_call.metadata)
        tool_metadata["trace_id"] = self.runtime_context.trace_id
        
        # 使用 SkillHub 的 PrimitiveManager 管理票据上下文
        token = self.skill_hub.primitive_manager.set_approved_ticket_id(ticket_id)
        try:
            try:
                result = await self.skill_hub.capability_hub.invoke(
                    CapabilityRequest(
                        capability_id=tool_call.capability_id,
                        payload=tool_call.payload,
                        metadata=tool_metadata,
                        ticket_id=ticket_id,
                    )
                )
            except Exception as exc:  # noqa: BLE001
                raise ValueError(
                    format_user_facing_error(exc, summary=f"调用工具 {tool_call.capability_id} 失败")
                ) from exc
        finally:
            self.skill_hub.primitive_manager.reset_approved_ticket_id(token)
        
        capability = self.skill_hub.capability_hub.get_capability(tool_call.capability_id)
        if capability is None:
            raise ValueError(f"找不到工具能力描述: {tool_call.capability_id}")
        return self._to_tool_result(tool_call=tool_call, capability=capability, result=result)

    async def send_message(self, channel: Config.Channel, text: str) -> bool:
        if channel != Config.Channel.Feishu:
            raise ValueError(f"当前仅支持飞书消息发送，收到: {channel}")
        return await self.channel_gateway.feishu_sender.send_text_reply(
            ReplyText(content=text),
            self.event,
        )

    async def send_feishu_card_message(
        self,
        template_id: str,
        template_variable: Mapping[str, Serializable],
    ) -> bool:
        return await self.channel_gateway.feishu_sender.send_feishu_card_reply(
            FeishuReplyCard(
                template_id=template_id,
                template_variable=template_variable,
            ),
            self.event,
        )

    async def download_image(self, file_id: str) -> str:
        """从渠道下载图片到本地。"""
        return await self.channel_gateway.feishu_sender.download_image(
            message_id=self.event.message_id,
            file_key=file_id,
        )

    def record(self, event_name: str, payload: Serializable, level: str = "INFO") -> None:
        self.observability.record(
            self.runtime_context.trace_id,
            {"event": event_name, "payload": payload},
            level,
        )

    def _to_model_output(self, response: ModelResponse) -> ModelExecutionOutput:
        """将模型原始响应转化为编排层结构化输出。"""
        return ModelExecutionOutput(
            model_response=response,
            assistant_message=response.assistant_message,
            tool_calls=response.tool_calls,
        )

    def _to_capability_result(self, response: ModelResponse) -> CapabilityResult:
        """将 ModelResponse 转换为统一的 CapabilityResult 格式。"""
        # 自动推导 ModelRouter.completion 的输出模型
        output_model = SchemaTranslator.func_to_output_model(self.model_router.completion)
        # 将模型响应序列化为符合 Schema 的字典
        output_dict = SchemaTranslator.serialize_instance(output_model, response)
        
        return CapabilityResult(
            capability_id="model.completion",
            success=response.success,
            output=output_dict,
            error_message=response.content if not response.success else None
        )

    def _to_tool_result(
        self,
        tool_call: ParsedToolCall,
        capability: CapabilityDescription,
        result: CapabilityResult,
    ) -> ToolExecutionResult:
        tool_desc = capability.description
        ticket = None
        is_ask_ticket = False
        final_output: Serializable

        if not result.success:
            if result.error_code == "requires_user_approval":
                ticket = result.metadata.get("ticket_id")
                is_ask_ticket = True
            final_output = {
                "error_code": result.error_code or "tool_execution_failed",
                "error_message": result.error_message or "工具执行失败",
            }
        else:
            assert capability.output_model is not None
            _ = SchemaTranslator.validate_payload(capability.output_model, result.output)
            final_output = result.output

        return ToolExecutionResult(
            is_ask_ticket=is_ask_ticket,
            ticket=str(ticket) if ticket else None,
            tool_name=tool_call.capability_id,
            tool_desc=tool_desc,
            tool_args=tool_call.payload,
            output=final_output,
            tool_call=tool_call,
            tool_message=ModelMessage.tool_out_message(tool_call, final_output),
        )


class ExecutionContext:
    """编排层事件级上下文实现。"""

    state_manager: StateContextManager
    skill_hub: SkillHubExports
    storage_memory: StorageMemoryExports
    model_router: ModelRouter
    channel_gateway: ChannelGatewayExports
    observability: ObservabilityHubExports

    def __init__(
        self,
        *,
        state_manager: StateContextManager,
        skill_hub: SkillHubExports,
        storage_memory: StorageMemoryExports,
        model_router: ModelRouter,
        channel_gateway: ChannelGatewayExports,
        observability: ObservabilityHubExports,
    ) -> None:
        self.state_manager = state_manager
        self.skill_hub = skill_hub
        self.storage_memory = storage_memory
        self.model_router = model_router
        self.channel_gateway = channel_gateway
        self.observability = observability

    def get_session_ctx(self, session_id: str) -> SessionExecutionContext:
        runtime_ctx = self.state_manager.get_context(session_id)
        if runtime_ctx is None:
            raise ValueError(f"Session context not found for session_id: {session_id}")
            
        return SessionExecutionContext(
            runtime_context=runtime_ctx,
            skill_hub=self.skill_hub,
            storage_memory=self.storage_memory,
            model_router=self.model_router,
            channel_gateway=self.channel_gateway,
            observability=self.observability,
        )
