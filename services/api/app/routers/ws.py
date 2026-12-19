
import asyncio
import json
import logging

import redis.asyncio as aioredis
from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from findback_common.bus import CHANNEL_ALERTS
from findback_common.config import get_settings
from findback_common.db import session_scope

from ..security import user_from_token

router = APIRouter()
cfg = get_settings()
log = logging.getLogger("ws")


class Hub:
    def __init__(self):
        self.clients: set[WebSocket] = set()
        self._task: asyncio.Task | None = None

    async def start(self):
        self._task = asyncio.create_task(self._listen())

    async def stop(self):
        if self._task:
            self._task.cancel()

    async def _listen(self):
        while True:
            try:
                r = aioredis.from_url(cfg.redis_url)
                ps = r.pubsub()
                await ps.subscribe(CHANNEL_ALERTS)
                log.info("subscribed to redis channel '%s'", CHANNEL_ALERTS)
                async for msg in ps.listen():
                    if msg["type"] == "message":
                        await self.broadcast(msg["data"].decode())
            except asyncio.CancelledError:
                return
            except Exception as e:
                log.warning("redis pub/sub lost (%s), retrying in 3s", e)
                await asyncio.sleep(3)

    async def broadcast(self, text: str):
        dead = []
        for ws in self.clients:
            try:
                await ws.send_text(text)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.clients.discard(ws)


hub = Hub()


@router.websocket("/ws/alerts")
async def alerts(ws: WebSocket, token: str | None = None):
    try:
        with session_scope() as s:
            user_from_token(token, s)
    except Exception:
        await ws.close(code=4401)
        return
    await ws.accept()
    hub.clients.add(ws)
    try:
        while True:
            await ws.receive_text()   # keep-alive pings from the client
    except WebSocketDisconnect:
        pass
    finally:
        hub.clients.discard(ws)

@router.websocket("/ws/live")
async def live_video(ws: WebSocket, token: str | None = None):
    """Live camera frames. Client -> {"subscribe": {"CAM01": 15, "CAM02": 5}} (camera -> max fps).
    Server -> binary messages: JSON header + b"\\n" + JPEG. Only the newest frame of each camera is kept:
    a slow client skips frames instead of falling behind."""
    try:
        with session_scope() as s:
            user_from_token(token, s)
    except Exception:
        await ws.close(code=4401)
        return
    await ws.accept()

    r = aioredis.from_url(cfg.redis_url)
    ps = r.pubsub()
    wanted: dict[str, float] = {}           # camera -> max fps
    latest: dict[str, bytes] = {}           # camera -> newest frame not sent yet
    last_sent: dict[str, float] = {}
    ready = asyncio.Event()
    loop = asyncio.get_running_loop()

    async def from_redis():
        while True:
            if not ps.subscribed:
                await asyncio.sleep(0.1)
                continue
            msg = await ps.get_message(ignore_subscribe_messages=True, timeout=1.0)
            if msg and msg["type"] == "message":
                latest[msg["channel"].decode().split(":", 1)[1]] = msg["data"]
                ready.set()

    async def to_client():
        while True:
            await ready.wait()
            ready.clear()
            now = loop.time()
            next_due = None
            for code, data in list(latest.items()):
                period = 1.0 / max(0.5, wanted.get(code, 0) or 0.5)
                due = last_sent.get(code, 0) + period * 0.8     # slack: frames never arrive exactly on time
                if code not in wanted:
                    latest.pop(code, None)
                elif now >= due:
                    latest.pop(code, None)
                    last_sent[code] = now
                    await ws.send_bytes(data)
                else:
                    next_due = due if next_due is None else min(next_due, due)
            if next_due is not None:          # a frame is waiting for its turn: wake up then
                loop.call_later(max(0.0, next_due - loop.time()), ready.set)

    tasks = [asyncio.create_task(from_redis()), asyncio.create_task(to_client())]
    try:
        while True:
            msg = json.loads(await ws.receive_text())
            subs = {str(k): float(v) for k, v in (msg.get("subscribe") or {}).items() if float(v) > 0}
            gone = [c for c in wanted if c not in subs]
            new = [c for c in subs if c not in wanted]
            wanted.clear()
            wanted.update(subs)
            if gone:
                await ps.unsubscribe(*[f"live:{c}" for c in gone])
            if new:
                await ps.subscribe(*[f"live:{c}" for c in new])
    except (WebSocketDisconnect, RuntimeError, ValueError):
        pass
    finally:
        for t in tasks:
            t.cancel()
        try:
            await ps.aclose()
            await r.aclose()
        except Exception:
            pass
