# !/usr/bin/python
# coding=utf-8
"""Recolour a base colour map by colour pairs, its texture kept.

Engine logic lives in :meth:`pythontk.ImgUtils.swap_colors`; this package holds only the Switchboard panel and
launcher.
"""

from pythontk.core_utils.module_resolver import bootstrap_package

__package__ = "extapps.texture_maps.color_swap"


DEFAULT_INCLUDE = {
    "launcher": ["ColorSwapUI"],
    "slots": ["ColorSwapSlots"],
}


bootstrap_package(globals(), include=DEFAULT_INCLUDE)


__all__ = ["ColorSwapUI", "ColorSwapSlots"]
