"""Package exports for `srt_generator`.

This module imports the implementation submodule and exposes its public
symbols so callers can `from srt_generator import generate_srt_from_audio`.
"""

from .srt_generator import *

__all__ = getattr(srt_generator, "__all__", [])
