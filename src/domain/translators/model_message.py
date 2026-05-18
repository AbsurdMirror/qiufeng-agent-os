from src.domain.models import ModelResponse
from src.domain.orchestration import ModelExecutionOutput

def response_to_execute_output(response: ModelResponse) -> ModelExecutionOutput:
    """将模型原始响应转化为编排层结构化输出。"""
    return ModelExecutionOutput(
        model_response=response,
        assistant_message=response.assistant_message,
        tool_calls=response.tool_calls,
    )
