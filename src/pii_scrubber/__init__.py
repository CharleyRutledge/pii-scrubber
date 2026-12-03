from .core import ScrubResult, scrub, scrub_file
from .entities import EntityMatch
from .redact import redact_file

__all__ = ["scrub", "scrub_file", "ScrubResult", "EntityMatch", "redact_file"]

try:
    from importlib.metadata import version as _version

    __version__ = _version("pii-scrubber")
except Exception:  # not installed (e.g. running from a bare checkout)
    __version__ = "0.3.0"
