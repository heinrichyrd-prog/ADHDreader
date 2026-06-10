from __future__ import annotations

import json
from pathlib import Path
from typing import Any


class AssetRegistry:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.metadata_dir = root / "assets" / "metadata"

    def _load_json(self, filename: str, default: Any) -> Any:
        path = self.metadata_dir / filename
        if not path.exists():
            return default
        return json.loads(path.read_text(encoding="utf-8"))

    def characters(self) -> list[dict[str, Any]]:
        raw = self._load_json("characters.json", [])
        normalized = []
        for item in raw:
            sprite_path = item.get("sprite_path") or item.get("sprites", {}).get("normal", "")
            normalized.append(
                {
                    "id": item["id"],
                    "display_name": item.get("display_name") or item.get("display_name_cn") or item["id"],
                    "role": item.get("role", ""),
                    "tags": item.get("tags", []),
                    "sprites": item.get("sprites") or {"normal": sprite_path},
                }
            )
        return normalized

    def backgrounds(self) -> list[dict[str, Any]]:
        return self._load_json("backgrounds.json", [])

    def scenarios(self) -> list[dict[str, Any]]:
        return self._load_json("scenarios.json", [])

    def first_character_id(self) -> str:
        characters = self.characters()
        return characters[0]["id"] if characters else ""

    def first_background_id(self) -> str:
        backgrounds = self.backgrounds()
        return backgrounds[0]["id"] if backgrounds else ""
