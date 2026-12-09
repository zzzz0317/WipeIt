# Auto-launch WipeIt interactive menu on tty2 (switching to it at boot);
# keep tty1 and tty3-tty6 as normal root shells.
export NCURSES_NO_UTF8_ACS=1

if [ -f ~/.bashrc ]; then
    . ~/.bashrc
fi

if [ "$(tty 2>/dev/null)" = "/dev/tty2" ] && [ -z "${WIPEIT_LAUNCHED:-}" ]; then
    export WIPEIT_LAUNCHED=1
    if command -v chvt >/dev/null 2>&1; then
        chvt 2 2>/dev/null || true
    fi
    /usr/local/bin/wipeit-launcher.sh
fi
