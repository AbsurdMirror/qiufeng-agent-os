from __future__ import annotations

import argparse
import json
from collections.abc import Iterable

import httpx


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="手动测试 bill_management_agent 的 HTTP 模式")
    parser.add_argument("--host", default="127.0.0.1", help="HTTP 服务地址")
    parser.add_argument("--port", type=int, default=28088, help="HTTP 服务端口")
    parser.add_argument("--route", default="/send", help="HTTP 服务路由")
    parser.add_argument("--user-id", default="manual-http-user", help="默认 user_id")
    parser.add_argument("--session-id", default="manual-http-session", help="默认 session_id")
    parser.add_argument(
        "--scenario",
        choices=("interactive", "cli-smoke", "ai-smoke", "full-smoke"),
        default="interactive",
        help="测试场景：interactive 为手动输入，其余为内置冒烟序列。",
    )
    parser.add_argument("--message", help="发送单条消息后退出")
    return parser


def _scenario_messages(name: str) -> list[str]:
    if name == "cli-smoke":
        return [
            "/list_categories",
            "/add_category 餐饮",
            "/list_categories",
            "/add_bill 餐饮 88.5 2026-05-17 火锅聚餐",
            "/query_bills",
            "/get_statistics",
        ]
    if name == "ai-smoke":
        return [
            "今天中午吃火锅花了88.5元，记到餐饮，备注火锅聚餐",
            "帮我查一下刚才那笔账单",
            "帮我统计一下当前账单情况",
        ]
    if name == "full-smoke":
        return [
            "/add_category 餐饮",
            "今天几号",
            "当前有哪些账单分类",
            "今天中午吃火锅花了88.5元，记到餐饮，备注火锅聚餐",
            "再记一笔，今天打车花了26元，分类先用未分类，备注下雨打车",
            "帮我查一下刚才那笔账单",
            "把刚才那笔账单金额改成29元，备注改成下雨打车到公司",
            "帮我列出所有账单",
            "帮我统计一下当前账单情况",
            "把刚才那笔账单删除掉",
            "/get_statistics",
        ]
    return []


def _post_message(
    client: httpx.Client,
    *,
    base_url: str,
    user_id: str,
    session_id: str,
    text: str,
) -> dict[str, object]:
    response = client.post(
        base_url,
        json={
            "text": text,
            "user_id": user_id,
            "session_id": session_id,
        },
        timeout=180.0,
    )
    response.raise_for_status()
    return dict(response.json())


def _print_exchange(text: str, result: dict[str, object]) -> None:
    print("\n" + "=" * 80)
    print(f"发送: {text}")
    print("-" * 80)
    print(json.dumps(result, ensure_ascii=False, indent=2))


def _run_batch(
    *,
    client: httpx.Client,
    base_url: str,
    user_id: str,
    session_id: str,
    messages: Iterable[str],
) -> None:
    for message in messages:
        result = _post_message(
            client,
            base_url=base_url,
            user_id=user_id,
            session_id=session_id,
            text=message,
        )
        _print_exchange(message, result)


def main() -> None:
    args = _build_parser().parse_args()
    base_url = f"http://{args.host}:{args.port}{args.route}"

    with httpx.Client() as client:
        if args.message:
            result = _post_message(
                client,
                base_url=base_url,
                user_id=args.user_id,
                session_id=args.session_id,
                text=args.message,
            )
            _print_exchange(args.message, result)
            return

        if args.scenario != "interactive":
            _run_batch(
                client=client,
                base_url=base_url,
                user_id=args.user_id,
                session_id=args.session_id,
                messages=_scenario_messages(args.scenario),
            )
            return

        print("进入交互模式，输入空行或 Ctrl+C 退出。")
        while True:
            try:
                text = input("你> ").strip()
            except (EOFError, KeyboardInterrupt):
                print("\n退出交互模式。")
                return
            if not text:
                print("退出交互模式。")
                return
            result = _post_message(
                client,
                base_url=base_url,
                user_id=args.user_id,
                session_id=args.session_id,
                text=text,
            )
            _print_exchange(text, result)


if __name__ == "__main__":
    main()
