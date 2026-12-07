"""Generate a sleek, minimalist 640x480 dark boot splash PNG (2x supersampled) for GRUB & ISOLINUX."""

from __future__ import annotations

import math
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

SCALE = 2
WIDTH, HEIGHT = 640 * SCALE, 480 * SCALE
OUT_WIDTH, OUT_HEIGHT = 640, 480


def _load_font(size: int, bold: bool = False, mono: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    if mono:
        candidates = [
            "C:/Windows/Fonts/consola.ttf",
            "C:/Windows/Fonts/CascadiaMono.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
        ]
    elif bold:
        candidates = [
            "C:/Windows/Fonts/seguisb.ttf",
            "C:/Windows/Fonts/segoeuib.ttf",
            "C:/Windows/Fonts/arialbd.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        ]
    else:
        candidates = [
            "C:/Windows/Fonts/segoeui.ttf",
            "C:/Windows/Fonts/arial.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        ]
    for path in candidates:
        if Path(path).is_file():
            try:
                return ImageFont.truetype(path, size=size)
            except OSError:
                continue
    return ImageFont.load_default()


def _create_ambient_background(w: int, h: int) -> Image.Image:
    """Create a rich dark obsidian canvas with a subtle, smooth ambient cyan/blue aura."""
    # Compute smooth low-res gradient field then bicubic upscale for silky banding-free shading
    gw, gh = 160, 120
    bg = Image.new("RGB", (gw, gh))
    px = bg.load()
    assert px is not None

    for y in range(gh):
        ny = y / (gh - 1)
        for x in range(gw):
            nx = x / (gw - 1)
            # Base obsidian slate (#090D16 -> #0C1220)
            r = 9.0 + 3.0 * (1.0 - ny)
            g = 13.0 + 4.0 * (1.0 - ny)
            b = 22.0 + 7.0 * (1.0 - ny)

            # Soft cyan-blue ambient glow near top-left brand area
            d1 = math.hypot((nx - 0.14) * 1.15, (ny - 0.12) * 1.55)
            glow1 = max(0.0, 1.0 - d1 / 0.62) ** 2.4
            r += 10.0 * glow1
            g += 46.0 * glow1
            b += 66.0 * glow1

            # Very faint indigo accent glow near bottom-right
            d2 = math.hypot((nx - 0.88) * 1.2, (ny - 0.92) * 1.5)
            glow2 = max(0.0, 1.0 - d2 / 0.58) ** 2.6
            r += 20.0 * glow2
            g += 24.0 * glow2
            b += 54.0 * glow2

            px[x, y] = (
                min(255, int(r)),
                min(255, int(g)),
                min(255, int(b)),
            )

    return bg.resize((w, h), Image.Resampling.BICUBIC)


def _draw_logo(draw: ImageDraw.ImageDraw, x: int, y: int, size: int) -> None:
    """Draw a sleek minimalist rounded-square drive + erase-ring mark."""
    r = size // 4
    # Subtle gradient-feel filled rounded badge
    draw.rounded_rectangle(
        (x, y, x + size, y + size),
        radius=r,
        fill=(15, 29, 48),
        outline=(56, 189, 248),
        width=3,
    )
    cx = x + size // 2
    cy = y + size // 2
    # Clean outer platter ring with an open arc (erase sweep motif)
    ring_r = int(size * 0.30)
    draw.arc(
        (cx - ring_r, cy - ring_r, cx + ring_r, cy + ring_r),
        start=215,
        end=145,
        fill=(56, 189, 248),
        width=5,
    )
    # Center hub dot
    hub_r = int(size * 0.085)
    draw.ellipse(
        (cx - hub_r, cy - hub_r, cx + hub_r, cy + hub_r),
        fill=(224, 242, 254),
    )
    # Clean accent bar at bottom-left of arc representing wipe sweep
    draw.line(
        [(cx - int(ring_r * 0.65), cy + int(ring_r * 0.65)), (cx - int(ring_r * 0.15), cy + int(ring_r * 0.15))],
        fill=(56, 189, 248),
        width=4,
    )


def generate_splash(output_path: Path) -> None:
    img = _create_ambient_background(WIDTH, HEIGHT)
    draw = ImageDraw.Draw(img, "RGBA")

    # Ultra-thin top accent line (subtle cyan -> indigo fade)
    for x in range(WIDTH):
        t = x / (WIDTH - 1)
        r = int(34 + 65 * t)
        g = int(211 - 109 * t)
        b = int(238 + 3 * t)
        draw.line([(x, 0), (x, 4)], fill=(r, g, b, 230))

    # Header: Logo + Brand Wordmark + Subtle Tagline
    margin_x = 56
    _draw_logo(draw, margin_x, 44, 72)

    font_brand = _load_font(48, bold=True)
    font_sub = _load_font(20, bold=False)
    font_url = _load_font(20, mono=True)
    font_footer = _load_font(19, bold=False)

    draw.text((margin_x + 92, 42), "WipeIt", fill=(248, 250, 252, 255), font=font_brand)
    draw.text(
        (margin_x + 94, 96),
        "Secure Disk Erasure Live System",
        fill=(148, 163, 184, 235),
        font=font_sub,
    )

    # Clean dark glass-like center menu surface (uncluttered, high text contrast)
    panel_box = (margin_x, 152, WIDTH - margin_x, HEIGHT - 110)
    draw.rounded_rectangle(
        panel_box,
        radius=20,
        fill=(11, 17, 29, 215),
        outline=(30, 41, 59, 255),
        width=2,
    )
    # Very subtle top inner highlight on the card
    draw.line(
        [(margin_x + 24, 154), (WIDTH - margin_x - 24, 154)],
        fill=(56, 189, 248, 70),
        width=2,
    )

    # Minimalist footer: Left = subtle erase capabilities, Right = GitHub URL
    footer_y = HEIGHT - 66
    draw.text(
        (margin_x + 4, footer_y),
        "ATA Secure Erase  ·  NVMe Sanitize / Format  ·  Nwipe",
        fill=(100, 116, 139, 255),
        font=font_footer,
    )

    url_text = "https://github.com/zzzz0317/WipeIt"
    ub = draw.textbbox((0, 0), url_text, font=font_url)
    uw = ub[2] - ub[0]
    draw.text(
        (WIDTH - margin_x - uw - 4, footer_y - 1),
        url_text,
        fill=(125, 211, 252, 235),
        font=font_url,
    )

    # Downsample 2x -> 640x480 with Lanczos anti-aliasing and save as 24-bit RGB PNG
    final = img.convert("RGB").resize((OUT_WIDTH, OUT_HEIGHT), Image.Resampling.LANCZOS)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    final.save(output_path, format="PNG", optimize=True)
    print(f"Generated splash image: {output_path} ({output_path.stat().st_size} bytes)")


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    generate_splash(root / "live-build" / "config" / "includes.binary" / "boot" / "splash.png")
