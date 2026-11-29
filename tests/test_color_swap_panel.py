#!/usr/bin/python
# coding=utf-8
"""Tests for the standalone Color Swap panel (``texture_maps/color_swap``): a base colour map recoloured by colour
pairs, its texture kept (the engine, ``ImgUtils.swap_colors``, is pythontk's and tested there), and the two hooks a
host opens it with: the selections a map comes from, and the scene taking the result.

The real panel is built offscreen; a map is opened by path (the dialog is the person's), swaps added in code as
Add Swap adds them, and the picks made as a click on the map makes them.
"""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import sys
import unittest

import numpy as np
from PIL import Image

import pythontk as ptk

from uitk.testing import TestSandbox

TestSandbox.activate()


class TestColorSwapPanel(unittest.TestCase):
    """Open, swap, save: the result beside the source, the source untouched."""

    @classmethod
    def setUpClass(cls):
        from qtpy.QtWidgets import QApplication

        from extapps.texture_maps.color_swap.launcher import ColorSwapUI

        cls.app = QApplication.instance() or QApplication(sys.argv)
        cls.ui = ColorSwapUI()
        cls.ui.show()  # offscreen: runs the deferred wiring
        for _ in range(20):
            cls.app.processEvents()
        cls.slots = cls.ui.slots

    @classmethod
    def tearDownClass(cls):
        cls.ui.deleteLater()
        cls.app.processEvents()

    def setUp(self):
        temp = ptk.TempArtifacts("color_swap_panel", policy="scoped")
        self.addCleanup(temp.cleanup)
        self.folder = temp.dir_path()
        # A dark green handle's two texels, a grey shaft, a white label.
        self.path = os.path.join(self.folder, "tools_BaseColor.png")
        image = Image.new("RGB", (4, 1))
        image.putdata([(46, 84, 47), (31, 60, 32), (128, 128, 128), (250, 250, 250)])
        image.save(self.path)
        for row in list(self.slots._rows):
            self.slots.remove_swap(row)
        self.slots.register_repoint(None)
        self.slots._sources.clear()
        self.slots._output_typed = False
        self.assertTrue(self.slots.open(self.path))

    def _settle(self):
        for _ in range(5):
            self.app.processEvents()
        self.slots.refresh()

    def _pixels(self, path):
        return [tuple(int(c) for c in p) for p in np.asarray(Image.open(path).convert("RGB"))[0]]

    def test_the_output_fills_beside_the_source_and_save_writes_the_result_there(self):
        self.assertEqual(self.ui.txt001.text(), os.path.join(self.folder, "tools_BaseColor_swapped.png"))
        self.slots.add_swap("#2F5430", "#D9701E", 25)
        self._settle()
        self.assertIsNotNone(self.ui.image_view.wipe_position(), "the swap shown right of the wipe line")
        self.assertTrue(self.slots.save_button.isEnabled())
        written = self.slots.save_output()
        self.assertEqual(written, self.ui.txt001.text())
        px = self._pixels(written)
        self.assertGreater(px[0][0], px[0][2] + 60)  # the green is orange now: red well over blue
        self.assertEqual(px[2], (128, 128, 128))  # the grey shaft as it was
        self.assertEqual(px[3], (250, 250, 250))  # the label's white as it was
        self.assertEqual(self._pixels(self.path)[0], (46, 84, 47), "the source untouched")

    def test_a_map_dropped_on_the_view_opens(self):
        other = os.path.join(self.folder, "crate_BaseColor.png")
        Image.new("RGB", (2, 2), (200, 30, 30)).save(other)
        self.ui.image_view.files_dropped.emit([os.path.join(self.folder, "notes.txt"), other])
        self.assertEqual(self.slots.path, other)

    def test_save_never_writes_over_the_source(self):
        self.slots.add_swap("#2F5430", "#D9701E")
        self.assertIsNone(self.slots.save(self.path))

    def test_a_click_on_the_map_takes_its_colour_into_the_picking_rows_from(self):
        row = self.slots.add_swap()
        self.assertEqual(self.slots.swaps(), [], "a row with no From moves nothing")
        self.assertFalse(self.slots.save_button.isEnabled())
        self.slots._on_hover(1, 0)
        self.slots._on_click(None)
        self.assertEqual(row["source"].color.name().upper(), "#1F3C20")
        self.assertEqual(len(self.slots.swaps()), 1)

    def test_a_host_selection_opens_its_colour_map_and_skips_the_rest(self):
        normal = os.path.join(self.folder, "tools_Normal.png")
        Image.new("RGB", (2, 2), (128, 128, 255)).save(normal)
        self.slots.register_source("Selected Objects", lambda: [normal, self.path])
        self.slots.path = ""
        self.assertEqual(self.slots.open_from("Selected Objects"), self.path)
        self.slots.register_source("Selected Materials", lambda: [normal])
        self.assertIsNone(self.slots.open_from("Selected Materials"), "a normal map is no colour map")

    def test_the_scene_takes_the_result_only_while_the_host_offers_and_the_box_is_on(self):
        self.assertFalse(self.ui.chk_use.isVisibleTo(self.ui), "standalone: no scene to use it in")
        asked = []
        self.slots.register_repoint(lambda old, new: asked.append((old, new)) or 2)
        self.assertTrue(self.ui.chk_use.isVisibleTo(self.ui))
        self.slots.add_swap("#2F5430", "#D9701E")
        self.ui.chk_use.setChecked(True)
        written = self.slots.save_output()
        self.assertEqual(asked, [(self.path, written)])
        self.ui.chk_use.setChecked(False)
        self.slots.save_output()
        self.assertEqual(len(asked), 1, "off: the scene keeps the source")


if __name__ == "__main__":
    unittest.main()
