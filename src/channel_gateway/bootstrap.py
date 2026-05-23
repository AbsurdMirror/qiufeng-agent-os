from src.channel_gateway.exports import ChannelGatewayExports
from src.channel_gateway.channels.http.local_debug import HttpDebugChannel
from src.channel_gateway.core.nonebot_runtime import initialize_nonebot2
import src.qfaos.config as config
from src.observability_hub.exports import ObservabilityHubExports

def initialize(
    observability: ObservabilityHubExports,
    host: str,
    port: int,
    channel_config: config.channel.Feishu | config.channel.HTTP | config.channel.Python | None = None,
) -> ChannelGatewayExports:
    """
    渠道适配层 (Channel Gateway) 的初始化引导函数。
    
    此函数会被 `src.app.bootstrap` 在应用启动时调用。它负责：
    1. 初始化底层的机器人框架（如 NoneBot2）并绑定网络监听地址。
    2. 根据配置实例化对应的渠道处理器（实现 IChannel 接口）。
    3. 组装并返回强类型的 ChannelGatewayExports 对象。
       
    Args:
        observability: 观测性中心导出接口
        host: NoneBot2 需要绑定的主机地址
        port: NoneBot2 需要绑定的端口
        channel_config: 当前启用的渠道配置
        
    Returns:
        ChannelGatewayExports: 包含该层所有关键实例和方法引用的强类型数据类
    """
    if isinstance(channel_config, config.channel.Feishu):
        # 始终初始化 NoneBot2，因为 Webhook 模式依赖它
        nb2 = initialize_nonebot2(host=host, port=port)
        
        if channel_config.mode == config.channel.feishu.Mode.LongConnection:
            from src.channel_gateway.channels.feishu.long_connection import (
                FeishuLongConnectionChannel,
            )

            channel = FeishuLongConnectionChannel(channel_config, observability)
        elif channel_config.mode == config.channel.feishu.Mode.Webhook:
            from src.channel_gateway.channels.feishu.webhook import FeishuWebhookChannel

            channel = FeishuWebhookChannel(channel_config, observability, nb2)
        else:
            raise ValueError(f"暂不支持的飞书运行模式: {channel_config.mode}")

        return ChannelGatewayExports(
            layer="channel_gateway",
            status="initialized",
            active_channel=config.channel.Channel.Feishu,
            channel=channel,
            nonebot2=nb2
        )

    if isinstance(channel_config, config.channel.HTTP):
        return ChannelGatewayExports(
            layer="channel_gateway",
            status="initialized",
            active_channel=config.channel.Channel.HTTP,
            channel=HttpDebugChannel(channel_config, observability),
            nonebot2=None,
        )

    if isinstance(channel_config, config.channel.Python):
        from src.channel_gateway.channels.python.direct import DirectChannel

        return ChannelGatewayExports(
            layer="channel_gateway",
            status="initialized",
            active_channel=config.channel.Channel.Python,
            channel=DirectChannel(channel_config, observability),
            nonebot2=None,
        )

    raise ValueError(f"暂不支持的 channel 配置: {type(channel_config).__name__}")
