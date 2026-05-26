from __future__ import annotations

from collections.abc import Callable, Awaitable
from typing import Annotated, cast
from pydantic import validate_call, Field

from src.channel_gateway.core.session.context import SessionIdResolver
from src.orchestration_engine.contracts import CustomExecutionHandler, HubRouteHandler
from src.skill_hub.primitives.core import PolicyResult
from src.skill_hub.primitives.registry import SecurityPrimitiveManager
from src.domain.translators.schema_translator import SchemaTranslator
from src.domain.capabilities import CapabilityDescription
from src.domain.doc_decorators import qfaos_doc

import src.qfaos.config as Config
import src.qfaos.errors as errors

from src.channel_gateway.exports import ChannelGatewayExports
from src.model_provider.contracts import RawModelProviderClient
from src.model_provider.exports import ModelProviderExports
from src.observability_hub.exports import ObservabilityHubExports
from src.orchestration_engine.exports import OrchestrationEngineExports
from src.orchestration_engine.core.hub import OrchestrationHub
from src.skill_hub.exports import SkillHubExports
from src.storage_memory.exports import StorageMemoryExports

QFAInvalidConfigError = errors.QFAInvalidConfigError


@qfaos_doc.cls(
    id="QFAOS",
    title="QFAOS",
    group="核心类",
    order=10,
    summary="QFAOS SDK 的核心入口类，负责组装模型、渠道、工具、记忆和编排引擎。",
    root_export=True,
    root_export_name="QFAOS",
)
class QFAOS:
    """
    QFAOS SDK 的核心入口类。
    
    负责协调渠道（Channel）、模型（Model）、工具（Tool）及记忆（Memory）等组件的注册与运行。
    本类通过 Pydantic V2 的 @validate_call 提供运行时类型安全保障。
    """

    hub: OrchestrationHub
    model_provider: ModelProviderExports

    def __init__(
        self,
        _config: Annotated[
            Config.QFAConfig,
            Field(description="QFAOS 的完整配置对象"),
        ],
    ):
        """
        初始化 QFAOS 实例。
        
        创建内部组件注册表。此时不会产生网络连接或加载外部驱动。
        """
        from src.channel_gateway.bootstrap import (
            initialize as initialize_channel_gateway,
        )
        from src.model_provider.litellm.custom import CustomModelProviderClient
        from src.model_provider.litellm.litellm_lib import register_model_cost
        from src.model_provider.litellm.minimax import MiniMaxModelProviderClient
        from src.model_provider.litellm.router import LiteLLMModelProvider
        from src.model_provider.openai_sdk.client import OpenAIModelClient
        from src.model_provider.openai_sdk.minimax_client import OpenaiSdkMinimaxClient
        from src.model_provider.openai_sdk.deepseek_client import DeepSeekModelClient
        from src.model_provider.openai_sdk.provider import OpenaiSDKModelProvider
        from src.observability_hub.bootstrap import (
            initialize as initialize_observability_hub,
        )
        from src.orchestration_engine.bootstrap import (
            initialize as initialize_orchestration_engine,
        )
        from src.orchestration_engine.context.execution_context import ExecutionContext
        from src.orchestration_engine.context.state_context_manager import (
            StateContextManager,
        )
        from src.skill_hub.bootstrap import initialize as initialize_skill_hub
        from src.storage_memory.bootstrap import initialize as initialize_storage_memory

        self._config: Config.QFAConfig = _config

        self.observability: ObservabilityHubExports = initialize_observability_hub(
            jsonl_log_dir=_config.observability.log_dir,
            jsonl_max_bytes=_config.observability.max_bytes,
            jsonl_backup_count=_config.observability.backup_count,
        )
        self.storage_memory: StorageMemoryExports = initialize_storage_memory(
            memory_config=_config.memory,
            observability=self.observability
        )

        if isinstance(_config.model, Config.model.LitellmProvider):
            litellm_clients: dict[str, RawModelProviderClient] = {}
            litellm_client_configs: dict[str, Config.model.ModelConfig] = {}
            for model_cfg in _config.model.clients:
                if isinstance(model_cfg, Config.model.litellm.MiniMax):
                    litellm_clients[model_cfg.model_name] = MiniMaxModelProviderClient(
                        api_key=model_cfg.api_key,
                        base_url=model_cfg.base_url,
                        observability=self.observability,
                    )
                    litellm_client_configs[model_cfg.model_name] = model_cfg.cfg.model_copy(deep=True)
                else:
                    reg_model_name = model_cfg.model_name
                    if "/" not in reg_model_name:
                        reg_model_name = f"openai/{reg_model_name}"
                    register_model_cost(
                        model_name=reg_model_name,
                        max_tokens=model_cfg.max_tokens,
                        input_cost_per_token=model_cfg.input_cost_per_token,
                        output_cost_per_token=model_cfg.output_cost_per_token,
                    )
                    litellm_clients[model_cfg.model_name] = CustomModelProviderClient(
                        api_key=model_cfg.api_key,
                        base_url=model_cfg.base_url,
                        observability=self.observability,
                    )
                    litellm_client_configs[model_cfg.model_name] = model_cfg.cfg.model_copy(deep=True)
            inner_provider = LiteLLMModelProvider(
                clients=litellm_clients,
                client_configs=litellm_client_configs,
                observability=self.observability,
            )
        else:
            openai_clients: dict[str, OpenAIModelClient] = {}
            openai_client_configs: dict[str, Config.model.ModelConfig] = {}
            for model_cfg in _config.model.clients:
                if isinstance(model_cfg, Config.model.openai_sdk.DeepSeekClient):
                    openai_clients[model_cfg.model_name] = DeepSeekModelClient(
                        provider_id="openai_sdk",
                        api_key=model_cfg.api_key,
                        base_url=model_cfg.base_url,
                    )
                elif isinstance(model_cfg, Config.model.openai_sdk.MiniMaxClient):
                    openai_clients[model_cfg.model_name] = OpenaiSdkMinimaxClient(
                        provider_id="openai_sdk",
                        api_key=model_cfg.api_key,
                        base_url=model_cfg.base_url,
                    )
                else:
                    openai_clients[model_cfg.model_name] = OpenAIModelClient(
                        provider_id="openai_sdk",
                        api_key=model_cfg.api_key,
                        base_url=model_cfg.base_url,
                        organization=model_cfg.organization,
                        project=model_cfg.project,
                    )
                openai_client_configs[model_cfg.model_name] = model_cfg.cfg.model_copy(deep=True)
            inner_provider = OpenaiSDKModelProvider(
                clients=openai_clients,
                client_configs=openai_client_configs,
                observability=self.observability,
            )

        self.model_provider = ModelProviderExports(
            layer="model_provider",
            status="initialized",
            client=inner_provider,
        )
        self.skill_hub: SkillHubExports = initialize_skill_hub(observability=self.observability)
        if isinstance(_config.channel, Config.channel.CLI):
            raise QFAInvalidConfigError("CLI channel 尚未实现，请改用 Feishu 或 HTTP。")
        channel_config = _config.channel

        self.channel_gateway: ChannelGatewayExports = initialize_channel_gateway(
            host="127.0.0.1",
            port=8000,
            channel_config=channel_config,
            observability=self.observability,
        )

        # 在 P0.5 阶段，QFAOS 负责组装编排层所需的运行时上下文与引擎实例
        # 1. 创建状态管理器
        state_manager = StateContextManager(
            self.storage_memory,
            self.model_provider,
            default_load_context_token_count=_config.memory.load_context_token_count,
        )
        
        # 2. 创建执行上下文门面
        execution_ctx = ExecutionContext(
            state_manager=state_manager,
            skill_hub=self.skill_hub,
            storage_memory=self.storage_memory,
            model_router=self.model_provider,
            channel_gateway=self.channel_gateway,
            observability=self.observability,
        )

        # 3. 创建唯一编排主体 (OrchestrationHub)
        self.hub = OrchestrationHub(
            execution_context=execution_ctx,
            channel_gateway=self.channel_gateway,
            observability=self.observability,
            default_logic_id="default_logic",
        )

        self.orchestration_engine: OrchestrationEngineExports = initialize_orchestration_engine(
            hub=self.hub,
            execution_context=execution_ctx,
            skill_hub = self.skill_hub,
            storage_memory = self.storage_memory,
            observability = self.observability,
            model_provider = self.model_provider,
            channel_gateway = self.channel_gateway,
        )


    @qfaos_doc.method(
        id="QFAOS.register_security_primitive",
        title="register_security_primitive",
        group="核心类",
        order=11,
        summary="注册一个带策略判断的安全原语。",
    )
    @validate_call
    def register_security_primitive(
        self,
        primitive_id: Annotated[str, Field(min_length=1, description="安全原语的唯一标识符")],
        action: Annotated[Callable[..., object], Field(description="原语执行的动作函数")],
        policy: Annotated[Callable[..., PolicyResult | Awaitable[PolicyResult]], Field(description="决策是否允许执行动作的策略函数")],
    ) -> None:
        """
        注册一个安全原语。
        
        策略函数返回 Allow/Deny/AskTicket 来控制 action 是否执行。
        
        Args:
            primitive_id: 原语 ID，不能为空。
            action: 实际执行业务逻辑的函数。
            policy: 负责安全审计与决策的函数。
            
        Raises:
            QFAInvalidConfigError: 当 primitive_id 为空时抛出。
        """
        normalized_id = primitive_id.strip()
        if not normalized_id:
            raise QFAInvalidConfigError("安全原语 ID 不能为空")

        self.skill_hub.primitive_manager.register(normalized_id, action, policy)

    @qfaos_doc.decorator(
        id="QFAOS.pytool",
        title="QFAOS.pytool",
        group="修饰器与注册入口",
        order=21,
        summary="装饰即注册，把一个函数注册成当前 QFAOS 实例可用的工具能力。",
    )
    @validate_call
    def pytool(
        self,
        tool_id: Annotated[str, Field(min_length=1, description="工具的唯一标识符")],
        domain: Annotated[str, Field(description="工具的域，默认值为 'tool'")] = "tool",
    ) -> Annotated[
        Callable[[Callable[..., object]], Callable[..., object]],
        Field(description="一个把目标函数注册为 QFAOS 工具的装饰器"),
    ]:
        """
        [推荐接口] 装饰即注册：将一个函数标记为工具并自动注册到 QFAOS。
        
        该装饰器集成了元数据推导、运行时校验与自动化注册，是定义自定义工具的最佳实践。
        
        Args:
            tool_id: 工具的唯一 ID，将作为大模型调用的标识。
            
        Returns:
            Callable: 装饰器函数。
        """
        def decorator(func: Callable[..., object]) -> Callable[..., object]:
            desc = SchemaTranslator.func_to_capability_description(func, tool_id, domain)
            self.skill_hub.capability_hub.register_capability(
                desc,
                self.skill_hub.capability_hub.construct_handler(func, desc),
            )
            return func
        return decorator

    @qfaos_doc.method(
        id="QFAOS.register_pytool_instance",
        title="register_pytool_instance",
        group="修饰器与注册入口",
        order=22,
        summary="扫描类实例中被 qfaos_pytool 标记的方法并注册为工具。",
    )
    @validate_call
    def register_pytool_instance(
        self,
        instance: Annotated[object, Field(description="包含 @qfaos_pytool 装饰方法的类实例")],
    ) -> None:
        """
        [推荐接口] 实例注册：自动扫描并注册类实例中所有被 @qfaos_pytool 装饰的方法。
        
        适用于将多个相关工具组织在同一个类中的场景。
        
        Args:
            instance: 目标类实例。
        """
        self.skill_hub.capability_hub.register_instance_capabilities(instance)

    @qfaos_doc.method(
        id="QFAOS.register_pytool",
        title="register_pytool",
        group="修饰器与注册入口",
        order=23,
        summary="注册一个已被 qfaos_pytool 标记过的工具函数。",
    )
    @validate_call
    def register_pytool(
        self,
        func: Annotated[Callable[..., object], Field(description="已被 @qfaos_pytool 标记过的工具函数")],
    ) -> None:
        """
        注册一个工具函数。
        
        该函数会被转换成 SkillHub 兼容的 PyTool 协议对象。
        自动从函数的 @qfaos_pytool 标记中提取工具 ID。
        
        Args:
            func: 目标函数，必须先经过 @qfaos_pytool 装饰。
            
        Raises:
            QFAInvalidConfigError: 当函数未经过标记时抛出。
        """
        if not hasattr(func, "__qfa_capability__"):
            raise QFAInvalidConfigError("工具函数必须先使用 @qfaos_pytool 进行标记")
        
        # 提取标记中的 ID
        desc = cast(object, getattr(func, "__qfa_capability__"))
        assert isinstance(desc, CapabilityDescription)
        self.skill_hub.capability_hub.register_capability(
            desc,
            self.skill_hub.capability_hub.construct_handler(func, desc),
        )

    @qfaos_doc.method(
        id="QFAOS.custom_execute",
        title="custom_execute",
        group="核心类",
        order=12,
        summary="注册默认 logic_id 的编排执行逻辑。",
        examples=(
            "@agent.custom_execute\nasync def execute(event, ctx):\n    session = ctx.get_session_ctx(event.logic_id, event.session_id)\n    await session.send_message(event.channel, 'hello')",
        ),
    )
    @validate_call(config={"arbitrary_types_allowed": True})
    def custom_execute(
        self,
        func: Annotated[
            CustomExecutionHandler,
            Field(description="注册到 default_logic 的执行逻辑"),
        ],
    ) -> Annotated[CustomExecutionHandler, Field(description="原样返回传入的处理函数，便于装饰器链继续使用。")]:
        """
        注册默认 `logic_id=default_logic` 的编排执行逻辑。

        兼容旧用法：

        ```python
        @agent.custom_execute
        async def execute(event, ctx):
            ...
        ```
        """
        self.orchestration_engine.register_logic_handler("default_logic", func)
        return func

    @qfaos_doc.method(
        id="QFAOS.custom_execute_node",
        title="custom_execute_node",
        group="核心类",
        order=13,
        summary="注册指定 logic_id 的编排执行节点。",
        examples=(
            "@agent.custom_execute_node('logic_a')\nasync def execute_a(event, ctx):\n    return None",
        ),
    )
    @validate_call(config={"arbitrary_types_allowed": True})
    def custom_execute_node(
        self,
        logic_id: Annotated[str, Field(min_length=1, description="要注册的 logic_id")],
    ) -> Annotated[
        Callable[[CustomExecutionHandler], CustomExecutionHandler],
        Field(description="一个把目标函数注册到指定 logic_id 的装饰器。"),
    ]:
        """
        注册指定 `logic_id` 的编排执行节点。

        用法：

        ```python
        @agent.custom_execute_node("logic_a")
        async def execute(event, ctx):
            ...
        ```
        """
        normalized_logic_id = logic_id.strip()
        if not normalized_logic_id:
            raise QFAInvalidConfigError("logic_id 不能为空")

        def decorator(handler: CustomExecutionHandler) -> CustomExecutionHandler:
            self.orchestration_engine.register_logic_handler(normalized_logic_id, handler)
            return handler

        return decorator

    @qfaos_doc.method(
        id="QFAOS.custom_route",
        title="custom_route",
        group="核心类",
        order=14,
        summary="注册 Hub 路由函数。",
        examples=(
            "@agent.custom_route\nasync def route(event, hub_ctx):\n    return await hub_ctx.run_logic(event.logic_id, event)",
        ),
    )
    def custom_route(
        self,
        func: Annotated[HubRouteHandler, Field(description="接收 ExecutionEvent 与 HubExecutionContext 的异步路由函数")],
    ) -> Annotated[HubRouteHandler, Field(description="原样返回传入的路由函数，便于装饰器链继续使用。")]:
        """注册 Hub 路由函数。"""
        self.orchestration_engine.register_route_handler(func)
        return func

    @qfaos_doc.method(
        id="QFAOS.set_session_id_resolver",
        title="set_session_id_resolver",
        group="核心类",
        order=15,
        summary="注册自定义会话 ID 解析策略。",
    )
    @validate_call(config={"arbitrary_types_allowed": True})
    def set_session_id_resolver(
        self,
        resolver: Annotated[
            SessionIdResolver,
            Field(description="用于根据 ExecutionEvent 解析 session_id 的自定义函数"),
        ],
    ) -> None:
        """
        注册自定义的 session_id 解析策略。

        解析逻辑在 `OrchestrationHub` 中执行，输入为当前 `ExecutionEvent` 与目标 `logic_id`。

        使用者可通过该接口自由决定“什么范围共享同一套上下文”：
        1. 按用户共享：返回 `actor_id`
        2. 按群/房间共享：返回 `conversation_id`
        3. 全局共享：返回常量
        4. 按业务拼接：例如 `f\"{logic_id}:{actor_id}:{conversation_id}\"`

        Args:
            resolver: 自定义的 session_id 解析函数。
        """
        self.hub.register_session_id_resolver(resolver)

    @qfaos_doc.method(
        id="QFAOS.delete_actor",
        title="delete_actor",
        group="核心类",
        order=16,
        summary="删除指定逻辑 ID 的全部历史记忆数据。",
    )
    @validate_call
    async def delete_actor(
        self,
        logic_id: Annotated[str, Field(min_length=1, description="业务逻辑 ID (Actor)")],
    ) -> None:
        """
        全量清理指定 Actor 的所有历史记忆记录（含热记忆、冷记忆、运行时状态）。
        """
        await self.storage_memory.delete_actor(logic_id)

    @qfaos_doc.method(
        id="QFAOS.delete_session",
        title="delete_session",
        group="核心类",
        order=17,
        summary="删除指定逻辑 ID 与会话 ID 对应的历史记录。",
    )
    @validate_call
    async def delete_session(
        self,
        logic_id: Annotated[str, Field(min_length=1, description="业务逻辑 ID")],
        session_id: Annotated[str, Field(min_length=1, description="会话 ID")],
    ) -> None:
        """
        删除指定会话的所有历史记录。
        """
        await self.storage_memory.delete_session(logic_id, session_id)

    @property
    def primitives(self) -> SecurityPrimitiveManager:
        """
        获取安全原语命名空间对象，可通过 agent.primitives.<primitive_id>(...) 调用原语。
        """
        return self.skill_hub.primitive_manager

    @qfaos_doc.method(
        id="QFAOS.run",
        title="run",
        group="核心类",
        order=18,
        summary="启动 QFAOS 编排引擎。",
    )
    def run(self) -> Annotated[None, Field(description="无返回值；调用后阻塞运行编排引擎")]:
        """
        启动 QFAOS 引擎。
        """
        self.orchestration_engine.run()

    @qfaos_doc.method(
        id="QFAOS.send_req",
        title="send_req",
        group="核心类",
        order=19,
        summary="通过 Python 代码直接向 Agent 发送请求（仅限 Python 渠道）。",
    )
    @validate_call
    def send_req(
        self,
        text: Annotated[str, Field(min_length=1, description="要发送给 Agent 的文本内容")],
        user_id: Annotated[str | None, Field(default=None, description="可选的用户 ID")] = None,
        conversation_id: Annotated[str | None, Field(default=None, description="可选的会话 ID")] = None,
    ) -> Annotated[list[str], Field(description="Agent 返回的文本消息列表")]:
        """
        [仅限 Python 渠道] 模拟用户向 Agent 发送一条消息，并同步获取 Agent 的回复。
        
        该方法常用于编写测试脚本或自动化流程。
        
        Args:
            text: 消息文本。
            user_id: 模拟的用户 ID。
            conversation_id: 模拟的会话 ID。
            
        Returns:
            list[str]: Agent 返回的所有文本消息。
            
        Raises:
            QFAInvalidConfigError: 当当前渠道不是 Python 渠道时抛出。
        """
        from src.channel_gateway.channels.python.direct import DirectChannel
        
        if not isinstance(self.channel_gateway.channel, DirectChannel):
            raise errors.QFAInvalidConfigError("send_req 仅在配置为 Python 渠道时可用。")
            
        return self.channel_gateway.channel.inject_text(
            text=text,
            user_id=user_id,
            conversation_id=conversation_id
        )
