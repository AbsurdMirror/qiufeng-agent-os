from src.model_provider.exports import ModelProviderExports
from src.model_provider.litellm.router import LiteLLMModelProvider
from src.observability_hub.exports import ObservabilityHubExports


def initialize(observability: ObservabilityHubExports) -> ModelProviderExports:
    """
    模型抽象层 (Model Provider) 的初始化引导函数。
    
    此函数会被 `src.app.bootstrap` 在应用启动时调用。它负责：
    初始化底层的模型客户端，并暴露代理方法供编排引擎调用。
    """
    # T4: MP-P0-01, MP-P0-02
    # 默认情况下不注册任何具体 Inner Client，Router 会在请求 'default' 模型时自动触发内聚的 Mock 逻辑。
    client = LiteLLMModelProvider(clients={}, client_configs={}, observability=observability)
    return ModelProviderExports(
        layer="model_provider",
        status="initialized",
        client=client,
    )
