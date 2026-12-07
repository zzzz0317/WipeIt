"""Generate sleek dark boot splash PNGs for UEFI GRUB (1920x1080) and Legacy BIOS ISOLINUX (640x480)."""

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


def _create_ambient_background(
    w: int,
    h: int,
    glow1_pos: tuple[float, float] = (0.14, 0.12),
    glow2_pos: tuple[float, float] = (0.86, 0.80),
) -> Image.Image:
    """Create a rich dark obsidian canvas with subtle, smooth ambient cyan/indigo auras."""
    gw, gh = 160, int(160 * h / w)
    bg = Image.new("RGB", (gw, gh))
    px = bg.load()
    assert px is not None

    g1x, g1y = glow1_pos
    g2x, g2y = glow2_pos

    for y in range(gh):
        ny = y / (gh - 1)
        for x in range(gw):
            nx = x / (gw - 1)
            r = 8.0 + 3.0 * (1.0 - ny)
            g = 12.0 + 4.0 * (1.0 - ny)
            b = 20.0 + 7.0 * (1.0 - ny)

            # Soft cyan-blue ambient glow
            d1 = math.hypot((nx - g1x) * 1.15, (ny - g1y) * 1.55)
            glow1 = max(0.0, 1.0 - d1 / 0.62) ** 2.4
            r += 10.0 * glow1
            g += 44.0 * glow1
            b += 64.0 * glow1

            # Subtle indigo-cyan accent glow near brand cluster
            d2 = math.hypot((nx - g2x) * 1.15, (ny - g2y) * 1.45)
            glow2 = max(0.0, 1.0 - d2 / 0.56) ** 2.5
            r += 14.0 * glow2
            g += 32.0 * glow2
            b += 58.0 * glow2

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


def generate_uefi_splash(output_path: Path, out_width: int = 1920, out_height: int = 1080) -> None:
    """Generate a clean borderless 1920x1080 wallpaper for UEFI GRUB.

    GRUB gfxterm draws its own menu border spanning the full screen width and places
    the 6 boot entries near the top-left. Keeping the canvas borderless with branding
    placed cleanly in the open lower-right area ensures zero box misalignment and zero
    text overlap across all resolutions (720p, 1080p, 2K, 4K).
    """
    w, h = out_width, out_height
    img = _create_ambient_background(w, h, glow1_pos=(0.18, 0.16), glow2_pos=(0.82, 0.72))
    draw = ImageDraw.Draw(img, "RGBA")

    # Ultra-thin top accent strip
    for x in range(w):
        t = x / (w - 1)
        r = int(34 + 65 * t)
        g = int(211 - 109 * t)
        b = int(238 + 3 * t)
        draw.line([(x, 0), (x, 4)], fill=(r, g, b, 230))

    # Subtle large decorative ring watermark in the far lower-right background
    wm_cx, wm_cy = int(w * 0.88), int(h * 0.68)
    for radius, alpha in [(260, 14), (190, 18), (120, 12)]:
        draw.ellipse(
            (wm_cx - radius, wm_cy - radius, wm_cx + radius, wm_cy + radius),
            outline=(56, 189, 248, alpha),
            width=2,
        )

    # Clean brand signature block in open lower-right area (above GRUB's bottom key hints)
    right_margin = 108
    block_y = int(h * 0.65)

    font_brand = _load_font(62, bold=True)
    font_sub = _load_font(22, bold=False)
    font_caps = _load_font(19, bold=False)
    font_url = _load_font(21, mono=True)

    brand_text = "WipeIt"
    bb = draw.textbbox((0, 0), brand_text, font=font_brand)
    bw, bh = bb[2] - bb[0], bb[3] - bb[1]

    logo_size = 76
    logo_gap = 22
    brand_x = w - right_margin - bw
    logo_x = brand_x - logo_gap - logo_size
    logo_y = block_y + 4

    _draw_logo(draw, logo_x, logo_y, logo_size)
    draw.text((brand_x - bb[0], block_y - bb[1] + 8), brand_text, fill=(248, 250, 252, 250), font=font_brand)

    # Subtitle right-aligned under WipeIt
    sub_text = "Secure Disk Erasure System"
    sb = draw.textbbox((0, 0), sub_text, font=font_sub)
    sw = sb[2] - sb[0]
    sub_y = block_y + logo_size + 18
    draw.text((w - right_margin - sw, sub_y), sub_text, fill=(148, 163, 184, 235), font=font_sub)

    # Subtle accent divider line right-aligned
    div_y = sub_y + 38
    draw.line([(w - right_margin - 420, div_y), (w - right_margin, div_y)], fill=(56, 189, 248, 85), width=2)

    # Capabilities line right-aligned
    caps_text = "ATA Secure Erase  ·  NVMe Format / Sanitize  ·  Nwipe"
    cb = draw.textbbox((0, 0), caps_text, font=font_caps)
    cw = cb[2] - cb[0]
    caps_y = div_y + 18
    draw.text((w - right_margin - cw, caps_y), caps_text, fill=(100, 116, 139, 240), font=font_caps)

    # GitHub link right-aligned
    url_text = "https://github.com/zzzz0317/WipeIt"
    ub = draw.textbbox((0, 0), url_text, font=font_url)
    uw = ub[2] - ub[0]
    url_y = caps_y + 34
    draw.text((w - right_margin - uw, url_y), url_text, fill=(125, 211, 252, 240), font=font_url)

    final = img.convert("RGB")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    final.save(output_path, format="PNG", optimize=True)
    print(f"Generated UEFI {out_width}x{out_height} splash: {output_path} ({output_path.stat().st_size} bytes)")


def generate_bios_splash(output_path: Path, out_width: int = 640, out_height: int = 480) -> None:
    """Generate a 2x-supersampled 640x480 splash for Legacy BIOS ISOLINUX vesamenu (borderless menu)."""
    scale = 2
    w, h = out_width * scale, out_height * scale
    k = h / 960.0

    img = _create_ambient_background(w, h)
    draw = ImageDraw.Draw(img, "RGBA")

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

    # ISOLINUX stdmenu.cfg hides its own border and uses fixed 640x480 coordinates, so this card aligns cleanly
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
        [
            (margin_x + panel_radius, panel_top + max(1, round(2 * k))),
            (w - margin_x - panel_radius, panel_top + max(1, round(2 * k))),
        ],
        fill=(56, 189, 248, 70),
        width=max(1, round(2 * k)),
    )

    footer_y = h - round(64 * k)
    draw.text(
        (margin_x + round(4 * k), footer_y),
        "ATA Secure Erase  ·  NVMe Format / Sanitize  ·  Nwipe",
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

    final = img.convert("RGB").resize((out_width, out_height), Image.Resampling.LANCZOS)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    final.save(output_path, format="PNG", optimize=True)
    print(f"Generated BIOS {out_width}x{out_height} splash: {output_path} ({output_path.stat().st_size} bytes)")


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    boot_dir = root / "live-build" / "config" / "includes.binary" / "boot"
    generate_bios_splash(boot_dir / "splash-bios.png")
    generate_uefi_splash(boot_dir / "splash-uefi.png")
