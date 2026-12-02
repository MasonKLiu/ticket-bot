from __future__ import annotations

import json
from pathlib import Path

from .models import TaskConfig


def load_config(path: str | Path) -> TaskConfig:
    config_path = Path(path)
    raw = json.loads(config_path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("設定檔根節點必須是 JSON 物件")
    return TaskConfig.from_dict(raw)


def save_config(config: TaskConfig, path: str | Path) -> Path:
    config_path = Path(path)
    config_path.parent.mkdir(parents=True, exist_ok=True)
    config_path.write_text(
        json.dumps(config.to_dict(), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return config_path


def default_config() -> TaskConfig:
    example_path = Path(__file__).resolve().parent.parent / "config.example.json"
    if example_path.exists():
        return load_config(example_path)
    return TaskConfig()
