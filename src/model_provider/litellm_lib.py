import litellm

def _patch_litellm_model_cost():
    """
    手动向 litellm 注册 MiniMax 系列模型的成本和元数据信息。
    采用幂等设计，确保多次导入只初始化一次。
    """
    # 检查是否已经注入过
    if "minimax/MiniMax-M2.7" in litellm.model_cost: #pyright: ignore[reportUnknownMemberType]
        return

    # 基础定价配置
    base_config: dict[str, int | float | str] = {
        "max_tokens": 64 * 1024,
        "input_cost_per_token": 0.000001,
        "output_cost_per_token": 0.000002,
    }

    # 需要注册的模型列表
    models = [
        "minimax/MiniMax-M2.7",
        "minimax/MiniMax-M2.7-highspeed",
        "minimax/MiniMax-M2.5-highspeed",
    ]

    for model_key in models:
        # 为每个 Key 创建独立的字典对象，并修复 model_name 匹配问题
        model_config = base_config.copy()
        model_config["model_name"] = model_key
        # 去掉前缀作为 lite_llm_model_name (如果 litellm 内部逻辑需要)
        model_config["lite_llm_model_name"] = model_key.split("/")[-1]
        
        litellm.model_cost[model_key] = model_config # pyright: ignore[reportUnknownMemberType]

# 执行补丁
_patch_litellm_model_cost()

def register_model_cost(
    model_name: str,
    max_tokens: int,
    input_cost_per_token: float = 0.0,
    output_cost_per_token: float = 0.0,
) -> None:
    """
    动态向 litellm 注册模型的成本和元数据信息。
    """
    if model_name in litellm.model_cost: # pyright: ignore[reportUnknownMemberType]
        return

    litellm.model_cost[model_name] = { # pyright: ignore[reportUnknownMemberType]
        "max_tokens": max_tokens,
        "input_cost_per_token": input_cost_per_token,
        "output_cost_per_token": output_cost_per_token,
        "model_name": model_name,
        "lite_llm_model_name": model_name.split("/")[-1],
    }

# 重新导出 litellm，供项目内其他模块使用
__all__ = ["litellm", "register_model_cost"]
