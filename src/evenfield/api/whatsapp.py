"""WhatsApp Cloud API: advisories, field map cards and reply buttons for farmers.

Meta's Cloud API (Graph API) is used directly over HTTPS; no SDK is needed.
* Messages: ``POST /{version}/{phone-number-id}/messages`` with a bearer token.
* Media: ``POST /{version}/{phone-number-id}/media`` (multipart). The returned media id is then used
  in an image or audio message.
* Webhooks: a ``GET`` handshake (``hub.mode=subscribe``, ``hub.verify_token``, echo ``hub.challenge``),
  then ``POST`` deliveries signed with ``X-Hub-Signature-256: sha256=<HMAC-SHA256(app secret, raw body)>``.
  Signatures are checked in constant time.
* Free-form messages are allowed only inside the 24-hour customer-service window opened by the farmer's
  last message. Proactive advisories outside it must use an approved template (``send_template``).

Credentials come from ``EVENFIELD_WHATSAPP_*`` environment variables (or ``.env``). Without a token and
phone-number id the client runs in **dry-run** mode: it returns the exact JSON it would send, so the API
and the tests work without a Meta business account.
"""

from __future__ import annotations

import asyncio
import hashlib
import hmac
from dataclasses import dataclass
from typing import Any

import httpx
from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

from evenfield.core.logging import get_logger

log = get_logger(__name__)

TEXT_LIMIT = 4096  # characters in a text message body
CAPTION_LIMIT = 1024  # characters in a media caption
BUTTON_LIMIT, BUTTON_TITLE_LIMIT = 3, 20  # reply buttons per message and characters per title


class WhatsAppSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="EVENFIELD_WHATSAPP_", env_file=".env", extra="ignore")

    token: SecretStr | None = None
    phone_number_id: str | None = None
    app_secret: SecretStr | None = None
    verify_token: SecretStr | None = None
    graph_version: str = "v27.0"  # latest Graph API version on 2026-12-19; pin and bump deliberately
    base_url: str = "https://graph.facebook.com"
    timeout_s: float = 20.0

    @property
    def live(self) -> bool:
        return self.token is not None and bool(self.phone_number_id)


@dataclass
class IncomingMessage:
    sender: str
    message_id: str
    kind: str  # text | button | interactive | image | audio | other
    text: str
    button_id: str | None = None
    timestamp: int | None = None


# ----------------------------------------------------------------------------------- webhook security
def verify_subscription(
    mode: str | None, token: str | None, challenge: str | None, settings: WhatsAppSettings
) -> str | None:
    """Return the challenge to echo if the handshake is valid, else ``None`` (respond 403)."""
    expected = settings.verify_token.get_secret_value() if settings.verify_token else None
    if mode == "subscribe" and expected and token and hmac.compare_digest(token, expected) and challenge:
        return challenge
    return None


