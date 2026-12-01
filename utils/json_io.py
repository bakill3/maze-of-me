from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any


def load_json(fp: str | Path, default: Any = None) -> Any:
    try:
        return json.loads(Path(fp).read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def save_json(fp: str | Path, obj: Any) -> None:
    """Write atomically, so a crash mid-write never leaves a half-written file."""
    path = Path(fp)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)
