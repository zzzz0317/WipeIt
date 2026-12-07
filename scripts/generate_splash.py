"""Generate sleek, minimalist dark boot splash PNGs for UEFI GRUB (1920x1080) and Legacy BIOS ISOLINUX (640x480)."""

from __future__ import annotations

import math
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont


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
    gw, gh = 160, int(160 * h / w)
    bg = Image.new("RGB", (gw, gh))
    px = bg.load()
    assert px is not None

    for y in range(gh):
        ny = y / (gh - 1)
        for x in range(gw):
            nx = x / (gw - 1)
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
    stroke = max(2, round(size / 24))
    draw.rounded_rectangle(
        (x, y, x + size, y + size),
        radius=r,
        fill=(15, 29, 48),
        outline=(56, 189, 248),
        width=stroke,
    )
    cx = x + size // 2
    cy = y + size // 2
    ring_r = int(size * 0.30)
    draw.arc(
        (cx - ring_r, cy - ring_r, cx + ring_r, cy + ring_r),
        start=215,
        end=145,
        fill=(56, 189, 248),
        width=max(3, round(size / 15)),
    )
    hub_r = int(size * 0.085)
    draw.ellipse(
        (cx - hub_r, cy - hub_r, cx + hub_r, cy + hub_r),
        fill=(224, 242, 254),
    )
    draw.line(
        [
            (cx - int(ring_r * 0.65), cy + int(ring_r * 0.65)),
            (cx - int(ring_r * 0.15), cy + int(ring_r * 0.15)),
        ],
        fill=(56, 189, 248),
        width=max(2, round(size / 18)),
    )


def generate_splash(output_path: Path, out_width: int, out_height: int) -> None:
    scale = 2 if out_width < 1280 else 1
    w, h = out_width * scale, out_height * scale
    # Scale layout relative to height (reference height = 960)
    k = h / 960.0

    img = _create_ambient_background(w, h)
    draw = ImageDraw.Draw(img, "RGBA")

    # Ultra-thin top accent line (subtle cyan -> indigo fade)
    bar_h = max(3, round(4 * k))
    for x in range(w):
        t = x / (w - 1)
        r = int(34 + 65 * t)
        g = int(211 - 109 * t)
        b = int(238 + 3 * t)
        draw.line([(x, 0), (x, bar_h)], fill=(r, g, b, 230))

    margin_x = round(56 * k)
    logo_size = round(72 * k)
    header_y = round(42 * k)
    _draw_logo(draw, margin_x, header_y, logo_size)

    font_brand = _load_font(round(48 * k), bold=True)
    font_sub = _load_font(round(20 * k), bold=False)
    font_url = _load_font(round(20 * k), mono=True)
    font_footer = _load_font(round(19 * k), bold=False)

    text_x = margin_x + logo_size + round(20 * k)
    draw.text((text_x, header_y - round(2 * k)), "WipeIt", fill=(248, 250, 252, 255), font=font_brand)
    draw.text(
        (text_x + round(2 * k), header_y + round(52 * k)),
        "Secure Disk Erasure System",
        fill=(148, 163, 184, 235),
        font=font_sub,
    )

    # Clean dark glass-like center menu surface
    panel_top = round(148 * k)
    panel_bottom = h - round(106 * k)
    panel_radius = round(20 * k)
    draw.rounded_rectangle(
        (margin_x, panel_top, w - margin_x, panel_bottom),
        radius=panel_radius,
        fill=(11, 17, 29, 215),
        outline=(30, 41, 59, 255),
        width=max(1, round(2 * k)),
    )
    draw.line(
        [(margin_x + panel_radius, panel_top + max(1, round(2 * k))),
         (w - margin_x - panel_radius, panel_top + max(1, round(2 * k)))],
        fill=(56, 189, 248, 70),
        width=max(1, round(2 * k)),
    )

    # Minimalist footer: Left = erase capabilities, Right = GitHub URL
    footer_y = h - round(64 * k)
    draw.text(
        (margin_x + round(4 * k), footer_y),
        "ATA Secure Erase  ·  NVMe Sanitize / Format  ·  Nwipe",
        fill=(100, 116, 139, 255),
        font=font_footer,
    )

    url_text = "https://github.com/zzzz0317/WipeIt"
    ub = draw.textbbox((0, 0), url_text, font=font_url)
    uw = ub[2] - ub[0]
    draw.text(
        (w - margin_x - uw - round(4 * k), footer_y - round(1 * k)),
        url_text,
        fill=(125, 211, 252, 235),
        font=font_url,
    )

    final = img.convert("RGB")
    if scale > 1:
        final = final.resize((out_width, out_height), Image.Resampling.LANCZOS)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    final.save(output_path, format="PNG", optimize=True)
    print(f"Generated {out_width}x{out_height} splash: {output_path} ({output_path.stat().st_size} bytes)")


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    boot_dir = root / "live-build" / "config" / "includes.binary" / "boot"
    generate_splash(boot_dir / "splash-bios.png", 640, 480)
    generate_splash(boot_dir / "splash-uefi.png", 1920, 1080)
