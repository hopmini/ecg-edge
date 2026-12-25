"""Bound ingest bodies before FastAPI JSON decoding, including chunked requests."""
from starlette.responses import JSONResponse

INGEST_PATHS = {"/api/v1/edge/alerts", "/api/v1/edge/metrics", "/api/v1/edge/live-preview", "/api/v1/edge/ecg-segments", "/api/v1/cloud/raw-ecg"}


class IngestBodyLimit:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        private_ai = scope.get("path", "").startswith(("/api/v1/ai/", "/api/v1/models", "/api/v1/edge/models/", "/api/v1/chatbot/"))
        if scope["type"] != "http" or scope["method"] != "POST" or (not private_ai and scope["path"] not in INGEST_PATHS and not scope["path"].startswith("/api/v1/edge/snapshot-requests/")):
            return await self.app(scope, receive, send)
        maximum = 8 * 1024 * 1024 if scope["path"] == "/api/v1/ai/jobs" else 1024 * 1024
        if private_ai and not scope["path"].startswith("/api/v1/ai/"):
            maximum = 16384
        too_large = "Request body exceeds size limit" if private_ai else "Ingest body exceeds 1 MiB"
        headers = dict(scope.get("headers", []))
        try:
            declared = int(headers.get(b"content-length", b"0"))
        except ValueError:
            return await JSONResponse({"detail": "Invalid Content-Length"}, status_code=422)(scope, receive, send)
        if declared < 0:
            return await JSONResponse({"detail": "Invalid Content-Length"}, status_code=422)(scope, receive, send)
        if declared > maximum:
            return await JSONResponse({"detail": too_large}, status_code=413)(scope, receive, send)
        body = bytearray()
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            body.extend(message.get("body", b""))
            if len(body) > maximum:
                return await JSONResponse({"detail": too_large}, status_code=413)(scope, receive, send)
            if not message.get("more_body", False):
                break
        consumed = False

        async def bounded_receive():
            nonlocal consumed
            if not consumed:
                consumed = True
                return {"type": "http.request", "body": bytes(body), "more_body": False}
            return await receive()

        await self.app(scope, bounded_receive, send)
