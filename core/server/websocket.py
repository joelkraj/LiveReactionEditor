"""
WebSocket server for pushing chat messages to overlay clients.
"""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Set, Optional
from dataclasses import dataclass, asdict

log = logging.getLogger(__name__)


@dataclass
class ChatMessage:
    """Message to send to overlay clients."""
    type: str = "chat"
    username: str = ""
    text: str = ""
    color: str = "#FFFFFF"
    timestamp: float = 0.0


class ChatServer:
    """
    WebSocket server for overlay communication.
    
    Features:
    - Multiple client connections (OBS + desktop overlay)
    - Automatic reconnection handling
    - Message broadcasting
    
    Usage:
        server = ChatServer(host="localhost", port=8765)
        await server.start()
        await server.broadcast(ChatMessage(...))
        await server.stop()
    """
    
    def __init__(self, host: str = "localhost", port: int = 8765):
        self.host = host
        self.port = port
        self._clients: Set = set()
        self._server = None
        self._running = False
        self.on_context_update = None  # Callback for context updates from UI
        self.on_chat_style_update = None  # Callback for chat style updates from UI
        
    async def start(self) -> None:
        """Start the WebSocket server."""
        try:
            import websockets
            
            self._server = await websockets.serve(
                self._handle_client,
                self.host,
                self.port
            )
            self._running = True
            log.info(f"WebSocket server started on ws://{self.host}:{self.port}")
            
        except ImportError:
            log.error("websockets library not installed")
            raise
        except Exception as e:
            log.error(f"Failed to start server: {e}")
            raise
            
    async def stop(self) -> None:
        """Stop the WebSocket server."""
        self._running = False
        
        # Close all client connections
        for client in list(self._clients):
            await client.close()
        self._clients.clear()
        
        # Stop the server
        if self._server:
            self._server.close()
            await self._server.wait_closed()
            
        log.info("WebSocket server stopped")
        
    async def _handle_client(self, websocket, path=None):
        """Handle a new client connection."""
        self._clients.add(websocket)
        log.info(f"Client connected ({len(self._clients)} total)")
        
        try:
            # Send welcome message
            await websocket.send(json.dumps({
                "type": "connected",
                "message": "Connected to LiveReactionEditor"
            }))
            
            # Keep connection alive
            async for message in websocket:
                # Handle any incoming messages
                try:
                    data = json.loads(message)
                    if data.get("type") == "ping":
                        await websocket.send(json.dumps({"type": "pong"}))
                    elif data.get("type") == "context_update":
                        # Handle context update from UI
                        if self.on_context_update:
                            self.on_context_update(
                                data.get("extra_context", ""),
                                data.get("youtube_url", ""),
                                data.get("youtube_title", "")
                            )
                            log.info(f"Context updated from UI")
                            await websocket.send(json.dumps({"type": "context_ack"}))
                    elif data.get("type") == "chat_style_update":
                        # Handle chat style update from UI
                        if self.on_chat_style_update:
                            style = {
                                "frequency": data.get("frequency", 0.5),
                                "energy": data.get("energy", 0.5),
                                "roast_level": data.get("roast_level", 0.5),
                                "questions": data.get("questions", 0.5),
                                "confusion": data.get("confusion", 0.5),
                                "spam_bursts": data.get("spam_bursts", 0.5),
                                "callbacks": data.get("callbacks", 0.5),
                            }
                            self.on_chat_style_update(style)
                            log.info(f"Chat style updated from UI: {style}")
                            await websocket.send(json.dumps({"type": "chat_style_ack"}))
                except json.JSONDecodeError:
                    pass
                    
        except Exception as e:
            log.debug(f"Client connection error: {e}")
        finally:
            self._clients.discard(websocket)
            log.info(f"Client disconnected ({len(self._clients)} remaining)")
            
    async def broadcast(self, message: ChatMessage) -> None:
        """Broadcast a message to all connected clients."""
        if not self._clients:
            return
            
        data = json.dumps(asdict(message))
        
        # Send to all clients
        disconnected = set()
        for client in self._clients:
            try:
                await client.send(data)
            except Exception:
                disconnected.add(client)
                
        # Remove disconnected clients
        self._clients -= disconnected
        
    async def send_chat(
        self,
        username: str,
        text: str,
        color: str = "#FFFFFF"
    ) -> None:
        """Convenience method to send a chat message."""
        import time
        message = ChatMessage(
            type="chat",
            username=username,
            text=text,
            color=color,
            timestamp=time.time()
        )
        await self.broadcast(message)
    
    async def send_transcript(
        self,
        mic_text: str,
        desktop_text: str,
        mic_rms: float = 0.0,
        desktop_rms: float = 0.0,
    ) -> None:
        """Send live transcript updates to all clients."""
        if not self._clients:
            return
            
        data = json.dumps({
            "type": "transcript",
            "mic": mic_text[-100:] if mic_text else "",  # Last 100 chars
            "desktop": desktop_text[-100:] if desktop_text else "",
            "mic_rms": round(mic_rms, 4),
            "desktop_rms": round(desktop_rms, 4),
        })
        
        disconnected = set()
        for client in self._clients:
            try:
                await client.send(data)
            except Exception:
                disconnected.add(client)
        
        self._clients -= disconnected
        
    @property
    def client_count(self) -> int:
        """Number of connected clients."""
        return len(self._clients)
    
    @property
    def is_running(self) -> bool:
        return self._running
