import sys
import threading
import time
import json
from pathlib import Path
from typing import Annotated, cast
from pydantic import Field

# 将项目根目录添加到 sys.path
root_dir = Path(__file__).parent.parent.parent
sys.path.append(str(root_dir))

from src.qfaos import QFAOS
import src.qfaos.config as Config
from src.domain.orchestration import ExecutionEvent
from src.orchestration_engine.context.execution_context import ExecutionContext

# --- Tools Definition ---
def define_tools(agent: QFAOS):
    @agent.pytool(tool_id="add_numbers")
    def _add_numbers(
        a: Annotated[int, Field(description="第一个加数")],
        b: Annotated[int, Field(description="第二个加数")],
    ) -> Annotated[int, Field(description="相加后的结果")]:
        """计算两个数字的和。"""
        return a + b
    _ = _add_numbers

    @agent.pytool(tool_id="get_current_time")
    def _get_current_time() -> Annotated[str, Field(description="当前时间字符串")]:
        """获取当前时间。"""
        from datetime import datetime
        return datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    _ = _get_current_time

# --- Generic Test Runner ---
def run_smoke_test(config_name: str, config_data: dict[str, str]):
    print(f"\n>>> 开始测试场景: {config_name}")
    
    provider = config_data["provider"]
    client_type = config_data["client"]
    model_name = config_data["model_name"]
    api_key = config_data["api_key"]
    base_url = config_data["base_url"]

    # 1. 构造模型配置
    if provider == "openai_sdk":
        if client_type == "Client":
            client_cfg = Config.model.openai_sdk.Client(
                model_name=model_name,
                api_key=api_key,
                base_url=base_url,
                cfg=Config.model.openai_sdk.OpenaiSdkClientConfig(max_tokens=1024)
            )
        elif client_type == "DeepSeekClient":
            client_cfg = Config.model.openai_sdk.DeepSeekClient(
                model_name=model_name,
                api_key=api_key,
                base_url=base_url,
                cfg=Config.model.openai_sdk.OpenaiSdkDeepseekConfig(max_tokens=1024)
            )
        else:
            raise ValueError(f"Unknown client type for openai_sdk: {client_type}")
        model_provider_cfg = Config.model.OpenaiSdkProvider(clients=[client_cfg])
    
    elif provider == "litellm":
        if client_type == "MiniMax":
            client_cfg = Config.model.litellm.MiniMax(
                model_name=model_name,
                api_key=api_key,
                base_url=base_url,
                cfg=Config.model.litellm.LitellmMinimaxConfig(max_tokens=1024)
            )
        elif client_type == "Custom":
            client_cfg = Config.model.litellm.Custom(
                model_name=model_name,
                api_key=api_key,
                base_url=base_url,
                cfg=Config.model.litellm.LitellmCustomConfig(max_tokens=1024)
            )
        else:
            raise ValueError(f"Unknown client type for litellm: {client_type}")
        model_provider_cfg = Config.model.LitellmProvider(clients=[client_cfg])
    
    else:
        raise ValueError(f"Unknown provider: {provider}")

    # 2. 基础配置
    python_channel = Config.channel.Python(
        default_user_id="smoke-test-user",
        default_conversation_id="smoke-test-conv"
    )
    
    memory_cfg = Config.memory.Memory(backend=Config.memory.Backend.InMemory)
    obs_cfg = Config.observability.Jsonl(log_dir="./smoke_test_logs")
    tool_cfg = Config.tools.Pytool(enable=True)
    
    cfg = Config.QFAConfig(
        channel=python_channel,
        model=model_provider_cfg,
        memory=memory_cfg,
        observability=obs_cfg,
        tools=tool_cfg
    )
    
    # 3. 初始化 Agent
    agent = QFAOS(cfg)
    define_tools(agent)
    
    # 4. 注册编排逻辑
    @agent.custom_execute
    async def _smoke_logic(event: ExecutionEvent, ctx: ExecutionContext):
        session_ctx = ctx.get_session_ctx("default_logic", event.session_id)
        print(f"[{config_name}] Agent 收到消息: {event.payload}")
        
        res = await session_ctx.model_ask(model_name=model_name, prompt=event.payload, all_tools=True)
        
        if res.success:
            print(f"[{config_name}] Agent 回复内容: {res.response_text}")
            _ = await session_ctx.send_message(Config.channel.Channel.Python, res.response_text or "模型未返回文本")
        else:
            print(f"[{config_name}] Agent 执行失败: {res.error_message}")
            _ = await session_ctx.send_message(Config.channel.Channel.Python, f"Error: {res.error_message}")
    _ = _smoke_logic

    # 5. 在线程中运行 Agent
    def start_agent():
        try:
            agent.run()
        except Exception as e:
            print(f"[{config_name}] Agent 运行出错: {e}")

    t = threading.Thread(target=start_agent, daemon=True)
    t.start()
    
    time.sleep(1) # 等待启动
    
    try:
        # 6. 测试工具调用
        print(f"[{config_name}] 发送工具调用请求: 请调用 add_numbers 工具计算 12345 + 67890")
        replies = agent.send_req("请调用 add_numbers 工具计算 12345 + 67890")
        print(f"[{config_name}] 收到回复: {replies}")
        
        # 7. 测试文本回答
        print(f"[{config_name}] 发送文本回复请求: 讲个笑话")
        replies = agent.send_req("讲个笑话")
        print(f"[{config_name}] 收到回复: {replies}")
        
    finally:
        from src.channel_gateway.channels.python.direct import DirectChannel
        if isinstance(agent.channel_gateway.channel, DirectChannel):
            agent.channel_gateway.channel.stop()
        t.join(timeout=1)

# --- Main Entry ---
if __name__ == "__main__":
    config_dir = Path(__file__).parent / "configs"
    if not config_dir.exists():
        print(f"配置目录不存在: {config_dir}")
        sys.exit(1)

    config_files = list(config_dir.glob("*.json"))
    if not config_files:
        print(f"在 {config_dir} 下未找到 JSON 配置文件")
        sys.exit(1)

    for config_file in config_files:
        try:
            with open(config_file, "r", encoding="utf-8") as f:
                config_data = cast(dict[str, str], json.load(f))
            run_smoke_test(config_file.name, config_data)
        except Exception as e:
            print(f"处理配置文件 {config_file.name} 时发生异常: {e}")
            import traceback
            traceback.print_exc()
