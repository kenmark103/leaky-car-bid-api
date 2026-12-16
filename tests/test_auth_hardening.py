from app.core import rate_limit


def test_rate_limit_can_be_disabled(monkeypatch):
    class Settings:
        RATE_LIMIT_ENABLED = False
    monkeypatch.setattr(rate_limit, "get_settings", lambda: Settings())
    for _ in range(100):
        rate_limit.check("test", 1)

def test_rate_limit_blocks_after_limit(monkeypatch):
    class Settings:
        RATE_LIMIT_ENABLED = True
    monkeypatch.setattr(rate_limit, "get_settings", lambda: Settings())
    rate_limit.clear()
    rate_limit.check("test", 2)
    rate_limit.check("test", 2)
    try:
        rate_limit.check("test", 2)
    except Exception as exc:
        assert getattr(exc, "code", None) == "rate_limited"
    else:
        raise AssertionError("expected rate limit")

