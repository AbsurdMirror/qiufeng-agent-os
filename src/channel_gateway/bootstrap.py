
from src.channel_gateway.exports import ChannelGatewayExports
from src.channel_gateway.channels.feishu.long_connection import (
    parse_feishu_long_connection_event,
    run_feishu_long_connection,
)
from src.channel_gateway.channels.feishu.sender import FeishuAsyncSender
from src.channel_gateway.channels.feishu.webhook import receive_feishu_webhook
from src.channel_gateway.core.nonebot_runtime import initialize_nonebot2
from src.channel_gateway.core.session.context import session_context_controller
from src.qfaos.config import QFAConfig
from src.observability_hub.exports import ObservabilityHubExports

def initialize(
    host: str,
    port: int,
    feishu_settings: QFAConfig.Channel.Feishu | None = None,
    observability: ObservabilityHubExports | None = None,
) -> ChannelGatewayExports:
    """
    渠道适配层 (Channel Gateway) 的初始化引导函数。
    
    此函数会被 `src.app.bootstrap` 在应用启动时调用。它负责：
    1. 初始化底层的机器人框架（如 NoneBot2）并绑定网络监听地址。
    2. 探测并初始化特定渠道（如飞书长连接 SDK）的运行环境。
    3. 收集并暴露所有与渠道事件相关的"入口函数"和"解析器"，
       供上层（如 App 层的长连接 runner 或 webhook server）调用。
       
    Args:
        host: NoneBot2 需要绑定的主机地址
        port: NoneBot2 需要绑定的端口
        feishu_settings: 飞书应用配置，用于初始化发送器
        
    Returns:
        ChannelGatewayExports: 包含该层所有关键实例和方法引用的强类型数据类
    """
    if feishu_settings:
        feishu_sender = FeishuAsyncSender(
            app_id=feishu_settings.app_id, 
            app_secret=feishu_settings.app_secret,
            mock_mode=False,
            observability=observability
        )
    else:
        feishu_sender = FeishuAsyncSender(mock_mode=True, observability=observability)

    return ChannelGatewayExports(
        layer="channel_gateway",
        status="initialized",
        nonebot2=initialize_nonebot2(host=host, port=port),
        feishu_long_connection_parser=parse_feishu_long_connection_event,
        run_feishu_long_connection=run_feishu_long_connection,
        feishu_webhook_entry=receive_feishu_webhook,
        feishu_sender=feishu_sender,
        # T4 新增：利用导出口（Exports）统一对外暴露出刚才实例化的全局单例 session_context_controller
        # 这就相当于给外面的老总们（编排引擎等模块）配了直接查户口的接口，免得乱 import
        session_context=session_context_controller,
    )