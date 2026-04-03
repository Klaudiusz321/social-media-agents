"""Compatibility shim for legacy imports.

Use BrandGuidelinesManager from brand_guidelines_manager.py as the canonical
implementation.
"""

from .brand_guidelines_manager import BrandGuidelinesManager

__all__ = ["BrandGuidelinesManager"]