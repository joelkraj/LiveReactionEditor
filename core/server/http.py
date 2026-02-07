"""
HTTP server for overlay hosting and API endpoints.
Serves the OBS browser overlay and provides health/metrics endpoints.
"""

from __future__ import annotations

import logging
import time
from pathlib import Path
from typing import Optional
from dataclasses import dataclass, field

log = logging.getLogger(__name__)


@dataclass
class ServerMetrics:
    """Metrics tracked by the server."""
    start_time: float = field(default_factory=time.time)
    chat_lines_generated: int = 0
    websocket_connections: int = 0
    api_requests: int = 0
    
    def to_dict(self):
        return {
            "uptime_seconds": time.time() - self.start_time,
            "chat_lines_generated": self.chat_lines_generated,
            "websocket_connections": self.websocket_connections,
            "api_requests": self.api_requests
        }


def create_app(
    overlay_dir: Optional[Path] = None,
    websocket_handler = None
):
    """
    Create the FastAPI application.
    
    Args:
        overlay_dir: Path to overlay-browser directory
        websocket_handler: WebSocket handler from websocket.py
        
    Returns:
        FastAPI app instance
    """
    try:
        from fastapi import FastAPI, WebSocket, HTTPException
        from fastapi.staticfiles import StaticFiles
        from fastapi.responses import HTMLResponse, JSONResponse
        from fastapi.middleware.cors import CORSMiddleware
    except ImportError:
        log.error("FastAPI not installed. Run: pip install fastapi uvicorn")
        raise
    
    app = FastAPI(
        title="LiveReactionEditor",
        description="Live chat overlay API",
        version="1.0.0"
    )
    
    # CORS for localhost development
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    
    # Metrics
    metrics = ServerMetrics()
    
    # Determine overlay directory
    if overlay_dir is None:
        overlay_dir = Path(__file__).parent.parent.parent / "overlay-browser"
    
    @app.get("/health")
    async def health_check():
        """Health check endpoint."""
        return {"status": "healthy", "timestamp": time.time()}
    
    @app.get("/metrics")
    async def get_metrics():
        """Get server metrics."""
        metrics.api_requests += 1
        return metrics.to_dict()
    
    @app.get("/overlay", response_class=HTMLResponse)
    async def serve_overlay():
        """Serve the overlay HTML."""
        metrics.api_requests += 1
        
        index_path = overlay_dir / "index.html"
        if index_path.exists():
            return HTMLResponse(content=index_path.read_text())
        else:
            return HTMLResponse(
                content="<html><body><h1>Overlay not found</h1></body></html>",
                status_code=404
            )
    
    @app.websocket("/ws")
    async def websocket_endpoint(websocket: WebSocket):
        """WebSocket endpoint for chat streaming."""
        await websocket.accept()
        metrics.websocket_connections += 1
        
        try:
            if websocket_handler:
                await websocket_handler(websocket)
            else:
                # Basic echo for testing
                while True:
                    data = await websocket.receive_text()
                    await websocket.send_text(f"Echo: {data}")
        except Exception as e:
            log.debug(f"WebSocket closed: {e}")
        finally:
            metrics.websocket_connections -= 1
    
    # Mount static files if overlay directory exists
    if overlay_dir.exists():
        app.mount("/static", StaticFiles(directory=str(overlay_dir)), name="static")
    
    return app


def run_server(
    host: str = "127.0.0.1",
    port: int = 8765,
    overlay_dir: Optional[Path] = None
):
    """
    Run the HTTP server.
    
    Args:
        host: Host to bind to
        port: Port to listen on
        overlay_dir: Path to overlay files
    """
    import uvicorn
    
    app = create_app(overlay_dir=overlay_dir)
    
    log.info(f"Starting HTTP server on http://{host}:{port}")
    log.info(f"Overlay available at http://{host}:{port}/overlay")
    
    uvicorn.run(app, host=host, port=port, log_level="info")
