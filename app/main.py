import asyncio
import logging
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, status
from fastapi.middleware.cors import CORSMiddleware
from jose import jwt

from app.config import settings
from app.database import engine, Base
from app.websocket import manager, redis_listener
from app.routers import auth, org, assets, allocations, bookings, maintenance, audits, reports, logs, search, ai

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("main")

# Auto-create all tables in postgres on application load
logger.info("Initializing database tables...")
Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="AssetFlow API",
    description="Enterprise Asset & Resource Management System Backend",
    version="1.0.0"
)

# CORS configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # In production, specify frontend origin
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Startup and shutdown tasks
redis_task = None

@app.on_event("startup")
async def startup_event():
    global redis_task
    # Start the Redis pub/sub listener as a background asyncio task
    redis_task = asyncio.create_task(redis_listener(app))
    logger.info("Application startup hook executed.")

@app.on_event("shutdown")
async def shutdown_event():
    global redis_task
    if redis_task:
        redis_task.cancel()
        try:
            await redis_task
        except asyncio.CancelledError:
            pass
    logger.info("Application shutdown hook executed.")

# Mount routers
app.include_router(auth.router)
app.include_router(org.router)
app.include_router(assets.router)
app.include_router(allocations.router)
app.include_router(bookings.router)
app.include_router(maintenance.router)
app.include_router(audits.router)
app.include_router(reports.router)
app.include_router(logs.router)
app.include_router(search.router)
app.include_router(ai.router)

# WebSocket Router
@app.websocket("/ws/{token}")
async def websocket_endpoint(websocket: WebSocket, token: str):
    try:
        # Decode token to verify user connection
        payload = jwt.decode(token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM])
        user_id_str = payload.get("user_id")
        token_type = payload.get("type")
        if user_id_str is None or token_type != "access":
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
            return
        user_id = int(user_id_str)
    except Exception as e:
        logger.error(f"WebSocket auth failed: {e}")
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    await manager.connect(websocket, user_id)
    try:
        while True:
            # Maintain active connection and discard any client sent messages
            await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(websocket, user_id)
    except Exception as e:
        logger.error(f"WebSocket error for user {user_id}: {e}")
        manager.disconnect(websocket, user_id)

@app.get("/")
def read_root():
    return {"status": "AssetFlow API Online", "docs": "/docs"}
