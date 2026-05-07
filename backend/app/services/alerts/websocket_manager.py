from __future__ import annotations
import logging
from collections import defaultdict
from fastapi import WebSocket

logger = logging.getLogger(__name__)


class WebSocketManager:
    def __init__(self):
        self._students: dict[str, set[WebSocket]] = defaultdict(set)
        self._classes: dict[str, set[WebSocket]] = defaultdict(set)

    async def connect_student(self, student_id: str, websocket: WebSocket) -> None:
        await websocket.accept()
        self._students[student_id].add(websocket)

    async def connect_class(self, class_id: str, websocket: WebSocket) -> None:
        await websocket.accept()
        self._classes[class_id].add(websocket)

    def disconnect_student(self, student_id: str, websocket: WebSocket) -> None:
        self._students[student_id].discard(websocket)
        if not self._students[student_id]:
            self._students.pop(student_id, None)

    def disconnect_class(self, class_id: str, websocket: WebSocket) -> None:
        self._classes[class_id].discard(websocket)
        if not self._classes[class_id]:
            self._classes.pop(class_id, None)

    async def send_student(self, student_id: str, payload: dict) -> bool:
        delivered = False
        dead = []
        for websocket in list(self._students.get(student_id, set())):
            try:
                await websocket.send_json(payload)
                delivered = True
            except Exception:
                dead.append(websocket)
        for websocket in dead:
            self.disconnect_student(student_id, websocket)
        return delivered

    async def broadcast_class(self, class_id: str, payload: dict) -> int:
        delivered = 0
        dead = []
        for websocket in list(self._classes.get(class_id, set())):
            try:
                await websocket.send_json(payload)
                delivered += 1
            except Exception:
                dead.append(websocket)
        for websocket in dead:
            self.disconnect_class(class_id, websocket)
        return delivered


websocket_manager = WebSocketManager()
