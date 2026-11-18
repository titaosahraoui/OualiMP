"""Numbering: gapless yearly document numbers. Public interface of the module.

This is a bottom-level module: it depends on no other business module."""

from oualimp.modules.numbering.models import DocCounter
from oualimp.modules.numbering.service import next_number

__all__ = ["DocCounter", "next_number"]
