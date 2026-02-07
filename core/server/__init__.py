# Server Module
"""
WebSocket and HTTP server for overlay communication.
- http.py: Overlay file hosting + metrics endpoint
- websocket.py: Push chat lines to overlay clients
"""

from core.server.websocket import ChatServer

__all__ = ["ChatServer"]
