"""Email channel routing: Brevo HTTPS API when configured, SMTP otherwise.

Render's free tier blocks outbound SMTP (25/465/587), so production must use
Brevo's REST API over port 443. These tests pin the routing and payload.
"""

from __future__ import annotations

from types import SimpleNamespace

from app.config import settings
from app.services import email as email_service


class _FakeResp:
    def __init__(self, status_code: int, body: str = "{}"):
        self.status_code = status_code
        self.text = body

    def json(self):
        return {"messageId": "msg-123"}


def _email() -> email_service.Email:
    return email_service.Email(
        to="dest@example.com",
        subject="Your code",
        text="code123",
        html="<p>code123</p>",
    )


def test_api_path_used_and_payload_correct(monkeypatch):
    email_service.outbox.clear()
    monkeypatch.setattr(settings, "brevo_api_key", "xkeysib-test-key")
    captured = {}

    def fake_post(url, json=None, headers=None, timeout=None):
        captured.update(url=url, json=json, headers=headers)
        return _FakeResp(201)

    monkeypatch.setattr(email_service, "httpx", SimpleNamespace(post=fake_post))

    ok = email_service.send_email(_email())
    assert ok is True
    assert email_service.outbox == []  # sent — nothing fell back
    assert captured["url"] == "https://api.brevo.com/v3/smtp/email"
    assert captured["headers"]["api-key"] == "xkeysib-test-key"
    assert captured["json"]["to"] == [{"email": "dest@example.com"}]
    assert captured["json"]["sender"]["email"] == settings.smtp_from_address
    assert captured["json"]["subject"] == "Your code"
    assert captured["json"]["textContent"] == "code123"
    assert captured["json"]["htmlContent"] == "<p>code123</p>"


def test_api_failure_falls_back_to_outbox(monkeypatch):
    email_service.outbox.clear()
    monkeypatch.setattr(settings, "brevo_api_key", "xkeysib-test-key")
    monkeypatch.setattr(
        email_service, "httpx", SimpleNamespace(post=lambda *a, **k: _FakeResp(401, '{"message":"bad key"}'))
    )

    ok = email_service.send_email(_email())
    assert ok is False
    assert len(email_service.outbox) == 1  # captured for dev/test inspection


def test_without_api_key_uses_smtp_then_outbox(monkeypatch):
    """Local dev: no API key → SMTP attempted (fails offline) → outbox."""
    email_service.outbox.clear()
    monkeypatch.setattr(settings, "brevo_api_key", "")

    ok = email_service.send_email(_email())
    assert ok is False
    assert len(email_service.outbox) == 1
