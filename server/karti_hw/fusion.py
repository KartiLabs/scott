"""Client for the KartiFusion Fusion add-in (fusion/KartiFusion in this repo)."""
from __future__ import annotations

import json
import urllib.error
import urllib.request
from pathlib import Path

from mcp.server.mcpserver.exceptions import ToolError

CONFIG = Path.home() / ".karti" / "fusion-bridge.json"


class FusionError(ToolError):
    pass


def call(route: str, body: dict | None = None, timeout: int = 320) -> dict | list:
    if not CONFIG.exists():
        raise FusionError(
            "Fusion bridge not set up: ~/.karti/fusion-bridge.json is missing. Open Fusion and make sure the "
            "KartiFusion add-in is running (Utilities → Add-Ins → Scripts and Add-Ins)."
        )
    cfg = json.loads(CONFIG.read_text())
    req = urllib.request.Request(
        f"http://127.0.0.1:{cfg['port']}{route}",
        data=json.dumps(body or {}).encode(),
        headers={"Content-Type": "application/json", "X-Karti-Token": cfg["token"]},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            payload = json.loads(r.read())
    except urllib.error.HTTPError as e:
        try:
            payload = json.loads(e.read())
        except Exception:
            raise FusionError(f"Fusion bridge HTTP {e.code}") from e
    except (urllib.error.URLError, ConnectionError, TimeoutError) as e:
        raise FusionError("Can't reach Fusion. Is Fusion open with the KartiFusion add-in running?") from e
    if not payload.get("ok"):
        raise FusionError(payload.get("error", "Fusion bridge error"))
    return payload["data"]
