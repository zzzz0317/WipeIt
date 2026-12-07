#!/bin/bash
# Launch WipeIt interactive menu on tty1, using fbterm when framebuffer is present for CJK support.

export LANG=zh_CN.UTF-8
export LC_ALL=zh_CN.UTF-8
export NCURSES_NO_UTF8_ACS=1

# Ensure UTF-8 input/output and prevent kernel console blanking
stty iutf8 2>/dev/null || true
setterm -blank 0 -powerdown 0 2>/dev/null || true

if [ -e /dev/fb0 ] && command -v fbterm >/dev/null 2>&1; then
    export FBTERM=1
    fbterm --font-names="WenQuanYi Micro Hei Mono,WenQuanYi Micro Hei" --font-size=16 -- /usr/local/bin/wipeit
else
    # Fallback to English on bare VGA / serial consoles where CJK glyphs cannot render
    WIPEIT_LANG=en /usr/local/bin/wipeit
fi

echo ""
echo "WipeIt menu exited. You are now in a root shell."
echo "Run 'wipeit' (or '/usr/local/bin/wipeit-launcher.sh') to restart the menu."
