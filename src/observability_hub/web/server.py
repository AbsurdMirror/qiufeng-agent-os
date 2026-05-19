import asyncio
import json
import os
import argparse
from pathlib import Path
from typing import cast

import aiohttp
from aiohttp import web

# 默认日志路径
DEFAULT_LOG_FILE = "logs/debug_trace.jsonl"

async def get_index(_request: web.Request) -> web.StreamResponse:
    """提供前端 HTML 页面。"""
    index_path = Path(__file__).parent / "index.html"
    if not index_path.exists():
        return web.Response(text="index.html not found", status=404)
    return web.FileResponse(index_path)

async def get_logs(request: web.Request) -> web.Response:
    """
    历史日志查询 API。
    支持过滤：levels, events, trace_id, q
    支持分页：limit, offset
    """
    query = request.query
    levels = set(query.get("levels", "").split(",")) if query.get("levels") else None
    events = set(query.get("events", "").split(",")) if query.get("events") else None
    trace_id = query.get("trace_id")
    keyword = query.get("q", "").lower()
    limit = int(query.get("limit", 100))
    offset = int(query.get("offset", 0))

    log_file_str = cast(str, request.app.get("log_file", DEFAULT_LOG_FILE))
    log_file = Path(log_file_str)
    
    if not log_file.exists():
        return web.json_response({"items": [], "total_count_hint": 0})

    items: list[dict[str, object]] = []
    skipped = 0

    all_lines: list[str] = []
    # 尝试读取主文件和备份文件 (.1, .2) 以获得更多历史
    files_to_read = [log_file]
    for i in range(1, 3):
        bak = log_file.with_suffix(f"{log_file.suffix}.{i}")
        if bak.exists():
            files_to_read.append(bak)

    for fpath in files_to_read:
        with open(fpath, "r", encoding="utf-8") as f:
            lines = f.readlines()
            all_lines.extend(reversed(lines))

    for line in all_lines:
        try:
            record = cast(dict[str, object], json.loads(line))
            
            # 兼容性处理：提取 event_name
            event_name = cast(str | None, record.get("event_name"))
            payload_obj = record.get("payload")
            if not event_name and isinstance(payload_obj, dict):
                payload = cast(dict[str, object], payload_obj)
                event_val = payload.get("event")
                if isinstance(event_val, dict):
                    ev_dict = cast(dict[str, object], event_val)
                    event_name = cast(str | None, ev_dict.get("v"))
                elif isinstance(event_val, str):
                    event_name = event_val
            
            # 为了前端显示一致，补全字段
            if event_name:
                record["event_name"] = event_name
            else:
                record["event_name"] = cast(str, record.get("event_name", "unknown"))

            # 过滤逻辑
            if levels and cast(str, record.get("level")) not in levels:
                continue
            if events and cast(str, record.get("event_name")) not in events:
                continue
            if trace_id and cast(str, record.get("trace_id")) != trace_id:
                continue
            if keyword:
                payload_str = json.dumps(record.get("payload", ""), ensure_ascii=False).lower()
                if keyword not in payload_str and \
                   keyword not in cast(str, record.get("event_name", "")).lower() and \
                   keyword not in cast(str, record.get("trace_id", "")).lower():
                    continue
            
            if skipped < offset:
                skipped += 1
                continue
            
            items.append(record)
            if len(items) >= limit:
                break
        except Exception:
            continue

    return web.json_response({
        "items": items,
        "total_count_hint": len(all_lines)
    })

async def get_metadata(request: web.Request) -> web.Response:
    """获取 event_name 和 trace_id 的去重建议列表。"""
    log_file_str = cast(str, request.app.get("log_file", DEFAULT_LOG_FILE))
    log_file = Path(log_file_str)
    
    events: set[str] = set()
    trace_ids: set[str] = set()
    
    if log_file.exists():
        # 扫描最近的 2000 条记录来生成建议
        all_lines: list[str] = []
        with open(log_file, "r", encoding="utf-8") as f:
            # 简单处理：读取最后 2000 行
            lines = f.readlines()
            all_lines = lines[-2000:]
            
        for line in all_lines:
            try:
                record = cast(dict[str, object], json.loads(line))
                if ev := record.get("event_name"):
                    events.add(cast(str, ev))
                if tid := record.get("trace_id"):
                    trace_ids.add(cast(str, tid))
            except Exception:
                continue
                
    return web.json_response({
        "events": sorted(list(events)),
        "trace_ids": sorted(list(trace_ids))
    })

