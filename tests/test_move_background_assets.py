import json
from pathlib import Path

from scripts.move_background_assets import update_configs, validate_background_specs, load_background_specs, BackgroundSpec


def test_update_configs_clears_source_path_in_backgrounds_json(tmp_path: Path) -> None:
    # Create backgrounds.json
    backgrounds_data = [
        {
            "id": "library_day",
            "name": "白天图书馆",
            "path": "assets/backgrounds/library_day.png",
            "source_path": "3f4d2cb3-9784-4b90-b015-9ab4898894ff.png",
            "tags": ["图书馆", "书", "借阅", "资料", "白天", "安静"]
        }
    ]
    backgrounds_json = tmp_path / "assets" / "metadata" / "backgrounds.json"
    backgrounds_json.parent.mkdir(parents=True)
    backgrounds_json.write_text(json.dumps(backgrounds_data, ensure_ascii=False, indent=2), encoding="utf-8")
    
    # Create moved files list
    moved_files = [
        {
            "id": "library_day",
            "name": "白天图书馆",
            "source": str(tmp_path / "3f4d2cb3-9784-4b90-b015-9ab4898894ff.png"),
            "target": str(tmp_path / "assets" / "backgrounds" / "library_day.png"),
        }
    ]
    
    # Call update_configs
    update_configs(moved_files, tmp_path)
    
    # Verify source_path was cleared
    updated_data = json.loads(backgrounds_json.read_text(encoding="utf-8"))
    assert updated_data[0]["source_path"] == ""


def test_update_configs_removes_from_unused_png_files(tmp_path: Path) -> None:
    # Create backgrounds.json
    backgrounds_data = [
        {
            "id": "library_day",
            "name": "白天图书馆",
            "path": "assets/backgrounds/library_day.png",
            "source_path": "3f4d2cb3-9784-4b90-b015-9ab4898894ff.png",
            "tags": ["图书馆", "书", "借阅", "资料", "白天", "安静"]
        }
    ]
    backgrounds_json = tmp_path / "assets" / "metadata" / "backgrounds.json"
    backgrounds_json.parent.mkdir(parents=True)
    backgrounds_json.write_text(json.dumps(backgrounds_data, ensure_ascii=False, indent=2), encoding="utf-8")
    
    # Create asset_manifest.json
    manifest_data = {
        "copied_assets": [],
        "missing_sources": [],
        "suspected_fake_transparency": [],
        "unused_png_files_in_root": [
            "3f4d2cb3-9784-4b90-b015-9ab4898894ff.png",
            "2898a648-2c76-47e1-ba26-74dfd17a1e60.png"
        ]
    }
    manifest_json = tmp_path / "assets" / "metadata" / "asset_manifest.json"
    manifest_json.write_text(json.dumps(manifest_data, ensure_ascii=False, indent=2), encoding="utf-8")
    
    # Create moved files list
    moved_files = [
        {
            "id": "library_day",
            "name": "白天图书馆",
            "source": str(tmp_path / "3f4d2cb3-9784-4b90-b015-9ab4898894ff.png"),
            "target": str(tmp_path / "assets" / "backgrounds" / "library_day.png"),
        }
    ]
    
    # Call update_configs
    update_configs(moved_files, tmp_path)
    
    # Verify file was removed from unused_png_files_in_root
    updated_manifest = json.loads(manifest_json.read_text(encoding="utf-8"))
    assert "3f4d2cb3-9784-4b90-b015-9ab4898894ff.png" not in updated_manifest["unused_png_files_in_root"]
    assert "2898a648-2c76-47e1-ba26-74dfd17a1e60.png" in updated_manifest["unused_png_files_in_root"]


def test_update_configs_handles_missing_sources(tmp_path: Path) -> None:
    # Create backgrounds.json
    backgrounds_data = [
        {
            "id": "library_day",
            "name": "白天图书馆",
            "path": "assets/backgrounds/library_day.png",
            "source_path": "3f4d2cb3-9784-4b90-b015-9ab4898894ff.png",
            "tags": ["图书馆", "书", "借阅", "资料", "白天", "安静"]
        }
    ]
    backgrounds_json = tmp_path / "assets" / "metadata" / "backgrounds.json"
    backgrounds_json.parent.mkdir(parents=True)
    backgrounds_json.write_text(json.dumps(backgrounds_data, ensure_ascii=False, indent=2), encoding="utf-8")

    # Create moved files list (even with missing sources, moved_files drives the update)
    moved_files = [
        {
            "id": "library_day",
            "name": "白天图书馆",
            "source": str(tmp_path / "3f4d2cb3-9784-4b90-b015-9ab4898894ff.png"),
            "target": str(tmp_path / "assets" / "backgrounds" / "library_day.png"),
        }
    ]

    # Call update_configs
    update_configs(moved_files, tmp_path)

    # Verify source_path was cleared
    updated_data = json.loads(backgrounds_json.read_text(encoding="utf-8"))
    assert updated_data[0]["source_path"] == ""


def test_validate_background_specs_detects_missing_sources(tmp_path: Path) -> None:
    # Create specs with missing source
    specs = [
        BackgroundSpec(
            id="library_day",
            name="白天图书馆",
            path="assets/backgrounds/library_day.png",
            source_path="nonexistent.png",
            tags=["图书馆", "书", "借阅", "资料", "白天", "安静"]
        )
    ]
    
    # Validate
    result = validate_background_specs(specs, tmp_path)
    
    # Verify
    assert len(result.missing_sources) == 1
    assert result.missing_sources[0]["id"] == "library_day"
    assert len(result.valid_specs) == 0


def test_validate_background_specs_detects_duplicate_targets(tmp_path: Path) -> None:
    # Create specs with duplicate targets
    specs = [
        BackgroundSpec(
            id="library_day",
            name="白天图书馆",
            path="assets/backgrounds/library_day.png",
            source_path="3f4d2cb3-9784-4b90-b015-9ab4898894ff.png",
            tags=["图书馆", "书", "借阅", "资料", "白天", "安静"]
        ),
        BackgroundSpec(
            id="library_day_copy",
            name="白天图书馆副本",
            path="assets/backgrounds/library_day.png",
            source_path="2898a648-2c76-47e1-ba26-74dfd17a1e60.png",
            tags=["图书馆", "书", "借阅", "资料", "白天", "安静"]
        )
    ]
    
    # Create source files
    (tmp_path / "3f4d2cb3-9784-4b90-b015-9ab4898894ff.png").write_text("dummy")
    (tmp_path / "2898a648-2c76-47e1-ba26-74dfd17a1e60.png").write_text("dummy")
    
    # Validate
    result = validate_background_specs(specs, tmp_path)
    
    # Verify
    assert len(result.duplicate_targets) == 1
    assert result.duplicate_targets[0]["id"] == "library_day_copy"
    assert len(result.valid_specs) == 1