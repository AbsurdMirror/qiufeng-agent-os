from collections.abc import Callable, Mapping
from dataclasses import replace
from typing import Annotated
from src.skill_hub.exports import SkillHubExports
from src.channel_gateway.exports import ChannelGatewayExports
from src.domain.capabilities import CapabilityDescription, CapabilityRequest, CapabilityResult
from src.domain.context import ContextBlock, SystemPromptPart, SystemPromptPartSource, UNASSIGNED_BLOCK_ID
from src.domain.events import UniversalEvent
from src.domain.errors import format_user_facing_error
from pydantic import BaseModel, Field
from src.domain.doc_decorators import qfaos_doc
from src.domain.models import (
    AssistantMessage,
    ModelRequest,
    ModelResponse,
    ToolCallRequest,
    ToolResultMessage,
)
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
from src.model_provider.exports import ModelProviderExports
from src.model_provider.core.input_normalizer import (
    build_assistant_message,
    build_tool_result_message,
    build_user_message,
)
from src.storage_memory.exports import StorageMemoryExports
import src.qfaos.config as Config
from src.qfaos.config.model import ModelConfig, ModelRepairConfig

@qfaos_doc.cls(
    id="SessionExecutionContext",
    title="SessionExecutionContext",
    group="执行上下文",
    order=20,
    summary="业务编排中最常用的会话级执行上下文门面。",
)
class SessionExecutionContext:
    """编排层默认会话上下文实现。"""

    runtime_context: RuntimeContext
    skill_hub: SkillHubExports
    storage_memory: StorageMemoryExports
    model_router: ModelProviderExports
    channel_gateway: ChannelGatewayExports
    observability: ObservabilityHubExports
    repair_config: ModelRepairConfig

    def __init__(
        self,
        *,
        runtime_context: Annotated[
            RuntimeContext,
            Field(description="当前 logic_id 与 session_id 对应的运行时上下文快照。"),
        ],
        skill_hub: Annotated[
            SkillHubExports,
            Field(description="工具能力与安全原语的统一导出入口。"),
        ],
        storage_memory: Annotated[
            StorageMemoryExports,
            Field(description="负责历史上下文与会话状态持久化的存储层导出。"),
        ],
        model_router: Annotated[
            ModelProviderExports,
            Field(description="负责模型调用、Schema 校验与 token 估算的模型层导出。"),
        ],
        channel_gateway: Annotated[
            ChannelGatewayExports,
            Field(description="负责消息发送、文件下载等渠道 I/O 的网关导出。"),
        ],
        observability: Annotated[
            ObservabilityHubExports,
            Field(description="负责 trace 生成与事件记录的观测中心导出。"),
        ],
        repair_config: Annotated[
            ModelRepairConfig | None,
            Field(description="会话默认使用的模型修复配置；未传时自动创建默认配置。"),
        ] = None,
    ) -> None:
        self.runtime_context = runtime_context
        self.skill_hub = skill_hub
        self.storage_memory = storage_memory
        self.model_router = model_router
        self.channel_gateway = channel_gateway
        self.observability = observability
        self.repair_config = repair_config or ModelRepairConfig()

    @property
    def event(self) -> UniversalEvent:
        return self.runtime_context.event

    @property
    def logic_id(self) -> str:
        return self.runtime_context.logic_id

    @property
    def state(self) -> dict[str, Serializable]:
        return self.runtime_context.state

    def _get_all_blocks(self) -> list[ContextBlock]:
        memory = self.runtime_context.memory
        return [*memory.history_blocks, *memory.new_blocks]

    @qfaos_doc.method(
        id="SessionExecutionContext.get_history_blocks",
        title="get_history_blocks",
        group="执行上下文",
        order=20,
        summary="读取当前会话已加载的全部上下文块视图。",
    )
    async def get_history_blocks(self) -> tuple[ContextBlock, ...]:
        """读取当前会话已加载的历史块与增量块。"""
        return tuple(self._get_all_blocks())

    @qfaos_doc.method(
        id="SessionExecutionContext.append_context_block",
        title="append_context_block",
        group="执行上下文",
        order=21,
        summary="向当前会话追加一个上下文块，并自动分配未指定的 block_id。",
    )
    async def append_context_block(
        self,
        block: Annotated[ContextBlock, Field(description="要追加到当前会话的上下文块对象。")],
    ) -> Annotated[None, Field(description="无返回值；块会先进入增量区，待持久化时写入存储。")]:
        """向当前会话追加一个上下文块，并在需要时自动补齐 block_id。"""
        self.runtime_context.memory.new_blocks.append(self._normalize_block_identity(block))

    def _get_next_block_id(self) -> int:
        all_blocks = self._get_all_blocks()
        if not all_blocks:
            return 0
        return all_blocks[-1].block_id + 1

    def _normalize_block_identity(self, block: ContextBlock) -> ContextBlock:
        if block.block_id != UNASSIGNED_BLOCK_ID:
            return block
        return replace(block, block_id=self._get_next_block_id())

    def _get_last_block(self) -> ContextBlock | None:
        """获取当前内存（含历史与增量）中的最后一个上下文块。"""
        memory = self.runtime_context.memory
        if memory.new_blocks:
            return memory.new_blocks[-1]
        if memory.history_blocks:
            return memory.history_blocks[-1]
        return None

    def _pop_last_block(self) -> ContextBlock | None:
        """从增量内存中弹出最后一个块。注意：不支持从已载入的持久化历史中弹出。"""
        memory = self.runtime_context.memory
        if memory.new_blocks:
            return memory.new_blocks.pop()
        return None

    @qfaos_doc.method(
        id="SessionExecutionContext.delete_blocks_after",
        title="delete_blocks_after",
        group="执行上下文",
        order=22,
        summary="删除指定 block_id 之后的所有上下文块。",
    )
    async def delete_blocks_after(
        self,
        block_id: Annotated[int, Field(description="作为保留边界的最后一个 block_id。")],
    ) -> Annotated[None, Field(description="无返回值；指定块之后的历史与增量上下文都会被清理。")]:
        """删除指定 block_id 之后的所有上下文块，并同步清理持久化存储。"""
        memory = self.runtime_context.memory
        all_blocks = self._get_all_blocks()
        if not any(block.block_id == block_id for block in all_blocks):
            raise ValueError(f"Block {block_id} not found in current session context")

        memory.history_blocks[:] = [
            block for block in memory.history_blocks if block.block_id <= block_id
        ]
        memory.new_blocks[:] = [
            block for block in memory.new_blocks if block.block_id <= block_id
        ]

        await self.storage_memory.delete_blocks_after(
            self.logic_id,
            self.runtime_context.session_id,
            block_id,
        )

    @qfaos_doc.method(
        id="SessionExecutionContext.set_system_prompt",
        title="set_system_prompt",
        group="执行上下文",
        order=23,
        summary="按来源写入或覆盖当前会话的系统提示词片段。",
    )
    async def set_system_prompt(
        self,
        content: Annotated[str, Field(description="要写入的系统提示词内容。")],
        source: Annotated[
            SystemPromptPartSource,
            Field(description="系统提示片段来源；同一来源再次写入时会覆盖旧值。"),
        ] = "base_prompt",
    ) -> Annotated[None, Field(description="无返回值；更新结果保存在当前会话内存中。")]:
        """按来源写入或覆盖当前会话的系统提示词片段。"""
        part = SystemPromptPart(source=source, content=content)
        current_memory = self.runtime_context.memory
        # 查找并更新现有 part，或添加新 part
        for i, existing_part in enumerate(current_memory.system_parts):
            if existing_part.source == source:
                current_memory.system_parts[i] = part
                return
        current_memory.system_parts.append(part)

    @qfaos_doc.method(
        id="SessionExecutionContext.clear_history",
        title="clear_history",
        group="执行上下文",
        order=24,
        summary="清空当前会话已加载的历史块、增量块与系统提示。",
    )
    async def clear_history(self) -> Annotated[
        None,
        Field(description="无返回值；仅清空当前运行态内存，是否持久化取决于后续写回操作。"),
    ]:
        """清空当前运行态中已加载的历史块、增量块与系统提示。"""
        self.runtime_context.memory.history_blocks.clear()
        self.runtime_context.memory.new_blocks.clear()
        self.runtime_context.memory.system_parts.clear()

    @qfaos_doc.method(
        id="SessionExecutionContext.persist_memory",
        title="persist_memory",
        group="执行上下文",
        order=25,
        summary="将当前会话的增量上下文和系统提示写回存储层。",
    )
    async def persist_memory(self) -> Annotated[
        None,
        Field(description="无返回值；会把当前增量上下文与系统提示同步到持久化存储。"),
    ]:
        """将内存中的增量上下文和系统提示词同步到存储层。"""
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

    @qfaos_doc.method(
        id="SessionExecutionContext.set_model_config",
        title="set_model_config",
        group="执行上下文",
        order=26,
        summary="修改当前会话中的运行时模型配置。",
    )
    async def set_model_config(
        self,
        model_name: Annotated[str, Field(description="要修改配置的模型名")],
        config: Annotated[ModelConfig, Field(description="新的运行时模型配置对象")],
    ) -> Annotated[bool, Field(description="是否成功更新运行时模型配置")]:
        """OE-P0-07: 修改运行时模型配置。"""
        config_type = self.model_router.get_model_config_type(model_name)
        if config_type is None:
            return False
        if not isinstance(config, config_type):
            return False
        self.runtime_context.model_configs[model_name] = config
        return True

    @qfaos_doc.method(
        id="SessionExecutionContext.model_ask",
        title="model_ask",
        group="执行上下文",
        order=27,
        summary="向指定模型发起一次带上下文的推理请求。",
    )
    async def model_ask(
        self,
        model_name: Annotated[str, Field(description="要调用的模型名称")],
        prompt: Annotated[
            str | list[ToolExecutionResult] | tuple[list[ToolExecutionResult], str],
            Field(description="用户提示词，或工具执行结果列表，或“工具结果 + 用户追问”组合"),
        ],
        output_model: Annotated[
            type[BaseModel] | None,
            Field(description="可选的结构化输出模型"),
        ] = None,
        ability_ids: Annotated[
            list[str] | None,
            Field(description="允许本次调用使用的工具能力 ID 列表"),
        ] = None,
        all_tools: Annotated[bool, Field(description="是否允许当前会话下的全部工具参与本次调用")] = False,
        max_iterations: Annotated[int, Field(description="自动工具调用循环的最大轮数")] = 100,
        tool_call_interceptor: Annotated[
            Callable[[list[ToolCallRequest]], bool] | None,
            Field(description="工具调用拦截器，返回 False 时只返回工具调用计划而不自动执行"),
        ] = None,
        repair_config: Annotated[
            ModelRepairConfig | None,
            Field(description="可选的模型出错修复配置，未传则使用会话默认配置"),
        ] = None,
    ) -> Annotated[ModelExecutionOutput, Field(description="模型执行输出结果")]:
        """
        向指定模型发起一次带上下文的推理请求。
        
        支持自动工具调用循环、结构化输出约束以及自定义修复策略。
        """
        iterations = 0
        current_prompt = prompt
        last_output: ModelExecutionOutput | None = None
        
        # 确定本次调用使用的修复配置
        active_repair_config = repair_config or self.repair_config

        # 检查上下文状态：如果最后一条消息是待响应的工具调用，则本次 prompt 必须包含工具结果
        last_block = self._get_last_block()
        if last_block and last_block.kind == "message" and \
           isinstance(last_block.message, AssistantMessage) and \
           last_block.message.has_tool_calls:
            
            # 这种情况下，prompt 必须是 list[ToolExecutionResult] 或 (list[ToolExecutionResult], str)
            has_tool_results = False
            if isinstance(prompt, list):
                has_tool_results = True
            elif isinstance(prompt, tuple) and prompt[0]:
                has_tool_results = True
            
            if not has_tool_results:
                msg = (
                    f"WARNING: 上下文末尾存在待响应的工具调用 (IDs: {[tc.call_id for tc in last_block.message.tool_calls]})，"
                    "但本次 model_ask 调用未提供工具结果。某些模型（如 OpenAI 系列）可能会因此报错。"
                )
                print(msg)

        while iterations < max_iterations:
            if current_prompt:
                # 归一化 prompt 为 (tool_results, user_text)
                normalized_prompt: tuple[list[ToolExecutionResult] | None, str | None]
                if isinstance(current_prompt, str):
                    normalized_prompt = (None, current_prompt)
                elif isinstance(current_prompt, list):
                    normalized_prompt = (current_prompt, None)
                else:
                    normalized_prompt = current_prompt

                tool_results, user_text = normalized_prompt

                # 1. 先处理工具调用结果块
                if tool_results:
                    tool_result_messages = [res.tool_message for res in tool_results]
                    
                    # 尝试寻找并补齐历史中可能存在的 dangling assistant 消息
                    last_block = self._get_last_block()
                    if last_block and last_block.kind == "message" and \
                       isinstance(last_block.message, AssistantMessage) and \
                       last_block.message.has_tool_calls:
                        
                        # 如果 ID 匹配，则将两个 block 合并（弹出旧 block，插入新的 tool_call 原子块）
                        last_call_ids = [tc.call_id for tc in last_block.message.tool_calls]
                        new_call_ids = [res.tool_call.call_id for res in tool_results]

                        if set(last_call_ids) == set(new_call_ids):
                            _ = self._pop_last_block()
                            tool_call_block = ContextBlock.tool_call_block(
                                block_id=last_block.block_id,
                                source="tool_call",
                                trace_id=last_block.trace_id,
                                iteration=last_block.iteration,
                                request_message=last_block.message,
                                tool_result_messages=tuple(tool_result_messages),
                            )
                        else:
                            # ID 不匹配，说明不是给最后一条消息的响应，降级到新建 block
                            assistant_message = build_assistant_message(
                                model_name,
                                content=None,
                                tool_calls=tuple(res.tool_call for res in tool_results),
                                token_estimator=self.model_router.estimate_messages_token_count,
                            )
                            tool_call_block = ContextBlock.tool_call_block(
                                source="tool_call_init",
                                trace_id=self.runtime_context.trace_id,
                                iteration=iterations,
                                request_message=assistant_message,
                                tool_result_messages=tuple(tool_result_messages),
                            )
                    else:
                        # 正常场景：直接新建 tool_call 块
                        assistant_message = build_assistant_message(
                            model_name,
                            content=None,
                            tool_calls=tuple(res.tool_call for res in tool_results),
                            token_estimator=self.model_router.estimate_messages_token_count,
                        )
                        tool_call_block = ContextBlock.tool_call_block(
                            source="tool_call_init",
                            trace_id=self.runtime_context.trace_id,
                            iteration=iterations,
                            request_message=assistant_message,
                            tool_result_messages=tuple(tool_result_messages),
                        )

                    await self.append_context_block(tool_call_block)
                    self.record(
                        "sessionExeContext.model_ask.init_tool_block",
                        tool_call_block.serialize(),
                        "INFO"
                    )

                # 2. 再处理用户提示词块
                if user_text:
                    current_user_message = build_user_message(
                        model_name, 
                        user_text,
                        token_estimator=self.model_router.estimate_messages_token_count,
                    )
                    current_user_message_block = ContextBlock.message_block(
                        source="auto_user_init",
                        trace_id=self.runtime_context.trace_id,
                        iteration=iterations,
                        message=current_user_message,
                    )
                    await self.append_context_block(current_user_message_block)
                    self.record(
                        "sessionExeContext.model_ask.init_user_block",
                        current_user_message_block.serialize(),
                        "INFO"
                    )

                self.record(
                    "sessionExeContext.model_ask.prompt_normalized",
                    {
                        "has_tool_results": tool_results is not None,
                        "has_user_text": user_text is not None,
                        "iterations": iterations
                    },
                    "INFO"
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
            current_model_request = ModelRequest(
                trace_id=self.runtime_context.trace_id,
                model_name=model_name,
                system_parts=tuple(self.runtime_context.memory.system_parts),
                context_blocks=tuple(
                    self.runtime_context.memory.history_blocks + self.runtime_context.memory.new_blocks
                ),
                tools=tuple(selected_tools),
                output_model=output_model,
            )

            model_config = self.runtime_context.model_configs.get(model_name)
            if model_config is None:
                raise ValueError(f"找不到模型 {model_name} 的运行时配置")

            # 调用模型路由，内部会自动处理 repair_config 驱动的修复逻辑
            last_output = self.model_router.invoke_sync(
                current_model_request, 
                model_config,
                repair_config=active_repair_config,
            )
            
            # 如果修复过程中产生了新的上下文块，需要同步到会话内存
            if last_output.repaired_context_blocks:
                from src.domain.context import ContextBlock as DomainContextBlock
                for block in last_output.repaired_context_blocks:
                    if isinstance(block, DomainContextBlock):
                        await self.append_context_block(block)
            
            if not last_output.success:
                self.record(
                    "sessionExeContext.model_ask.failed",
                    {
                        "error_code": last_output.error_code,
                        "error_message": last_output.error_message,
                    },
                    "ERROR"
                )
                return last_output

            self.record(
                "sessionExeContext.model_ask.output",
                {
                    "content": last_output.content,
                    "tool_calls": [tc.serialize() for tc in last_output.tool_calls]
                },
                "INFO"
            )

            # 检查是否有工具调用
            if not last_output.is_pytool_call:
                # 普通文本响应，落上下文并结束
                assistant_message = build_assistant_message(
                    model_name,
                    content=last_output.content,
                    tool_calls=last_output.tool_calls,
                    reasoning_content=last_output.reasoning_content,
                    token_estimator=self.model_router.estimate_messages_token_count,
                )
                await self.append_context_block(
                    ContextBlock.message_block(
                        source="assistant",
                        trace_id=self.runtime_context.trace_id,
                        iteration=iterations,
                        message=assistant_message,
                    )
                )
                return last_output

            # 处理工具调用
            # 1. 执行拦截回调
            should_auto_call = True
            if tool_call_interceptor:
                should_auto_call = tool_call_interceptor(list(last_output.tool_calls))

            if not should_auto_call:
                # 拦截：不自动调用工具，落 assistant 消息上下文后直接返回
                assistant_message = build_assistant_message(
                    model_name,
                    content=last_output.content,
                    tool_calls=last_output.tool_calls,
                    reasoning_content=last_output.reasoning_content,
                    token_estimator=self.model_router.estimate_messages_token_count,
                )
                await self.append_context_block(
                    ContextBlock.message_block(
                        source="assistant",
                        trace_id=self.runtime_context.trace_id,
                        iteration=iterations,
                        message=assistant_message,
                    )
                )
                return last_output

            # 2. 自动调用工具
            tool_result_messages: list[ToolResultMessage] = []
            for tool_call in last_output.tool_calls:
                tool_result = await self.call_pytool(
                    model_name=model_name,
                    tool_call=tool_call,
                )
                tool_result_messages.append(tool_result.tool_message)

            # 3. 落工具块上下文
            assistant_message = build_assistant_message(
                model_name,
                content=last_output.content,
                tool_calls=last_output.tool_calls,
                reasoning_content=last_output.reasoning_content,
                token_estimator=self.model_router.estimate_messages_token_count,
            )
            tool_call_block = ContextBlock.tool_call_block(
                source="tool_call",
                trace_id=self.runtime_context.trace_id,
                iteration=iterations,
                request_message=assistant_message,
                tool_result_messages=tuple(tool_result_messages),
            )

            await self.append_context_block(tool_call_block)
            self.record(
                "sessionExeContext.model_ask.tool_res",
                tool_call_block.serialize(),
                "INFO"
            )

            current_prompt = ""
            iterations += 1

        if last_output is None:
            raise RuntimeError("Model execution failed to produce any output")
        return last_output

    @qfaos_doc.method(
        id="SessionExecutionContext.call_pytool",
        title="call_pytool",
        group="执行上下文",
        order=28,
        summary="直接执行一次工具调用请求，并返回结构化工具结果。",
    )
    async def call_pytool(
        self,
        model_name: Annotated[str, Field(description="发起本次工具调用的模型名称。")],
        tool_call: Annotated[ToolCallRequest, Field(description="要执行的工具调用请求对象。")],
        ticket_id: Annotated[
            str | None,
            Field(description="可选的审批票据 ID；用于放行需要用户确认的安全原语。"),
        ] = None,
    ) -> Annotated[ToolExecutionResult, Field(description="包含工具输出、票据信息和回填消息的结构化结果。")]:
        """直接执行一次工具调用请求，并返回结构化工具结果。"""
        tool_metadata: dict[str, object] = {"trace_id": self.runtime_context.trace_id}
        
        # 使用 SkillHub 的 PrimitiveManager 管理票据上下文
        token = self.skill_hub.primitive_manager.set_approved_ticket_id(ticket_id)
        try:
            try:
                result = await self.skill_hub.capability_hub.invoke(
                    CapabilityRequest(
                        capability_id=tool_call.tool_name,
                        payload=dict(tool_call.arguments),
                        metadata=tool_metadata,
                        ticket_id=ticket_id,
                    )
                )
            except Exception as exc:  # noqa: BLE001
                raise ValueError(
                    format_user_facing_error(exc, summary=f"调用工具 {tool_call.tool_name} 失败")
                ) from exc
        finally:
            self.skill_hub.primitive_manager.reset_approved_ticket_id(token)
        
        capability = self.skill_hub.capability_hub.get_capability(tool_call.tool_name)
        if capability is None:
            raise ValueError(f"找不到工具能力描述: {tool_call.tool_name}")
        return self._to_tool_result(
            model_name=model_name,
            tool_call=tool_call,
            capability=capability,
            result=result,
        )

    @qfaos_doc.method(
        id="SessionExecutionContext.send_message",
        title="send_message",
        group="执行上下文",
        order=29,
        summary="向当前事件绑定的目标渠道发送文本消息。",
    )
    async def send_message(
        self,
        _channel: Annotated[Config.Channel, Field(description="兼容参数，当前发送目标仍取决于当前事件渠道")],
        text: Annotated[str, Field(description="要发送的文本内容")],
    ) -> Annotated[bool, Field(description="消息是否发送成功")]:
        """向当前事件绑定的目标渠道发送文本消息。"""
        return await self.channel_gateway.send_reply(
            ReplyText(content=text),
            self.event,
            self.runtime_context.trace_id,
        )

    @qfaos_doc.method(
        id="SessionExecutionContext.send_feishu_card_message",
        title="send_feishu_card_message",
        group="执行上下文",
        order=30,
        summary="向当前事件对应的飞书渠道发送模板卡片消息。",
    )
    async def send_feishu_card_message(
        self,
        template_id: Annotated[str, Field(description="飞书消息卡片模板 ID。")],
        template_variable: Annotated[
            Mapping[str, Serializable],
            Field(description="模板变量映射，键为占位符名，值为渲染内容。"),
        ],
    ) -> Annotated[bool, Field(description="消息是否成功发送。")]:
        """向当前事件对应的飞书渠道发送模板卡片消息。"""
        return await self.channel_gateway.send_reply(
            FeishuReplyCard(
                template_id=template_id,
                template_variable=template_variable,
            ),
            self.event,
            self.runtime_context.trace_id,
        )

    @qfaos_doc.method(
        id="SessionExecutionContext.download_image",
        title="download_image",
        group="执行上下文",
        order=31,
        summary="按文件 ID 从当前渠道下载图片到本地。",
    )
    async def download_image(
        self,
        file_id: Annotated[str, Field(description="渠道侧图片文件 ID。")],
    ) -> Annotated[str, Field(description="下载后的本地文件路径。")]:
        """从当前事件对应的渠道下载图片到本地路径。"""
        return await self.channel_gateway.download_image(
            file_id=file_id,
            event=self.event,
            trace_id=self.runtime_context.trace_id,
        )

    @qfaos_doc.method(
        id="SessionExecutionContext.record",
        title="record",
        group="执行上下文",
        order=32,
        summary="向观测中心写入一条带 trace_id 的结构化事件。",
    )
    def record(
        self,
        event_name: Annotated[str, Field(description="观测事件名。")],
        payload: Annotated[Serializable, Field(description="要记录的结构化载荷。")],
        level: Annotated[str, Field(description="日志级别，如 INFO、WARNING、ERROR。")] = "INFO",
    ) -> Annotated[None, Field(description="无返回值；事件会直接写入观测中心。")]:
        """向观测中心写入一条带 trace_id 的结构化事件。"""
        self.observability.record(
            self.runtime_context.trace_id,
            event_name,
            payload,
            level,
        )

    def _to_capability_result(self, response: ModelResponse) -> CapabilityResult:
        """将 ModelResponse 转换为统一的 CapabilityResult 格式。"""
        # 自动推导 ModelProviderExports.invoke_sync 的输出模型
        output_model = SchemaTranslator.func_to_output_model(self.model_router.invoke_sync)
        # 将模型响应序列化为符合 Schema 的字典
        output_dict = SchemaTranslator.serialize_instance(output_model, response)
        
        return CapabilityResult(
            capability_id="model.completion",
            success=response.success,
            output=output_dict,
            error_message=response.error_message if not response.success else None
        )

    def _to_tool_result(
        self,
        model_name: str,
        tool_call: ToolCallRequest,
        capability: CapabilityDescription,
        result: CapabilityResult,
    ) -> ToolExecutionResult:
        tool_desc = capability.description
        ticket = None
        is_ask_ticket = False
        final_output: Serializable
        error_code: str | None = None
        error_message: str | None = None

        if not result.success:
            if result.error_code == "requires_user_approval":
                ticket = result.metadata.get("ticket_id")
                is_ask_ticket = True
            error_code = result.error_code or "tool_execution_failed"
            error_message = result.error_message or "工具执行失败"
            final_output = {
                "error_code": error_code,
                "error_message": error_message,
            }
        else:
            assert capability.output_model is not None
            _ = SchemaTranslator.validate_payload(capability.output_model, result.output)
            final_output = result.output

        tool_message = build_tool_result_message(
            model_name,
            call_id=tool_call.call_id,
            tool_name=tool_call.tool_name,
            output=final_output,
            is_error=not result.success,
            error_code=error_code,
            error_message=error_message,
            requires_user_approval=is_ask_ticket,
            ticket_id=str(ticket) if ticket else None,
            token_estimator=self.model_router.estimate_messages_token_count,
        )
        return ToolExecutionResult(
            is_ask_ticket=is_ask_ticket,
            ticket=str(ticket) if ticket else None,
            tool_name=tool_call.tool_name,
            tool_desc=tool_desc,
            tool_args=tool_call.arguments,
            output=final_output,
            tool_call=tool_call,
            tool_message=tool_message,
        )


@qfaos_doc.cls(
    id="ExecutionContext",
    title="ExecutionContext",
    group="执行上下文",
    order=30,
    summary="事件级上下文门面，用于获取会话级执行上下文。",
)
class ExecutionContext:
    """编排层事件级上下文实现。"""

    state_manager: StateContextManager
    skill_hub: SkillHubExports
    storage_memory: StorageMemoryExports
    model_router: ModelProviderExports
    channel_gateway: ChannelGatewayExports
    observability: ObservabilityHubExports

    def __init__(
        self,
        *,
        state_manager: Annotated[
            StateContextManager,
            Field(description="负责加载、缓存与持久化 RuntimeContext 的状态管理器。"),
        ],
        skill_hub: Annotated[
            SkillHubExports,
            Field(description="工具能力与安全原语的统一导出入口。"),
        ],
        storage_memory: Annotated[
            StorageMemoryExports,
            Field(description="负责上下文块与记忆数据持久化的存储层导出。"),
        ],
        model_router: Annotated[
            ModelProviderExports,
            Field(description="负责模型调用、Schema 校验与 token 估算的模型层导出。"),
        ],
        channel_gateway: Annotated[
            ChannelGatewayExports,
            Field(description="负责消息发送、文件下载等渠道 I/O 的网关导出。"),
        ],
        observability: Annotated[
            ObservabilityHubExports,
            Field(description="负责 trace 生成与事件记录的观测中心导出。"),
        ],
    ) -> None:
        self.state_manager = state_manager
        self.skill_hub = skill_hub
        self.storage_memory = storage_memory
        self.model_router = model_router
        self.channel_gateway = channel_gateway
        self.observability = observability

    @qfaos_doc.method(
        id="ExecutionContext.get_session_ctx",
        title="get_session_ctx",
        group="执行上下文",
        order=41,
        summary="获取指定逻辑 ID 与会话 ID 对应的会话级执行上下文。",
    )
    def get_session_ctx(
        self,
        logic_id: Annotated[str, Field(description="业务逻辑 ID")],
        session_id: Annotated[str, Field(description="会话 ID")],
    ) -> Annotated[
        SessionExecutionContext,
        Field(description="与给定逻辑会话绑定的 SessionExecutionContext"),
    ]:
        """
        获取指定逻辑会话的执行上下文门面。

        Args:
            logic_id: 业务逻辑 ID。
            session_id: 会话分区键。
        """
        runtime_ctx = self.state_manager.get_context(logic_id, session_id)
        if runtime_ctx is None:
            raise ValueError(f"Session context not found for logic_id={logic_id}, session_id={session_id}")
            
        return SessionExecutionContext(
            runtime_context=runtime_ctx,
            skill_hub=self.skill_hub,
            storage_memory=self.storage_memory,
            model_router=self.model_router,
            channel_gateway=self.channel_gateway,
            observability=self.observability,
            repair_config=None, # 将由 SessionExecutionContext 初始化默认值
        )
