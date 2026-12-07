# Auto-launch WipeIt interactive menu on tty1; keep tty2-tty6 as normal root shells.
export NCURSES_NO_UTF8_ACS=1

if [ -f ~/.bashrc ]; then
    . ~/.bashrc
fi

if [ "$(tty 2>/dev/null)" = "/dev/tty1" ] && [ -z "${WIPEIT_LAUNCHED:-}" ]; then
    export WIPEIT_LAUNCHED=1
    /usr/local/bin/wipeit-launcher.sh
fi
