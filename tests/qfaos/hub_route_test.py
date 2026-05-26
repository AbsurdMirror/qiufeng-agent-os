import sys
import threading
import time
from pathlib import Path
from typing import cast

# 将项目根目录添加到 sys.path
root_dir = Path(__file__).parent.parent.parent
sys.path.append(str(root_dir))

from src.qfaos.qfaos import QFAOS
import src.qfaos.config as Config
from src.domain.orchestration import ExecutionEvent, AgentResult, AgentSignal, CustomExecutionReturn
from src.orchestration_engine.context.execution_context import ExecutionContext
from src.orchestration_engine.context.hub_execution_context import HubExecutionContext


def build_agent() -> QFAOS:
    client_cfg = Config.model.openai_sdk.Client(
        model_name="dummy-model",
        api_key="dummy-key",
        base_url="https://example.com/v1",
        cfg=Config.model.openai_sdk.OpenaiSdkClientConfig(max_tokens=16),
    )
    cfg = Config.QFAConfig(
        channel=Config.channel.Python(
            default_user_id="hub-test-user",
            default_conversation_id="hub-test-conv",
        ),
        model=Config.model.OpenaiSdkProvider(clients=[client_cfg]),
        memory=Config.memory.Memory(backend=Config.memory.Backend.InMemory),
        observability=Config.observability.Jsonl(log_dir="./tests/logs/hub_route_test_logs"),
        tools=Config.tools.Pytool(enable=True),
    )
    return QFAOS(cfg)


def main() -> None:
    agent = build_agent()
    agent.set_session_id_resolver(lambda _event, logic_id: f"stable::{logic_id}")
    logic_a_counts: list[int] = []
    logic_b_counts: list[int] = []

    @agent.custom_execute_node("logic_a")
    async def _logic_a(event: ExecutionEvent, ctx: ExecutionContext) -> AgentResult[dict[str, int]]:
        session_ctx = ctx.get_session_ctx("logic_a", event.session_id)
        count = cast(int, session_ctx.state.get("count", 0)) + 1
        session_ctx.state["count"] = count
        logic_a_counts.append(count)
        return AgentResult(data={"count": count}, signal=AgentSignal.CONTINUE)
    _ = _logic_a

    @agent.custom_execute_node("logic_b")
    async def _logic_b(event: ExecutionEvent, ctx: ExecutionContext) -> AgentResult[dict[str, int]]:
        session_ctx = ctx.get_session_ctx("logic_b", event.session_id)
        count = cast(int, session_ctx.state.get("count", 0)) + 1
        session_ctx.state["count"] = count
        logic_b_counts.append(count)
        _ = await session_ctx.send_message(Config.channel.Channel.Python, f"logic_b:{count}")
        return AgentResult(data={"count": count}, signal=AgentSignal.FINISH)
    _ = _logic_b

    @agent.custom_route
    async def _route(event: ExecutionEvent, hub: HubExecutionContext) -> CustomExecutionReturn:
        runtime_ctx = await hub.load_runtime_context("logic_a", event)
        result = await hub.execute_loaded("logic_a", event, runtime_ctx)
        await hub.persist_runtime_context(runtime_ctx)
        if result is not None and result.signal == AgentSignal.CONTINUE:
            return await hub.run_logic("logic_b", event)
        return result
    _ = _route

    def start_agent() -> None:
        agent.run()

    t = threading.Thread(target=start_agent, daemon=True)
    t.start()
    time.sleep(1)

    first_reply = agent.send_req("第一次")
    second_reply = agent.send_req("第二次")

    if first_reply != ["logic_b:1"]:
        raise AssertionError(f"unexpected first reply: {first_reply}")
    if second_reply != ["logic_b:2"]:
        raise AssertionError(f"unexpected second reply: {second_reply}")
    if logic_a_counts != [1, 2]:
        raise AssertionError(f"logic_a counts mismatch: {logic_a_counts}")
    if logic_b_counts != [1, 2]:
        raise AssertionError(f"logic_b counts mismatch: {logic_b_counts}")

    print("hub_route_test passed")


if __name__ == "__main__":
    main()
