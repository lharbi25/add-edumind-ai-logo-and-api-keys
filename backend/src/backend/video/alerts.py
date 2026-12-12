"""In-memory WebSocket alert hub for realtime monitoring indicators."""
import asyncio
from collections import defaultdict
from typing import Dict, Optional, Set

from fastapi import WebSocket


class AlertHub:
    def __init__(self) -> None:
        self._connections: Dict[str, Set[WebSocket]] = defaultdict(set)
        self._lock = asyncio.Lock()

    async def connect(self, websocket: WebSocket, session_id: str) -> None:
        await websocket.accept()
        async with self._lock:
            self._connections[session_id].add(websocket)

    async def _drop(self, websocket: WebSocket) -> None:
        async with self._lock:
            for key in list(self._connections):
                self._connections[key].discard(websocket)
                if not self._connections[key]:
                    self._connections.pop(key, None)

    async def disconnect(self, websocket: WebSocket, session_id: str) -> None:
        await self._drop(websocket)

    async def broadcast(self, session_id: Optional[str], payload: dict) -> None:
        async with self._lock:
            targets: Set[WebSocket] = set(self._connections.get("*", set()))
            if session_id:
                targets.update(self._connections.get(session_id, set()))
            else:
                for connections in self._connections.values():
                    targets.update(connections)
        stale = []
        for websocket in targets:
            try:
                await websocket.send_json(payload)
            except Exception:  # noqa: BLE001 - drop broken sockets
                stale.append(websocket)
        for websocket in stale:
            await self._drop(websocket)


alert_hub = AlertHub()
