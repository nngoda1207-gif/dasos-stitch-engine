"""Writes samples/simple_line_drawing.png.

Canvas 600 x 400 px. Shown at 60 mm wide, so 0.1 mm per pixel.
Contents: a rectangle outline, a diagonal line and a circle outline, all 4 px thick
(0.4 mm), none touching each other.
"""

from pathlib import Path

from PIL import Image, ImageDraw


def draw(path: Path) -> None:
    img = Image.new("L", (600, 400), 255)
    d = ImageDraw.Draw(img)
    d.rectangle([40, 40, 280, 160], outline=0, width=4)
    d.line([(320, 40), (560, 160)], fill=0, width=4)
    d.ellipse([90, 220, 210, 340], outline=0, width=4)
    img.save(path)


if __name__ == "__main__":
    draw(Path(__file__).with_name("simple_line_drawing.png"))
