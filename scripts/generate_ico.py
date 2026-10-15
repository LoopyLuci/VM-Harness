"""Generate a Windows .ico file from the VM-Harness icon.

Produces a multi-resolution .ico (16, 32, 48, 64, 128, 256 px) for use
in Windows desktop shortcuts and PyInstaller --icon.

Usage:
    python scripts/generate_ico.py
"""
import os
import sys
from pathlib import Path

# Ensure project root is on path
project_root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(project_root))

def generate_ico():
    """Generate VM-Harness.ico from a programmatically drawn icon."""
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        print("Pillow not installed — install with: pip install Pillow")
        sys.exit(1)

    sizes = [16, 32, 48, 64, 128, 256]
    images = []

    for size in sizes:
        img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)

        # Purple background circle
        margin = max(1, size // 16)
        draw.ellipse(
            [margin, margin, size - margin, size - margin],
            fill=(124, 58, 237, 255),  # #7c3aed
        )

        # White "V" text
        try:
            font_size = int(size * 0.6)
            font = ImageFont.truetype("arial.ttf", font_size)
        except (OSError, IOError):
            font = ImageFont.load_default()

        text = "V"
        bbox = draw.textbbox((0, 0), text, font=font)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        x = (size - tw) // 2 - bbox[0]
        y = (size - th) // 2 - bbox[1]
        draw.text((x, y), text, fill=(255, 255, 255, 255), font=font)

        images.append(img)

    output_path = project_root / "VM-Harness.ico"
    images[0].save(
        output_path,
        format="ICO",
        sizes=[(s, s) for s in sizes],
        append_images=images[1:],
    )
    print(f"Generated {output_path} ({output_path.stat().st_size:,} bytes)")
    return output_path


if __name__ == "__main__":
    generate_ico()
