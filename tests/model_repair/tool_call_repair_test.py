import sys
import threading
import json
import asyncio
from pathlib import Path
from typing import NamedTuple, cast, Annotated
from pydantic import Field

# 将项目根目录添加到 sys.path
root_dir = Path(__file__).parent.parent.parent
sys.path.append(str(root_dir))

from src.qfaos import QFAOS
import src.qfaos.config as Config
from src.domain.orchestration import ExecutionEvent
from src.orchestration_engine.context.execution_context import ExecutionContext
from src.domain.models import ModelErrorCode, ModelRepairStrategy, ModelResponse

# --- Global Stats ---
class RepairTestResult(NamedTuple):
    scenario: str
    model_name: str
    success: bool
    attempts: int
    error: str | None = None

global_repair_results: list[RepairTestResult] = []

# --- Tools Definition ---
def define_tools(agent: QFAOS):
    @agent.pytool(tool_id="complex_tool")
    def _complex_tool(
        required_field: Annotated[str, Field(description="这是一个必须提供的字段")],
        optional_field: Annotated[int, Field(description="这是一个可选字段", default=0)],
    ) -> Annotated[str, Field(description="执行结果")]:
        """执行一个复杂的任务，需要提供 required_field。"""
        _ = optional_field
        return f"Success with {required_field}"
    _ = _complex_tool

