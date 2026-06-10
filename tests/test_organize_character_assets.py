from pathlib import Path

from PIL import Image

from scripts.organize_character_assets import (
    detect_fake_transparent_background,
    load_character_specs,
)


def test_load_character_specs_reads_all_eight_characters() -> None:
    specs = load_character_specs(Path("magic_school_character_assets.md"))

    assert len(specs) == 8
    assert specs[0].character_no == "01"
    assert specs[0].display_name_en_or_romaji == "Morita Rina"
    assert specs[-1].character_id == "iris_keller"


def test_detect_fake_transparent_background_flags_checkerboard_rgb(tmp_path: Path) -> None:
    image_path = tmp_path / "checkerboard.png"
    image = Image.new("RGB", (8, 8))
    pixels = image.load()
    colors = ((238, 238, 238), (255, 255, 255))

    for y in range(8):
        for x in range(8):
            pixels[x, y] = colors[(x // 2 + y // 2) % 2]

    image.save(image_path)

    result = detect_fake_transparent_background(image_path)

    assert result.is_suspected_fake_transparency is True
    assert result.has_alpha_channel is False
