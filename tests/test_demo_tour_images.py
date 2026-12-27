from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from scripts.demo_tour_webp import TOUR_DIR, write_webp

STALE = "is not its PNG's picture: run `python scripts/demo_tour_webp.py` and commit the .webp files"


def same_picture(png: Path, webp: Path) -> bool:
    with Image.open(png) as source, Image.open(webp) as served:
        return source.size == served.size and source.convert("RGBA").tobytes() == served.convert("RGBA").tobytes()


def test_every_tour_png_has_a_webp_and_no_webp_is_left_over():
    pngs = {path.stem for path in TOUR_DIR.glob("*.png")}
    assert pngs
    assert {path.stem for path in TOUR_DIR.glob("*.webp")} == pngs, "run `python scripts/demo_tour_webp.py`"


@pytest.mark.parametrize("png", sorted(TOUR_DIR.glob("*.png")), ids=lambda path: path.stem)
def test_each_webp_shows_exactly_its_png(png):
    webp = png.with_suffix(".webp")
    assert webp.exists() and same_picture(png, webp), f"{webp.name} {STALE}"


def test_a_recaptured_png_differs_until_it_is_converted_again(tmp_path):
    png = tmp_path / "dashboard-wide.png"
    Image.effect_noise((64, 64), 40).convert("RGB").save(png)
    webp = write_webp(png)
    assert same_picture(png, webp)

    with Image.open(png) as image:
        recaptured = image.copy()
    ImageDraw.Draw(recaptured).point((10, 10), fill=(255, 0, 0))
    recaptured.save(png)
    assert not same_picture(png, webp)

    write_webp(png)
    assert same_picture(png, webp)