# --- Generic Test Runner ---
async def run_tool_call_repair_test(config_name: str, config_data: dict[str, str]):
    print(f"\n>>> 开始测试场景: {config_name} (TOOL_CALL_PARSE_ERROR)")
    
    provider = config_data["provider"]
    client_type = config_data["client"]
    model_name = config_data["model_name"]
    api_key = config_data["api_key"]
    base_url = config_data["base_url"]

    # 1. 构造模型配置
    if provider == "openai_sdk":
        if client_type == "Client":
            client_cfg = Config.model.openai_sdk.Client(
                model_name=model_name, api_key=api_key, base_url=base_url,
                cfg=Config.model.openai_sdk.OpenaiSdkClientConfig(max_tokens=1024)
            )
        elif client_type == "DeepSeekClient":
            client_cfg = Config.model.openai_sdk.DeepSeekClient(
                model_name=model_name, api_key=api_key, base_url=base_url,
                cfg=Config.model.openai_sdk.OpenaiSdkDeepseekConfig(max_tokens=1024)
            )
        elif client_type == "MiniMaxClient":
            client_cfg = Config.model.openai_sdk.MiniMaxClient(
                model_name=model_name, api_key=api_key, base_url=base_url,
                cfg=Config.model.openai_sdk.OpenaiSdkMinimaxConfig(max_tokens=1024)
            )
        else:
            raise ValueError(f"Unknown client type for openai_sdk: {client_type}")
        model_provider_cfg = Config.model.OpenaiSdkProvider(clients=[client_cfg])
    
    elif provider == "litellm":
        if client_type == "MiniMax":
            client_cfg = Config.model.litellm.MiniMax(
                model_name=model_name, api_key=api_key, base_url=base_url,
                cfg=Config.model.litellm.LitellmMinimaxConfig(max_tokens=1024)
            )
        elif client_type == "Custom":
            client_cfg = Config.model.litellm.Custom(
                model_name=model_name, api_key=api_key, base_url=base_url,
                cfg=Config.model.litellm.LitellmCustomConfig(max_tokens=1024)
            )
        else:
            raise ValueError(f"Unknown client type for litellm: {client_type}")
        model_provider_cfg = Config.model.LitellmProvider(clients=[client_cfg])
    
    else:
        raise ValueError(f"Unknown provider: {provider}")

    # 2. 基础配置
    cfg = Config.QFAConfig(
        channel=Config.channel.Python(default_user_id="repair-test-user", default_conversation_id="repair-test-conv"),
        model=model_provider_cfg,
        memory=Config.memory.Memory(backend=Config.memory.Backend.InMemory),
        observability=Config.observability.Jsonl(log_dir="./tests/logs/repair_test_logs"),
        tools=Config.tools.Pytool(enable=True)
    )
    
    # 3. 初始化 Agent
    agent = QFAOS(cfg)
    define_tools(agent)
    
    test_success = False
    test_error = None
    repair_attempts = 0

    @agent.custom_execute
    async def _repair_logic(event: ExecutionEvent, ctx: ExecutionContext):
        nonlocal test_success, test_error, repair_attempts
        session_ctx = ctx.get_session_ctx("default_logic", event.session_id)
        
        # 强制设置修复配置：针对工具解析错误，允许 2 次 PROMPT 修复
        repair_config = Config.model.ModelRepairConfig(
            repair_strategies={
                ModelErrorCode.TOOL_CALL_PARSE_ERROR: [(ModelRepairStrategy.TOOL_CALL_ERROR_PROMPT, 2)],
                ModelErrorCode.OUTPUT_SCHEMA_ERROR: [(ModelRepairStrategy.OUTPUT_SCHEMA_ERROR_PROMPT, 2)]
            }
        )
        
        # 构造一个诱导模型产生类型错误的 prompt
        prompt = (
            "【任务】：调用 `complex_tool` 工具。\n"
            "【故意制造错误】：请在第一次回复时，发起工具调用，但请故意给 `optional_field` 参数提供一个字符串值（例如：\"wrong_type\"），而不是要求的整数类型。\n"
            "【修正】：当你收到系统的类型报错提示后，请在第二次回复中修正它，给 `optional_field` 一个正确的整数值（例如：123）。"
        )
        
        res: ModelResponse = await session_ctx.model_ask(
            model_name=model_name, 
            prompt=prompt, 
            all_tools=True,
            repair_config=repair_config
        )
        
        # 统计修复次数 (无论最终是否成功)
        if res.repaired_context_blocks:
            repair_attempts = len(
                [
                    b for b in res.repaired_context_blocks
                    if getattr(b, "source", "") == "repair_experience"
                ]
            )
            print(f"[{config_name}] 检测到修复尝试，次数: {repair_attempts}")

        if res.success and res.tool_calls:
            print(f"[{config_name}] 最终成功获取工具调用: {res.tool_calls}")
            if repair_attempts > 0:
                test_success = True
            else:
                print(f"[{config_name}] 模型直接返回了正确结果，未触发修复（模型未按要求故意出错）。")
                test_success = False
                test_error = "No repair triggered"
        else:
            test_success = False
            test_error = res.error_message or f"No tool calls. Content: {res.content}"
            print(f"[{config_name}] 测试失败: {test_error}")
    _ = _repair_logic

    # 4. 运行 Agent
    def start_agent():
        try:
            agent.run()
        except Exception as e:
            print(f"[{config_name}] Agent 运行出错: {e}")

    t = threading.Thread(target=start_agent, daemon=True)
    t.start()
    await asyncio.sleep(1)
    
    try:
        _ = agent.send_req("start")
    finally:
        from src.channel_gateway.channels.python.direct import DirectChannel
        if isinstance(agent.channel_gateway.channel, DirectChannel):
            agent.channel_gateway.channel.stop()
        t.join(timeout=2)

    global_repair_results.append(RepairTestResult(
        scenario="TOOL_CALL_PARSE_ERROR",
        model_name=model_name,
        success=test_success,
        attempts=repair_attempts,
        error=test_error
    ))

async def main():
    config_dir = Path("tests/smoke/configs")
    config_files = list(config_dir.glob("*.json"))
    
    for config_file in config_files:
        try:
            with open(config_file, "r", encoding="utf-8") as f:
                config_data = cast(dict[str, str], json.load(f))
            await run_tool_call_repair_test(config_file.name, config_data)
        except Exception as e:
            print(f"Error testing {config_file.name}: {e}")

    # 打印汇总表
    print("\n" + "="*100)
    print(f"{'模型名称':<30} | {'场景':<25} | {'状态':<10} | {'修复次数':<10} | {'备注'}")
    print("-" * 100)
    for res in global_repair_results:
        status = "PASS" if res.success else "FAIL"
        print(f"{res.model_name:<30} | {res.scenario:<25} | {status:<10} | {res.attempts:<10} | {res.error or '-'}")
    print("="*100 + "\n")

if __name__ == "__main__":
    asyncio.run(main())
