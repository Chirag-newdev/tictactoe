from __future__ import annotations
import json
from fastapi import WebSocket


class Player:
    def __init__(self, name: str, color: str):
        self.name = name
        self.color = color
        self.websocket: WebSocket | None = None

    async def send(self, message: dict) -> None:
        if self.websocket:
            try:
                await self.websocket.send_text(json.dumps(message))
            except Exception:
                self.websocket = None
