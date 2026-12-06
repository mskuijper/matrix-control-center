#!/usr/bin/env python3
"""Matrix Control Center — application entry point."""
from __future__ import annotations

import json
from pathlib import Path

from app import create_app, socketio

app = create_app("config.json")

if __name__ == "__main__":
    cfg_path = Path("config.json")
    cfg = json.loads(cfg_path.read_text()) if cfg_path.exists() else {}
    app_cfg = cfg.get("app", {})

    socketio.run(
        app,
        host=app_cfg.get("host", "0.0.0.0"),
        port=app_cfg.get("port", 5000),
        debug=app_cfg.get("debug", False),
        use_reloader=False,
        allow_unsafe_werkzeug=True,
    )
