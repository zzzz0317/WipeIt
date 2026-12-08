"""WipeIt: Dedicated Live Linux disk erasure interactive CLI."""

from .version import format_display_version, resolve_version, to_pep440_version

__version__ = resolve_version()
_pep440_version = to_pep440_version(__version__)

__all__ = ["__version__", "format_display_version", "resolve_version", "to_pep440_version"]