async def websocket_handler(request: web.Request) -> web.WebSocketResponse:
    """WebSocket 实时推送。"""
    ws = web.WebSocketResponse()
    _ = await ws.prepare(request)
    
    websockets = cast(set[web.WebSocketResponse], request.app["websockets"])
    websockets.add(ws)
    
    try:
        async for msg in ws:
            if msg.type == aiohttp.WSMsgType.TEXT:
                if cast(str, msg.data) == 'close':
                    _ = await ws.close()
            elif msg.type == aiohttp.WSMsgType.ERROR:
                print('ws connection closed with exception %s' % ws.exception())
    finally:
        websockets.remove(ws)
    
    return ws

async def log_tailer_task(app: web.Application) -> None:
    """后台任务：持续追踪日志并推送到 WebSocket。"""
    log_file_str = cast(str, app.get("log_file", DEFAULT_LOG_FILE))
    log_file = Path(log_file_str)
    last_ino = -1
    
    while True:
        if not log_file.exists():
            await asyncio.sleep(1)
            continue
            
        try:
            current_ino = os.stat(log_file).st_ino
            with open(log_file, "r", encoding="utf-8") as f:
                # 如果是新打开的文件（或刚启动），移动到末尾
                if current_ino != last_ino:
                    _ = f.seek(0, 2)
                    last_ino = current_ino
                
                while True:
                    line = f.readline()
                    if not line:
                        # 检查轮转
                        if os.stat(log_file).st_ino != current_ino:
                            break
                        await asyncio.sleep(0.1)
                        continue
                    
                    try:
                        record = cast(dict[str, object], json.loads(line))
                        
                        # 兼容性处理
                        event_name = cast(str | None, record.get("event_name"))
                        payload_obj = record.get("payload")
                        if not event_name and isinstance(payload_obj, dict):
                            payload = cast(dict[str, object], payload_obj)
                            event_val = payload.get("event")
                            if isinstance(event_val, dict):
                                ev_dict = cast(dict[str, object], event_val)
                                event_name = cast(str | None, ev_dict.get("v"))
                            elif isinstance(event_val, str):
                                event_name = event_val
                        if event_name:
                            record["event_name"] = event_name
                        else:
                            record["event_name"] = cast(str, record.get("event_name", "unknown"))

                        msg_data = json.dumps({"type": "log", "data": record}, ensure_ascii=False)
                        # 推送到所有连接的 WS
                        websockets = cast(set[web.WebSocketResponse], app["websockets"])
                        for ws in list(websockets):
                            if not ws.closed:
                                await ws.send_str(msg_data)
                    except Exception:
                        continue
        except Exception as e:
            print(f"Log tailer error: {e}")
            await asyncio.sleep(1)

async def start_background_tasks(app: web.Application) -> None:
    app["log_tailer"] = asyncio.create_task(log_tailer_task(app))

async def cleanup_background_tasks(app: web.Application) -> None:
    task = cast(asyncio.Task[None], app["log_tailer"])
    _ = task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        pass

def main() -> None:
    parser = argparse.ArgumentParser(description="Start Observability Web Viewer.")
    _ = parser.add_argument("--host", type=str, default="0.0.0.0", help="Host to bind.")
    _ = parser.add_argument("--port", type=int, default=8080, help="Port to bind.")
    _ = parser.add_argument("--log-file", type=str, default=DEFAULT_LOG_FILE, help="Path to JSONL log file.")
    args = parser.parse_args()

    app = web.Application()
    app["log_file"] = cast(str, args.log_file)
    app["websockets"] = set()
    
    _ = app.router.add_get("/", get_index)
    _ = app.router.add_get("/api/logs", get_logs)
    _ = app.router.add_get("/api/metadata", get_metadata)
    _ = app.router.add_get("/ws", websocket_handler)
    
    app.on_startup.append(start_background_tasks)
    app.on_cleanup.append(cleanup_background_tasks)
    
    host = cast(str, args.host)
    port = cast(int, args.port)
    log_file_path = cast(str, args.log_file)
    
    print(f"Starting Observability Web Viewer on http://{host}:{port}")
    print(f"Watching log file: {log_file_path}")
    web.run_app(app, host=host, port=port)

if __name__ == "__main__":
    main()
