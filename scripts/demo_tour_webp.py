from pathlib import Path

from PIL import Image

TOUR_DIR = Path(__file__).resolve().parent.parent / "frontend" / "public" / "demo-tour"


def write_webp(png: Path) -> Path:
    webp = png.with_suffix(".webp")
    with Image.open(png) as image:
        image.save(webp, lossless=True, quality=100, method=6)
    return webp


def main() -> None:
    for png in sorted(TOUR_DIR.glob("*.png")):
        webp = write_webp(png)
        print(f"{webp.name}: {png.stat().st_size} -> {webp.stat().st_size} bytes")


if __name__ == "__main__":
    main()
