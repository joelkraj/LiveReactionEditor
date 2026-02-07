"""
Tests for HTTP server.
"""

import pytest
from core.server.http import ServerMetrics, create_app


class TestServerMetrics:
    """Tests for ServerMetrics dataclass."""
    
    def test_create_metrics(self):
        """Test creating metrics."""
        metrics = ServerMetrics()
        assert metrics.chat_lines_generated == 0
        assert metrics.api_requests == 0
        
    def test_to_dict(self):
        """Test metrics serialization."""
        metrics = ServerMetrics()
        d = metrics.to_dict()
        
        assert "uptime_seconds" in d
        assert "chat_lines_generated" in d
        assert "api_requests" in d
        
    def test_uptime_increases(self):
        """Test that uptime increases."""
        import time
        metrics = ServerMetrics()
        time.sleep(0.1)
        
        d = metrics.to_dict()
        assert d["uptime_seconds"] >= 0.1


class TestCreateApp:
    """Tests for app creation."""
    
    def test_create_app(self):
        """Test creating the FastAPI app."""
        try:
            app = create_app()
            assert app is not None
            assert app.title == "LiveReactionEditor"
        except ImportError:
            pytest.skip("FastAPI not installed")


@pytest.fixture
def client():
    """Create test client."""
    try:
        from fastapi.testclient import TestClient
        app = create_app()
        return TestClient(app)
    except ImportError:
        pytest.skip("FastAPI not installed")


class TestEndpoints:
    """Tests for HTTP endpoints."""
    
    def test_health_check(self, client):
        """Test health endpoint."""
        if client is None:
            pytest.skip("Client not available")
            
        response = client.get("/health")
        
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        
    def test_metrics_endpoint(self, client):
        """Test metrics endpoint."""
        if client is None:
            pytest.skip("Client not available")
            
        response = client.get("/metrics")
        
        assert response.status_code == 200
        data = response.json()
        assert "uptime_seconds" in data


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
