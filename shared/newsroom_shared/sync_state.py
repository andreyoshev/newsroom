"""Whether each account's sync is actually online, as last reported by wacli.

`wacli doctor` cannot answer this while a sync is running: it only sees that
the store is locked. A process that WhatsApp has rejected may keep the lock and
hang forever, looking healthy. So the supervisor follows the event stream of
every `wacli sync` and records the connection state next to the store, and the
web service reads it for the health endpoints and the dashboard.
"""

from __future__ import annotations

import json
import os
import time
from typing import Any

FILE_NAME = "sync-state.json"

# WhatsApp drops the socket now and then and wacli is back within seconds;
# only an outage longer than this counts as being offline.
OFFLINE_GRACE_SEC = 180.0


def _path(state_dir: str) -> str:
    return os.path.join(state_dir, FILE_NAME)


def read(state_dir: str) -> dict[str, Any] | None:
    """`{"connected": bool, "since": unix time, "reason": str}`, or None."""
    try:
        with open(_path(state_dir), encoding="utf-8") as f:
            state = json.load(f)
        return {
            "connected": bool(state["connected"]),
            "since": float(state["since"]),
            "reason": str(state.get("reason", "")),
        }
    except (OSError, ValueError, KeyError, TypeError):
        return None


def write(state_dir: str, *, connected: bool, reason: str) -> None:
    """Record the state. `since` moves only when `connected` flips.

    That way a sync that keeps crashing and restarting without ever getting
    online is one long outage, not a series of short ones.
    """
    prev = read(state_dir)
    since = prev["since"] if prev and prev["connected"] == connected else time.time()
    tmp = f"{_path(state_dir)}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"connected": connected, "since": since, "reason": reason}, f)
    os.replace(tmp, _path(state_dir))


def is_online(state: dict[str, Any] | None) -> bool:
    """Connected, or disconnected so recently that it is likely a reconnect."""
    if state is None:
        return False
    return state["connected"] or time.time() - state["since"] < OFFLINE_GRACE_SEC
