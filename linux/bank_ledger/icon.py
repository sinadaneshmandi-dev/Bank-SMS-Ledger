"""The desktop ledger icon, drawn at any size for Tk and the Windows executable."""

from pathlib import Path

from PIL import Image, ImageDraw


def ledger_icon(size):
    # Draw at 4x so small taskbar icons have clean edges too.
    scale = size * 4 / 108

    def pixels(*points):
        return tuple(round(point * scale) for point in points)

    def stroke(value):
        return max(1, round(value * scale))

    image = Image.new("RGBA", (size * 4, size * 4))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle(pixels(2, 2, 106, 106), stroke(23), fill="#0F1829")
    draw.rounded_rectangle(pixels(23, 23, 85, 85), stroke(10), fill="#273650",
                           outline="#789CF8", width=stroke(3))
    for box in [(34, 34, 53, 38), (34, 42, 44, 46)]:
        draw.rounded_rectangle(pixels(*box), stroke(2), fill="#E3EDFF")
    for x, top, color in [(38, 56, "#789CF8"), (54, 49, "#789CF8"), (70, 41, "#53E0B5")]:
        draw.rounded_rectangle(pixels(x - 3.5, top, x + 3.5, 74), stroke(3.5), fill=color)
    return image.resize((size, size), Image.Resampling.LANCZOS)


def write_windows_icon(path: Path):
    sizes = [16, 24, 32, 48, 64, 128, 256]
    images = [ledger_icon(size) for size in sizes]
    path.parent.mkdir(parents=True, exist_ok=True)
    images[-1].save(path, format="ICO", sizes=[image.size for image in images], append_images=images[:-1])
