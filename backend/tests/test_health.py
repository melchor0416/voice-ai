import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app


@pytest.fixture
async def client():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


@pytest.mark.asyncio
async def test_health_endpoint(client):
    response = await client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["milestone"] == "m1-foundation"


@pytest.mark.asyncio
async def test_latency_metrics(client):
    response = await client.get("/metrics/latency")
    assert response.status_code == 200
    data = response.json()
    assert "m1_passed" in data
    assert "gates" in data
