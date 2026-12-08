"""Generate sleek dark boot splash PNGs for UEFI GRUB (1920x1080) and Legacy BIOS ISOLINUX (640x480)."""

from __future__ import annotations

import math
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter, ImageFont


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


LOGO_ASSET_PATH = Path(__file__).resolve().parents[1] / "assets" / "logo" / "wipeit-logo-dark-512.png"
LIGHT_LOGO_MASTER_PATH = Path(__file__).resolve().parents[1] / "assets" / "logo" / "wipeit-logo-1024.png"
ICO_SIZES = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]


def _load_logo_image(target_height: int) -> Image.Image:
    """Load the official dark-mode WipeIt logo PNG, trim transparent margins, and resize smoothly."""
    if not LOGO_ASSET_PATH.is_file():
        raise FileNotFoundError(f"Logo asset not found: {LOGO_ASSET_PATH}")
    logo = Image.open(LOGO_ASSET_PATH).convert("RGBA")
    bbox = logo.getbbox()
    if bbox is not None:
        logo = logo.crop(bbox)
    w, h = logo.size
    target_width = max(1, round(w * (target_height / h)))
    return logo.resize((target_width, target_height), Image.Resampling.LANCZOS)


def _draw_brand_wordmark(
    draw: ImageDraw.ImageDraw,
    x: int,
    y: int,
    font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
) -> tuple[int, int]:
    """Draw two-tone 'WipeIt' wordmark ('Wipe' white + 'It' signature cyan #22d8c8) and return (w, h)."""
    w_bb = draw.textbbox((0, 0), "Wipe", font=font)
    full_bb = draw.textbbox((0, 0), "WipeIt", font=font)
    wipe_advance = round(draw.textlength("Wipe", font=font))
    draw.text((x - full_bb[0], y - full_bb[1]), "Wipe", fill=(248, 250, 252, 252), font=font)
    draw.text((x - full_bb[0] + wipe_advance, y - full_bb[1]), "It", fill=(34, 216, 200, 252), font=font)
    return (full_bb[2] - full_bb[0], full_bb[3] - full_bb[1])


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

    # Ultra-thin top accent strip (#22d8c8 -> #38bdf8 -> #dd8f0d)
    for x in range(w):
        t = x / (w - 1)
        if t < 0.76:
            u = t / 0.76
            r = int(34 + 22 * u)
            g = int(216 - 27 * u)
            b = int(200 + 48 * u)
        else:
            u = (t - 0.76) / 0.24
            r = int(56 + 165 * u)
            g = int(189 - 46 * u)
            b = int(248 - 235 * u)
        draw.line([(x, 0), (x, 4)], fill=(r, g, b, 235))

    # Subtle large decorative ring watermark in the far lower-right background
    wm_cx, wm_cy = int(w * 0.88), int(h * 0.68)
    for radius, alpha in [(260, 14), (190, 18), (120, 12)]:
        draw.ellipse(
            (wm_cx - radius, wm_cy - radius, wm_cx + radius, wm_cy + radius),
            outline=(34, 216, 200, alpha),
            width=2,
        )

    # Clean brand signature block in open lower-right area (above GRUB's bottom key hints)
    right_margin = 108
    block_y = int(h * 0.635)

    font_brand = _load_font(64, bold=True)
    font_sub = _load_font(22, bold=False)
    font_caps = _load_font(19, bold=False)
    font_url = _load_font(21, mono=True)

    full_bb = draw.textbbox((0, 0), "WipeIt", font=font_brand)
    bw, bh = full_bb[2] - full_bb[0], full_bb[3] - full_bb[1]
    sub_text = "Secure Disk Erasure System"
    sb = draw.textbbox((0, 0), sub_text, font=font_sub)
    sw, sh = sb[2] - sb[0], sb[3] - sb[1]

    text_col_w = max(bw, sw)
    text_right = w - right_margin
    text_left = text_right - text_col_w

    logo_img = _load_logo_image(target_height=104)
    logo_gap = 24
    logo_x = text_left - logo_gap - logo_img.width
    logo_y = block_y - 2

    img.paste(logo_img, (logo_x, logo_y), logo_img)
    _draw_brand_wordmark(draw, text_left, block_y + 4, font_brand)

    # Subtitle left-aligned directly under WipeIt
    sub_y = block_y + bh + 16
    draw.text((text_left, sub_y), sub_text, fill=(148, 163, 184, 235), font=font_sub)

    # Subtle accent divider line right-aligned spanning logo + text block
    div_y = max(sub_y + sh, logo_y + logo_img.height) + 22
    div_left = min(logo_x, text_right - 440)
    draw.line([(div_left, div_y), (text_right, div_y)], fill=(34, 216, 200, 90), width=2)

    # Capabilities line right-aligned
    # caps_text = "ATA Secure Erase  ·  NVMe Format / Sanitize  ·  Nwipe"
    caps_text = "ATA Secure Erase  ·  NVMe Sanitize/Format  ·  Nwipe"
    cb = draw.textbbox((0, 0), caps_text, font=font_caps)
    cw = cb[2] - cb[0]
    caps_y = div_y + 18
    draw.text((text_right - cw, caps_y), caps_text, fill=(100, 116, 139, 240), font=font_caps)

    # GitHub link right-aligned
    # url_text = "https://github.com/zzzz0317/WipeIt"
    url_text = "github.com/zzzz0317/WipeIt"
    ub = draw.textbbox((0, 0), url_text, font=font_url)
    uw = ub[2] - ub[0]
    url_y = caps_y + 34
    draw.text((text_right - uw, url_y), url_text, fill=(125, 211, 252, 240), font=font_url)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(output_path, format="PNG", optimize=True)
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
        if t < 0.76:
            u = t / 0.76
            r = int(34 + 22 * u)
            g = int(216 - 27 * u)
            b = int(200 + 48 * u)
        else:
            u = (t - 0.76) / 0.24
            r = int(56 + 165 * u)
            g = int(189 - 46 * u)
            b = int(248 - 235 * u)
        draw.line([(x, 0), (x, bar_h)], fill=(r, g, b, 235))

    margin_x = round(56 * k)
    logo_h = round(92 * k)
    header_y = round(34 * k)
    logo_img = _load_logo_image(target_height=logo_h)
    img.paste(logo_img, (margin_x, header_y), logo_img)

    font_brand = _load_font(round(48 * k), bold=True)
    font_sub = _load_font(round(20 * k), bold=False)
    font_url = _load_font(round(20 * k), mono=True)
    font_footer = _load_font(round(19 * k), bold=False)

    text_x = margin_x + logo_img.width + round(22 * k)
    _draw_brand_wordmark(draw, text_x, header_y + round(10 * k), font_brand)
    draw.text(
        (text_x + round(2 * k), header_y + round(64 * k)),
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
        # "ATA Secure Erase  ·  NVMe Format / Sanitize  ·  Nwipe",
        "ATA Secure Erase  ·  NVMe Sanitize/Format  ·  Nwipe",
        fill=(100, 116, 139, 255),
        font=font_footer,
    )

    # url_text = "https://github.com/zzzz0317/WipeIt"
    url_text = "github.com/zzzz0317/WipeIt"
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


