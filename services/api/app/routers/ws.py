
import asyncio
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