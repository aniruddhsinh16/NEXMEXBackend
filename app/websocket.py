import asyncio
import json
import logging
from typing import Dict, List
from fastapi import WebSocket
import redis.asyncio as aioredis

from app.config import settings

# Setup logging
logger = logging.getLogger("websocket")

class ConnectionManager:
    def __init__(self):
        # Key: user_id (int), Value: list of active WebSockets
        self.active_connections: Dict[int, List[WebSocket]] = {}

    async def connect(self, websocket: WebSocket, user_id: int):
        await websocket.accept()
        if user_id not in self.active_connections:
            self.active_connections[user_id] = []
        self.active_connections[user_id].append(websocket)
        logger.info(f"User {user_id} connected via WebSocket. Active sessions: {len(self.active_connections[user_id])}")

    def disconnect(self, websocket: WebSocket, user_id: int):
        if user_id in self.active_connections:
            if websocket in self.active_connections[user_id]:
                self.active_connections[user_id].remove(websocket)
            if not self.active_connections[user_id]:
                del self.active_connections[user_id]
        logger.info(f"User {user_id} disconnected from WebSocket.")

    async def send_personal_message(self, message: dict, user_id: int):
        if user_id in self.active_connections:
            # Broadcast to all active sockets of the user
            dead_connections = []
            for connection in self.active_connections[user_id]:
                try:
                    await connection.send_json(message)
                except Exception:
                    dead_connections.append(connection)
            
            # Clean up closed connections
            for conn in dead_connections:
                self.disconnect(conn, user_id)

    async def broadcast_global(self, message: dict):
        for user_id in list(self.active_connections.keys()):
            await self.send_personal_message(message, user_id)

manager = ConnectionManager = ConnectionManager()

# Background Redis Listener task
async def redis_listener(app_state):
    logger.info("Initializing Redis Pub/Sub listener...")
    r = aioredis.from_url(settings.REDIS_URL, decode_responses=True)
    pubsub = r.pubsub()
    await pubsub.subscribe("assetflow_notifications")
    
    try:
        while True:
            try:
                # Read message with a timeout of 1.0 second
                message = await pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
                if message and message["type"] == "message":
                    payload = json.loads(message["data"])
                    target_user_id = payload.get("user_id")
                    
                    notif_data = {
                        "id": payload.get("id"),
                        "type": payload.get("type", "info"),
                        "message": payload.get("message"),
                        "created_at": payload.get("created_at", "")
                    }
                    
                    if target_user_id:
                        await manager.send_personal_message(notif_data, int(target_user_id))
                    else:
                        await manager.broadcast_global(notif_data)
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error in Redis listener loop: {e}")
                await asyncio.sleep(2)
    finally:
        await pubsub.unsubscribe("assetflow_notifications")
        await r.close()
        logger.info("Redis Pub/Sub listener stopped.")
