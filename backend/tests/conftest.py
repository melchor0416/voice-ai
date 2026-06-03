import pytest


@pytest.fixture(autouse=True)
def skip_external_services(monkeypatch):
    """Unit tests run without local Supabase or Redis."""

    async def noop(*_args, **_kwargs):
        return None

    monkeypatch.setattr("app.storage.postgres.init_db", noop)
    monkeypatch.setattr("app.storage.postgres.close_db", noop)
    monkeypatch.setattr("app.storage.redis_client.init_redis", noop)
    monkeypatch.setattr("app.storage.redis_client.close_redis", noop)

    import app.storage.postgres as pg
    import app.storage.redis_client as rc

    pg.engine = object()
    rc._redis = object()
