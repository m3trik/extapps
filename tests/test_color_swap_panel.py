#!/usr/bin/python
# coding=utf-8
"""Tests for the standalone Color Swap panel (``texture_maps/color_swap``): a base color map recolored by color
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
        # A dark green handle's two texels, a gray shaft, a white label.
        self.path = os.path.join(self.folder, "tools_BaseColor.png")
        image = Image.new("RGB", (4, 1))
        image.putdata([(46, 84, 47), (31, 60, 32), (128, 128, 128), (250, 250, 250)])
        image.save(self.path)
        for row in list(self.slots._rows):
            self.slots.remove_swap(row)
        self.slots.register_repoint(None)
        self.slots._sources.clear()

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
        self.assertEqual(px[2], (128, 128, 128))  # the gray shaft as it was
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

    def test_a_click_on_the_map_takes_its_color_into_the_picking_rows_from(self):
        row = self.slots.add_swap()
        self.assertEqual(self.slots.swaps(), [], "a row with no From moves nothing")
        self.assertFalse(self.slots.save_button.isEnabled())
        self.slots._on_hover(1, 0)
        self.slots._on_click(None)
        self.assertEqual(row["source"].color.name().upper(), "#1F3C20")
        self.assertEqual(len(self.slots.swaps()), 1)

    def test_a_host_selection_opens_its_color_map_and_skips_the_rest(self):
        normal = os.path.join(self.folder, "tools_Normal.png")
        Image.new("RGB", (2, 2), (128, 128, 255)).save(normal)
        self.slots.register_source("Selected Objects", lambda: [normal, self.path])
        self.slots.path = ""
        self.assertEqual(self.slots.open_from("Selected Objects"), self.path)
        self.slots.register_source("Selected Materials", lambda: [normal])
        self.assertIsNone(self.slots.open_from("Selected Materials"), "a normal map is no color map")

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

    def test_the_header_holds_the_preview_size_and_the_help_card_with_its_guide(self):
        """Bug: the preview size was added as "ComboBox", which the menu reads as a label's text, so the header's
        setup raised on every launch: no preview sizes. Fixed: 2026-11-29. The guide is the help card's link: the
        panel's help is declared once (HELP_SPEC) and its guide shares it."""
        from qtpy.QtWidgets import QComboBox

        menu = self.ui.header.menu
        self.assertIsInstance(menu.cmb_preview, QComboBox)
        self.assertEqual(menu.cmb_preview.currentData(), 1024)
        self.assertEqual(
            [menu.cmb_preview.itemData(i) for i in range(menu.cmb_preview.count())], list(self.slots.PREVIEW_SIZES)
        )
        self.assertIn("help", self.ui.header.buttons)
        self.assertEqual(self.ui.header.help_url(), self.slots.DOCS_URL)
        self.assertIn("Color Swap", self.ui.header.help_text())

    def test_a_click_on_a_gray_pixel_is_refused_and_says_why(self):
        """Bug: a gray, a white or a black has no hue; taken as a From it read as hue 0 and moved every red on the
        map. Fixed: 2026-11-29 -- the pick is refused, and the footer says why."""
        row = self.slots.add_swap()
        for x in (2, 3):  # the gray shaft, the white label
            self.slots._on_hover(x, 0)
            self.slots._on_click(None)
            self.assertEqual(self.slots.swaps(), [], "nothing moves")
            self.assertIn("gray", self.ui.footer.text().lower())
        self.assertFalse(row["set"])

    def test_save_never_writes_over_the_source_through_another_path(self):
        """Bug: the source was told from the output by comparing path text, so a junction or a link to its folder
        (a cloud-synced folder often is one) let Save write over the source. Fixed: 2026-11-29."""
        real = os.path.join(self.folder, "real")
        alias = os.path.join(self.folder, "alias")
        os.makedirs(real)
        source = os.path.join(real, "a_BaseColor.png")
        Image.new("RGB", (2, 1), (46, 84, 47)).save(source)
        try:
            if os.name == "nt":
                import _winapi

                _winapi.CreateJunction(real, alias)
            else:
                os.symlink(real, alias)
        except OSError as error:
            self.skipTest(f"no link can be made here: {error}")
        self.assertTrue(self.slots.open(source))
        self.slots.add_swap("#2F5430", "#D9701E")
        self.assertIsNone(self.slots.save(os.path.join(alias, "a_BaseColor.png")))
        self.assertEqual(self._pixels(source)[0], (46, 84, 47), "the source untouched")

    def test_a_new_source_fills_the_output_again_even_after_one_was_typed(self):
        """Bug: an output a person typed for one map stayed for the next, so saving the second map wrote over the
        first map's result without a word. Fixed: 2026-11-29 -- the output follows the map that is open."""
        self.ui.txt001.setText(os.path.join(self.folder, "result.png"))
        self.slots._output_edited()
        other = os.path.join(self.folder, "crate_BaseColor.png")
        Image.new("RGB", (2, 2), (200, 30, 30)).save(other)
        self.assertTrue(self.slots.open(other))
        self.assertEqual(self.ui.txt001.text(), os.path.join(self.folder, "crate_BaseColor_swapped.png"))

    def test_two_maps_of_one_name_are_both_offered(self):
        """Bug: a selection's maps were offered by file name alone, so two maps of one name in two folders were one
        entry and the first could not be picked. Fixed: 2026-11-29."""
        from unittest import mock

        folders = [os.path.join(self.folder, name) for name in ("door", "panel")]
        maps = []
        for folder in folders:
            os.makedirs(folder)
            maps.append(os.path.join(folder, "paint_BaseColor.png"))
            Image.new("RGB", (2, 2), (200, 30, 30)).save(maps[-1])
        self.slots.register_source("Selected Objects", lambda: maps)
        offered = []

        def pick(names, **_kwargs):
            offered.extend(names)
            return [names[0]]

        with mock.patch.object(self.slots.sb, "list_input_dialog", side_effect=pick):
            opened = self.slots.open_from("Selected Objects")
        self.assertEqual(len(offered), 2, offered)
        self.assertNotEqual(offered[0], offered[1])
        self.assertEqual(opened, maps[0])

    def test_save_writes_what_the_preview_shows(self):
        """A swap is measured once, on the map as previewed, and those same bands write the full map: what a person
        approved in the view is what is saved. Added: 2026-11-29 (before, each size was measured anew)."""
        from unittest import mock

        rng = np.random.default_rng(3)
        noisy = np.zeros((64, 64, 3), dtype=np.uint8)
        noisy[..., 1] = rng.integers(60, 200, (64, 64))  # greens of every strength
        noisy[..., 0] = rng.integers(0, 60, (64, 64))
        path = os.path.join(self.folder, "noisy_BaseColor.png")
        Image.fromarray(noisy, "RGB").save(path)
        with mock.patch.object(type(self.slots), "PREVIEW_SIZES", (16, 16, 16)):
            with mock.patch.object(self.slots, "_preview_size", return_value=16):
                self.assertTrue(self.slots.open(path))
                self.slots.add_swap("#208020", "#D9701E", 40)
                self._settle()
                bands = self.slots.bands()
                written = self.slots.save(os.path.join(self.folder, "noisy_out.png"))
        expected = np.asarray(ptk.ImgUtils.swap_hues(Image.open(path), bands, min_saturation=self.slots._floor()))
        self.assertTrue(np.array_equal(np.asarray(Image.open(written).convert("RGB")), expected))

    def test_a_save_that_is_canceled_writes_nothing_and_says_so(self):
        """A large map is saved a stripe at a time behind the footer's progress bar; canceled, nothing is written.
        Added: 2026-11-29."""
        from unittest import mock

        from pythontk.core_utils.cancel_scope import OperationCancelled

        self.slots.add_swap("#2F5430", "#D9701E")
        target = os.path.join(self.folder, "canceled.png")
        with mock.patch.object(ptk.ImgUtils, "swap_hues", side_effect=OperationCancelled()):
            self.assertIsNone(self.slots.save(target))
        self.assertFalse(os.path.exists(target))
        self.assertIn("canceled", self.ui.footer.text().lower())

    def test_the_view_is_set_to_take_dropped_files(self):
        """The drop test above hands the signal its paths; this holds the switch that lets a real drop reach it."""
        self.assertTrue(self.ui.image_view.acceptDrops())
        self.assertTrue(self.ui.image_view.viewport().acceptDrops())
        self.assertTrue(self.ui.image_view._file_drops)


if __name__ == "__main__":
    unittest.main()
