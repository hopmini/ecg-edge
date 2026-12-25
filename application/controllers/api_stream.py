import asyncio

from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect

from application.extensions import realtime_hub

router = APIRouter(tags=["stream"])


@router.websocket("/ws/ecg")
async def websocket_ecg_stream(websocket: WebSocket):
    from application import database
    from application.services.auth_service import user_from_token

    await websocket.accept()
    try:
        authorization = websocket.headers.get("authorization", "")
        if authorization.lower().startswith("bearer "):
            token = authorization[7:].strip()
        else:
            frame = await asyncio.wait_for(websocket.receive_json(), timeout=5)
            if not isinstance(frame, dict) or frame.get("type") != "auth" or not isinstance(frame.get("token"), str):
                await websocket.close(code=4401)
                return
            token = frame["token"]
        with database.SessionLocal() as db:
            user_from_token(db, token)
        await realtime_hub.connect(websocket, token)
        await websocket.send_json({"type": "authenticated"})
        while True:
            # Giữ kết nối sống; client có thể gửi ping định kỳ
            await websocket.receive_text()
    except WebSocketDisconnect:
        await realtime_hub.disconnect(websocket)
    except (HTTPException, asyncio.TimeoutError, ValueError):
        await websocket.close(code=4401)
        await realtime_hub.disconnect(websocket)
    except Exception:
        await realtime_hub.disconnect(websocket)
