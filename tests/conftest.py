"""Keep all regression tests offline regardless of local provider configuration."""
import pytest


@pytest.fixture(autouse=True)
def no_provider_calls(monkeypatch):
    for name in ("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID", "SMTP_HOST", "SMTP_USER", "SMTP_PASSWORD"):
        monkeypatch.setattr(f"application.config.Config.{name}", "")
    monkeypatch.setenv("GEMINI_API_KEY", "")
