import asyncio
import logging
from os.path import join
from typing import Any, Dict

from fastapi import WebSocket
from fastapi.templating import Jinja2Templates

from application.config import BASE_DIR

logger = logging.getLogger("ecg.extensions")

templates = Jinja2Templates(directory=join(BASE_DIR, "application", "templates"))


class RealtimeHub:
    """Quản lý kết nối WebSocket để đẩy sóng ECG & cảnh báo realtime lên Dashboard."""

    def __init__(self) -> None:
        self._connections: Dict[WebSocket, str] = {}
        self._lock = asyncio.Lock()

    async def connect(self, websocket: WebSocket, token: str) -> None:
        async with self._lock:
            self._connections[websocket] = token

    async def disconnect(self, websocket: WebSocket) -> None:
        async with self._lock:
            self._connections.pop(websocket, None)

    async def broadcast(self, payload: Dict[str, Any]) -> None:
        async with self._lock:
            targets = list(self._connections.items())
        if not targets:
            return
        stale = []
        for ws, token in targets:
            try:
                from fastapi import HTTPException
                from application import database
                from application.models.model_device import WearableDevice
                from application.services.auth_service import user_from_token
                from application.services.access_service import get_patient

                outgoing = payload
                with database.SessionLocal() as db:
                    try:
                        user = user_from_token(db, token)
                    except HTTPException:
                        await ws.close(code=4401)
                        stale.append(ws)
                        continue
                    kind = payload.get("type")
                    if kind == "metric":
                        if user.role != "admin":
                            continue
                        # Operational telemetry excludes patient physiological measurements.
                        outgoing = {**payload, "data": {key: value for key, value in (payload.get("data") or {}).items()
                            if key in {"id", "created_at", "updated_at", "device_code", "edge_node_code", "processing_mode",
                                       "window_seconds", "raw_bytes_received", "cloud_bytes_sent", "bandwidth_saved_pct",
                                       "avg_inference_ms", "avg_end_to_end_ms", "p95_end_to_end_ms", "edge_cpu_pct", "edge_ram_mb"}}}
                    elif kind in ("alert", "ecg_preview"):
                        data = payload.get("data") or {}
                        patient_id = data.get("patient_id")
                        if not patient_id and data.get("device_code"):
                            device = db.query(WearableDevice).filter(WearableDevice.device_code == data["device_code"], WearableDevice.deleted.is_(False)).first()
                            patient_id = device.patient_id if device else None
                        if not patient_id:
                            continue
                        try:
                            get_patient(db, user, patient_id)
                        except HTTPException:
                            continue
                    else:
                        continue
                await ws.send_json(outgoing)
            except Exception:
                stale.append(ws)
        if stale:
            async with self._lock:
                for ws in stale:
                    self._connections.pop(ws, None)


realtime_hub = RealtimeHub()


def init_extensions(app=None):
    logger.info("Initialized Jinja2 templates and RealtimeHub")
    return {"templates": templates, "realtime_hub": realtime_hub}