def generate_autorun_icon(output_paths: list[Path]) -> None:
    """Generate a crisp multi-resolution Windows .ico with a subtle white sticker halo
    so the hand-drawn brown outlines stay vivid on both Light and Dark Windows Explorer."""
    if not LIGHT_LOGO_MASTER_PATH.is_file():
        raise FileNotFoundError(f"Master logo asset not found: {LIGHT_LOGO_MASTER_PATH}")

    src = Image.open(LIGHT_LOGO_MASTER_PATH).convert("RGBA")
    bbox = src.getbbox()
    if bbox is not None:
        src = src.crop(bbox)

    # Fit cropped artwork into a tight centered 512x512 square canvas (~6% margin for halo + breathing room)
    canvas_size = 512
    inner_max = int(canvas_size * 0.88)
    scale = min(inner_max / src.width, inner_max / src.height)
    rw = max(1, round(src.width * scale))
    rh = max(1, round(src.height * scale))
    art = src.resize((rw, rh), Image.Resampling.LANCZOS)

    base = Image.new("RGBA", (canvas_size, canvas_size), (0, 0, 0, 0))
    ox = (canvas_size - rw) // 2
    oy = (canvas_size - rh) // 2
    base.paste(art, (ox, oy), art)

    # Subtle circular white die-cut contour (invisible on white Light Mode, crisp contrast on Dark Mode)
    alpha = base.getchannel("A")
    # Exclude faint ground shadow from halo expansion so bottom stays crisp
    solid_mask = alpha.point(lambda a: 255 if a > 80 else 0)
    blurred = solid_mask.filter(ImageFilter.GaussianBlur(5.0))
    smooth_halo = blurred.point(lambda a: 255 if a >= 40 else int(a * 6.3))

    halo_layer = Image.new("RGBA", (canvas_size, canvas_size), (255, 255, 255, 0))
    halo_layer.putalpha(smooth_halo)
    composed = Image.alpha_composite(halo_layer, base)

    for out_path in output_paths:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        composed.save(out_path, format="ICO", sizes=ICO_SIZES)
        print(f"Generated multi-size ICO ({len(ICO_SIZES)} sizes): {out_path} ({out_path.stat().st_size} bytes)")


def generate_autorun_inf(output_path: Path, icon_name: str = "wipeit.ico", label: str = "WipeIt") -> None:
    """Write Windows autorun.inf with strict CRLF line endings for ISO/USB drive branding."""
    content = f"[autorun]\r\nicon={icon_name}\r\nlabel={label}\r\n"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(content.encode("ascii"))
    print(f"Generated Windows autorun.inf: {output_path} ({output_path.stat().st_size} bytes)")


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    binary_root = root / "live-build" / "config" / "includes.binary"
    boot_dir = binary_root / "boot"
    generate_bios_splash(boot_dir / "splash-bios.png")
    generate_uefi_splash(boot_dir / "splash-uefi.png")
    generate_autorun_icon([root / "assets" / "logo" / "wipeit.ico", binary_root / "wipeit.ico"])
    generate_autorun_inf(binary_root / "autorun.inf", icon_name="wipeit.ico", label="WipeIt")
