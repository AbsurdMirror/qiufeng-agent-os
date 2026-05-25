import sys
import threading
import time
import json
from pathlib import Path
from typing import Annotated, cast, NamedTuple
from pydantic import Field

# --- Global Stats ---
class TestResult(NamedTuple):
    scenario: str
    tool_call: bool
    text_reply: bool
    reasoning_check: bool
    error: str | None = None

global_test_results: list[TestResult] = []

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
def run_smoke_test(config_name: str, config_data: dict[str, str], reasoning_split: bool | None = None, thinking_enabled: bool | None = None):
    scenario_parts = [config_name]
    if reasoning_split is not None:
        scenario_parts.append(f"reasoning_split={reasoning_split}")
    if thinking_enabled is not None:
        scenario_parts.append(f"thinking={thinking_enabled}")
    
    test_scenario = f"{' ('.join(scenario_parts)}"
    if len(scenario_parts) > 1:
        test_scenario += ")"
    
    print(f"\n>>> 开始测试场景: {test_scenario}")
    
    # 局部统计
    tool_call_ok = False
    text_reply_ok = False
    reasoning_check_ok = True
    test_error: str | None = None

    provider = config_data["provider"]
    client_type = config_data["client"]
    model_name = config_data["model_name"]
    api_key = config_data["api_key"]
    base_url = config_data["base_url"]

    try:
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
                thinking_cfg = None
                if thinking_enabled is not None:
                    thinking_cfg = Config.model.openai_sdk.OpenaiSdkDeepseekThinkingConfig(
                        type="enabled" if thinking_enabled else "disabled"
                    )
                
                client_cfg = Config.model.openai_sdk.DeepSeekClient(
                    model_name=model_name,
                    api_key=api_key,
                    base_url=base_url,
                    cfg=Config.model.openai_sdk.OpenaiSdkDeepseekConfig(
                        max_tokens=1024,
                        thinking=thinking_cfg
                    )
                )
            elif client_type == "MiniMaxClient":
                client_cfg = Config.model.openai_sdk.MiniMaxClient(
                    model_name=model_name,
                    api_key=api_key,
                    base_url=base_url,
                    cfg=Config.model.openai_sdk.OpenaiSdkMinimaxConfig(
                        max_tokens=1024,
                        reasoning_split=reasoning_split if reasoning_split is not None else True
                    )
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
                    cfg=Config.model.litellm.LitellmMinimaxConfig(
                        max_tokens=1024,
                        reasoning_split=reasoning_split if reasoning_split is not None else True
                    )
                )
            elif client_type == "Custom":
                client_cfg = Config.model.litellm.Custom(
                    model_name=model_name,
                    api_key=api_key,
                    base_url=base_url,
                    cfg=Config.model.litellm.LitellmCustomConfig(
                        max_tokens=1024
                    )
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
        obs_cfg = Config.observability.Jsonl(log_dir="./tests/logs/smoke_test_logs")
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
                if res.reasoning_content:
                    print(f"[{config_name}] Agent 思考过程: {res.reasoning_content}")
                
                # 验证 MiniMax reasoning_split 逻辑
                is_minimax = (provider == "litellm" and client_type == "MiniMax") or \
                            (provider == "openai_sdk" and client_type == "MiniMaxClient")
                
                if is_minimax:
                    nonlocal reasoning_check_ok
                    if reasoning_split:
                        if res.reasoning_content:
                            print(f"[{config_name}] [验证通过] reasoning_split=True 且收到了推理内容")
                        else:
                            print(f"[{config_name}] [注意] reasoning_split=True 但未收到推理内容（可能未触发思考）")
                            reasoning_check_ok = False
                    else:
                        # 当 reasoning_split=False 时，思考内容应该混杂在 content 中
                        content = res.content or ""
                        if "<think>" in content:
                            print(f"[{config_name}] [验证通过] reasoning_split=False 且在正文中发现了思考标签")
                        elif res.reasoning_content:
                            # 容错：如果模型没有把思考放进 content，但我们的 Adapter 依然从额外字段抓到了它，也算通过
                            print(f"[{config_name}] [验证通过] reasoning_split=False 虽然正文无标签，但 Adapter 从额外字段抓取到了思考内容")
                        else:
                            print(f"[{config_name}] [注意] reasoning_split=False 且任何地方都没发现思考内容")
                            reasoning_check_ok = False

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
            
            # 检查是否有错误
            has_error = any("Error:" in str(r) for r in replies)
            if not has_error and any("80235" in str(r) for r in replies):
                tool_call_ok = True
            elif has_error:
                test_error = next((str(r) for r in replies if "Error:" in str(r)), "Unknown Error")
            
            # 7. 测试文本回答
            print(f"[{config_name}] 发送文本回复请求: 讲个笑话")
            replies = agent.send_req("讲个笑话")
            print(f"[{config_name}] 收到回复: {replies}")
            
            has_error = any("Error:" in str(r) for r in replies)
            if not has_error and replies and len(replies) > 0:
                text_reply_ok = True
            elif has_error and not test_error: # 优先保留第一个错误
                test_error = next((str(r) for r in replies if "Error:" in str(r)), "Unknown Error")

            # 8. 测试复杂文本回答
            print(f"[{config_name}] 发送复杂文本回复请求")
            replies = agent.send_req("思考并且回答: 0.999... 和 1是一样的吗")
            print(f"[{config_name}] 收到回复: {replies}")
            
            has_error = any("Error:" in str(r) for r in replies)
            if has_error and not test_error:
                test_error = next((str(r) for r in replies if "Error:" in str(r)), "Unknown Error")

        finally:
            from src.channel_gateway.channels.python.direct import DirectChannel
            if isinstance(agent.channel_gateway.channel, DirectChannel):
                agent.channel_gateway.channel.stop()
            t.join(timeout=1)

    except Exception as e:
        test_error = str(e)
        print(f"[{config_name}] 测试异常: {e}")

    # 记录最终结果
    global_test_results.append(TestResult(
        scenario=test_scenario,
        tool_call=tool_call_ok,
        text_reply=text_reply_ok,
        reasoning_check=reasoning_check_ok,
        error=test_error
    ))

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
            
            provider = config_data.get("provider")
            client = config_data.get("client")

            # 对于 MiniMax 供应商，遍历开启和关闭思考分离模式
            is_minimax_config = (provider == "litellm" and client == "MiniMax") or \
                                (provider == "openai_sdk" and client == "MiniMaxClient")
            
            # 对于 DeepSeek (OpenAI SDK)，遍历开启和关闭思考模式
            is_deepseek_openai = (provider == "openai_sdk" and client == "DeepSeekClient")

            if is_minimax_config:
                # 开启思考分离 (True)
                run_smoke_test(config_file.name, config_data, reasoning_split=True)
                # 关闭思考分离 (False)
                run_smoke_test(config_file.name, config_data, reasoning_split=False)
            elif is_deepseek_openai:
                # 开启思考模式
                run_smoke_test(config_file.name, config_data, thinking_enabled=True)
                # 关闭思考模式
                run_smoke_test(config_file.name, config_data, thinking_enabled=False)
            else:
                run_smoke_test(config_file.name, config_data)
                
        except Exception as e:
            print(f"处理配置文件 {config_file.name} 时发生异常: {e}")
            import traceback
            traceback.print_exc()

    # --- Print Summary Table ---
    print("\n" + "="*100)
    print(f"{'测试场景':<50} | {'工具调用':<8} | {'文本回复':<8} | {'思考验证':<8} | {'错误信息'}")
    print("-" * 100)
    for res in global_test_results:
        tool_status = "OK" if res.tool_call else "FAIL"
        text_status = "OK" if res.text_reply else "FAIL"
        reason_status = "OK" if res.reasoning_check else "FAIL"
        err_msg = res.error if res.error else "-"
        print(f"{res.scenario[:50]:<50} | {tool_status:<8} | {text_status:<8} | {reason_status:<8} | {err_msg}")
    print("="*100 + "\n")
