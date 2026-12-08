"""WipeIt: Dedicated Live Linux disk erasure interactive CLI."""

from .version import format_display_version, resolve_version, to_pep440_version

PROJECT_URL = "https://github.com/zzzz0317/WipeIt"
__version__ = resolve_version()
_pep440_version = to_pep440_version(__version__)

__all__ = [
    "PROJECT_URL",
    "__version__",
    "format_display_version",
    "resolve_version",
    "to_pep440_version",
]