def verify_signature(raw_body: bytes, header: str | None, settings: WhatsAppSettings) -> bool:
    """Validate ``X-Hub-Signature-256`` over the exact raw request body."""
    if settings.app_secret is None or not header or not header.startswith("sha256="):
        return False
    digest = hmac.new(settings.app_secret.get_secret_value().encode(), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(digest, header.removeprefix("sha256="))


def parse_incoming(payload: dict[str, Any]) -> list[IncomingMessage]:
    """Extract farmer messages from a webhook delivery (statuses and other events are ignored)."""
    out: list[IncomingMessage] = []
    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            value = change.get("value", {})
            for m in value.get("messages", []) or []:
                kind = m.get("type", "other")
                text, button = "", None
                if kind == "text":
                    text = m.get("text", {}).get("body", "")
                elif kind == "interactive":
                    rep = m.get("interactive", {})
                    br = rep.get("button_reply") or rep.get("list_reply") or {}
                    button, text = br.get("id"), br.get("title", "")
                elif kind == "button":
                    button, text = m.get("button", {}).get("payload"), m.get("button", {}).get("text", "")
                out.append(
                    IncomingMessage(
                        sender=m.get("from", ""),
                        message_id=m.get("id", ""),
                        kind=kind,
                        text=text.strip(),
                        button_id=button,
                        timestamp=int(m["timestamp"]) if str(m.get("timestamp", "")).isdigit() else None,
                    )
                )
    return out


# ----------------------------------------------------------------------------------- payload builders
def text_payload(to: str, body: str) -> dict[str, Any]:
    return {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": to,
        "type": "text",
        "text": {"preview_url": False, "body": body[:TEXT_LIMIT]},
    }


def buttons_payload(to: str, body: str, buttons: list[tuple[str, str]]) -> dict[str, Any]:
    if not 1 <= len(buttons) <= BUTTON_LIMIT:
        raise ValueError(f"reply buttons: 1-{BUTTON_LIMIT} allowed")
    return {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": to,
        "type": "interactive",
        "interactive": {
            "type": "button",
            "body": {"text": body[:CAPTION_LIMIT]},
            "action": {
                "buttons": [
                    {"type": "reply", "reply": {"id": bid, "title": title[:BUTTON_TITLE_LIMIT]}}
                    for bid, title in buttons
                ]
            },
        },
    }


def image_payload(to: str, media_id: str, caption: str = "") -> dict[str, Any]:
    return {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": to,
        "type": "image",
        "image": {"id": media_id, "caption": caption[:CAPTION_LIMIT]},
    }


def template_payload(to: str, name: str, lang_code: str, body_params: list[str]) -> dict[str, Any]:
    return {
        "messaging_product": "whatsapp",
        "to": to,
        "type": "template",
        "template": {
            "name": name,
            "language": {"code": lang_code},
            "components": [{"type": "body", "parameters": [{"type": "text", "text": p} for p in body_params]}],
        },
    }


# ----------------------------------------------------------------------------------- client
class WhatsAppClient:
    def __init__(
        self, settings: WhatsAppSettings | None = None, transport: httpx.AsyncBaseTransport | None = None
    ) -> None:
        self.s = settings or WhatsAppSettings()
        self._transport = transport

    def _url(self, edge: str) -> str:
        return f"{self.s.base_url}/{self.s.graph_version}/{self.s.phone_number_id}/{edge}"

    def _headers(self) -> dict[str, str]:
        assert self.s.token is not None
        return {"Authorization": f"Bearer {self.s.token.get_secret_value()}"}

    async def _post(
        self, edge: str, *, json: dict[str, Any] | None = None, files: Any = None, data: Any = None
    ) -> dict[str, Any]:
        if not self.s.live:
            return {
                "dry_run": True,
                "endpoint": f"/{self.s.graph_version}/<phone-number-id>/{edge}",
                "payload": json or data,
            }
        async with httpx.AsyncClient(timeout=self.s.timeout_s, transport=self._transport) as client:
            for attempt in range(4):
                r = await client.post(self._url(edge), headers=self._headers(), json=json, files=files, data=data)
                if r.status_code in (429, 500, 502, 503, 504) and attempt < 3:
                    await asyncio.sleep(2.0 * (attempt + 1))
                    continue
                if r.is_error:
                    log.warning("WhatsApp API %s: %s", r.status_code, r.text[:300])
                r.raise_for_status()
                return r.json()
        raise RuntimeError("unreachable")

    async def send_text(self, to: str, body: str) -> dict[str, Any]:
        return await self._post("messages", json=text_payload(to, body))

    async def send_buttons(self, to: str, body: str, buttons: list[tuple[str, str]]) -> dict[str, Any]:
        return await self._post("messages", json=buttons_payload(to, body, buttons))

    async def upload_media(self, data: bytes, mime: str, filename: str) -> str:
        res = await self._post(
            "media",
            files={"file": (filename, data, mime)},
            data={"messaging_product": "whatsapp", "type": mime},
        )
        return str(res.get("id", "dry-run-media-id"))

    async def send_image(
        self, to: str, png: bytes, caption: str = "", filename: str = "evenfield_card.png"
    ) -> dict[str, Any]:
        media_id = await self.upload_media(png, "image/png", filename)
        return await self._post("messages", json=image_payload(to, media_id, caption))

    async def send_template(self, to: str, name: str, lang_code: str, body_params: list[str]) -> dict[str, Any]:
        return await self._post("messages", json=template_payload(to, name, lang_code, body_params))
