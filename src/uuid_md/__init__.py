"""uuid_md — marko-based bullet-level markdown addressing.

See HANDOFF.md for the full design record.
"""
from .marko_doc import MarkoDoc, MARK_RE

__all__ = ["MarkoDoc", "MARK_RE"]