#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = ["mcp>=1.2,<2", "httpx>=0.27", "keyring>=24"]
# ///
"""Poke bridge: a minimal MCP server (stdio) that sends a message to your Poke assistant.

Exposes one tool, notify_poke(message), which POSTs to Poke's inbound API. Poke then
replies to your phone (iMessage/SMS).

API key lookup order:
  1. POKE_API_KEY environment variable
  2. OS credential store via `keyring`, service "poke-api-key"
     (macOS Keychain, Windows Credential Manager, Linux Secret Service)
  3. macOS only: any Keychain item with service "poke-api-key" (via /usr/bin/security)

Env:
  POKE_API_URL   optional. Defaults to the current endpoint. Set it to
                 https://poke.com/api/v1/inbound-sms/webhook only for a legacy pk_ key.
"""

import asyncio
import getpass
import logging
import os
import subprocess
import sys

import httpx
from mcp.server.fastmcp import FastMCP

SERVICE = "poke-api-key"
DEFAULT_URL = "https://poke.com/api/v1/inbound/api-message"
ALLOWED_HOST = "poke.com"
MAX_LEN = 4000
TIMEOUT = httpx.Timeout(15.0, connect=5.0)
RETRY_STATUSES = {429, 500, 502, 503, 504}

# stdout is the MCP channel: log to stderr only.
logging.basicConfig(stream=sys.stderr, level=logging.INFO, format="[poke] %(levelname)s %(message)s")
log = logging.getLogger("poke")

mcp = FastMCP(
    "poke",
    instructions=(
        "notify_poke sends a text to the user's Poke assistant, which forwards it to their phone. "
        "Use it only when the user asks to alert/ping/text them or to report progress to their "
        "phone, or when they asked to be notified when a task finishes. Keep messages short and "
        "self-contained. Never include secrets, keys or tokens."
    ),
)


def _keyring_key() -> str:
    try:
        import keyring

        return (keyring.get_password(SERVICE, getpass.getuser()) or "").strip()
    except Exception:  # no backend available, locked store, etc.
        return ""


def _macos_security_key() -> str:
    if sys.platform != "darwin":
        return ""
    try:
        out = subprocess.run(
            ["/usr/bin/security", "find-generic-password", "-s", SERVICE, "-w"],
            capture_output=True, text=True, timeout=5,
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return out.stdout.strip() if out.returncode == 0 else ""


def get_api_key() -> str:
    return os.environ.get("POKE_API_KEY", "").strip() or _keyring_key() or _macos_security_key()


def _config() -> tuple[str, str]:
    key = get_api_key()
    if not key:
        raise RuntimeError(
            f"No Poke API key found. Set POKE_API_KEY or store one with `uv run install.py` "
            f"(credential store service '{SERVICE}')."
        )
    url = os.environ.get("POKE_API_URL", DEFAULT_URL).strip()
    parsed = httpx.URL(url)
    # Refuse to send the bearer key anywhere but Poke over HTTPS.
    if parsed.scheme != "https" or parsed.host != ALLOWED_HOST:
        raise RuntimeError(f"POKE_API_URL must be https://{ALLOWED_HOST}/..., got {url!r}")
    return key, url


async def send(message: str) -> str:
    text = (message or "").strip()
    if not text:
        return "Error: message is empty; nothing sent."
    if len(text) > MAX_LEN:
        text = text[: MAX_LEN - 1] + "…"

    try:
        key, url = _config()
    except RuntimeError as e:
        return f"Error: {e}"

    headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    last_err = "unknown error"
    async with httpx.AsyncClient(timeout=TIMEOUT, follow_redirects=False) as client:
        for attempt in range(3):
            try:
                r = await client.post(url, json={"message": text}, headers=headers)
            except httpx.TimeoutException:
                last_err = "request timed out"
            except httpx.HTTPError as e:
                last_err = f"network error: {type(e).__name__}"
            else:
                if r.status_code == 401:
                    return ("Error 401: Poke rejected the API key. Create a new key at "
                            "https://poke.com/kitchen (API Keys) and store it again.")
                if r.is_success:
                    try:
                        body = r.json()
                    except ValueError:
                        body = {}
                    if body.get("success") is False:
                        return f"Error: Poke reported failure: {body.get('message', r.text[:200])}"
                    log.info("sent %d chars", len(text))
                    return "Sent to Poke."
                last_err = f"HTTP {r.status_code}: {r.text[:200]}"
                if r.status_code not in RETRY_STATUSES:
                    return f"Error: {last_err}"
            if attempt < 2:
                await asyncio.sleep(1.5 * (attempt + 1))
    log.warning("send failed: %s", last_err)
    return f"Error after 3 attempts: {last_err}"


@mcp.tool()
async def notify_poke(message: str) -> str:
    """Send a message to the user's Poke assistant; Poke replies to their phone.

    Use when the user asks to alert/ping/text their phone, to log build or task progress to
    Poke, or to be notified when long-running work finishes.

    Args:
        message: Plain text, short and self-contained (max 4000 chars). No secrets.
    """
    return await send(message)


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "--send":
        result = asyncio.run(send(" ".join(sys.argv[2:])))
        print(result)
        sys.exit(0 if result.startswith("Sent") else 1)
    mcp.run()  # stdio transport
