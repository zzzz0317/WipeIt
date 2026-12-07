"""CLI entrypoint for WipeIt."""

from __future__ import annotations

import argparse
import os
import sys
from typing import Optional

from . import __version__
from .app import WipeItApp
from .executor import MockBackend, SystemBackend
from .i18n import Translator
from .ui import ConsoleUI


def _detect_default_lang() -> str:
    env_lang = os.environ.get("WIPEIT_LANG", "").strip().lower()
    if env_lang in ("zh", "en"):
        return env_lang
    return "en"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="wipeit",
        description="WipeIt - Interactive Live Linux Disk Erasure System",
    )
    parser.add_argument(
        "--demo",
        action="store_true",
        help="Run in simulated hardware demo mode (safe to test on any OS; makes zero disk changes)",
    )
    parser.add_argument(
        "--lang",
        choices=["zh", "en"],
        default=None,
        help="Skip startup language menu and start directly in the specified language",
    )
    parser.add_argument(
        "--no-color",
        action="store_true",
        help="Disable ANSI color output",
    )
    parser.add_argument(
        "--no-clear",
        action="store_true",
        help="Disable terminal screen clearing between menus",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"wipeit {__version__}",
    )
    return parser


def main(argv: Optional[list[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    lang = args.lang or _detect_default_lang()
    backend: SystemBackend = MockBackend() if args.demo else SystemBackend()
    translator = Translator(lang=lang)
    ui = ConsoleUI(
        translator=translator,
        use_color=not args.no_color,
        clear_enabled=not args.no_clear,
    )
    app = WipeItApp(
        backend=backend,
        ui=ui,
        prompt_language=(args.lang is None),
        show_disclaimer=True,
    )
    return app.run()


if __name__ == "__main__":
    sys.exit(main())
