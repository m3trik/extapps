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
        self.slots.register_region("Selection", None)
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

    # ---- a host's region: the swap limited to a mesh, or to some of its faces --------------------------------------
    LEFT = [[(0.0, 0.0), (0.5, 0.0), (0.5, 1.0)], [(0.0, 0.0), (0.5, 1.0), (0.0, 1.0)]]
    RIGHT = [[(0.5, 0.0), (1.0, 0.0), (1.0, 1.0)], [(0.5, 0.0), (1.0, 1.0), (0.5, 1.0)]]

    def _two_parts(self):
        """A map of two green parts, a dark worn one (the left half) and a bright one: open, with a swap of the
        dark green to orange. Returns its pixels."""
        import colorsys

        def rgb(h, s, v):
            return tuple(int(round(c * 255)) for c in colorsys.hsv_to_rgb(h / 360.0, s, v))

        data = np.zeros((8, 8, 3), np.uint8)
        data[:, :4], data[:, 4:] = rgb(120, 0.5, 0.3), rgb(120, 0.9, 0.9)
        path = os.path.join(self.folder, "parts_BaseColor.png")
        Image.fromarray(data, "RGB").save(path)
        self.assertTrue(self.slots.open(path))
        self.slots.add_swap("#%02X%02X%02X" % rgb(120, 0.5, 0.3), "#F57C00", 25)
        return data

    def test_a_hosts_region_limits_the_preview_and_the_saved_map(self):
        """Added: 2026-12-13 -- a swap limited to the host's selection (a mesh, or some of its faces): only its
        part of the map moves, and its own pixels' average lands on the color asked for."""
        self.assertFalse(self.ui.chk_region.isVisibleTo(self.ui), "standalone: no selection to limit to")
        data = self._two_parts()
        asked = []
        self.slots.register_region("Selection", lambda path: asked.append(path) or (self.LEFT, self.RIGHT))
        self.assertTrue(self.ui.chk_region.isVisibleTo(self.ui))
        self.assertEqual(self.ui.chk_region.text(), "Limit to Selection")
        self.assertFalse(self.ui.chk_region.isChecked(), "offered, never on by itself")
        self.ui.chk_region.setChecked(True)
        self._settle()
        self.assertEqual(asked, [self.slots.path], "read at the click, for the map that is open")
        preview = Image.fromarray(self.slots._preview)
        left = np.zeros((8, 8), bool)
        left[:, :4] = True
        self.assertEqual(self.slots.bands(), ptk.ImgUtils.swap_bands(preview, self.slots.swaps(), mask=left))
        shown = self.slots._shown(self.slots._preview)
        self.assertTrue(np.array_equal(shown[:, :4], data[:, :4]), "the region as it is")
        self.assertTrue((shown[:, 4:].astype(int).sum(axis=-1) < data[:, 4:].astype(int).sum(axis=-1)).all(), "the rest dimmed")
        written = self.slots.save(os.path.join(self.folder, "limited.png"))
        px = np.asarray(Image.open(written).convert("RGB"))
        self.assertTrue(np.array_equal(px[:, 4:], data[:, 4:]), "the other part exactly as it was")
        for got, want in zip(px[:, :4].reshape(-1, 3).mean(axis=0), (0xF5, 0x7C, 0x00)):
            self.assertAlmostEqual(got, want, delta=3.0)
        self.ui.chk_region.setChecked(False)
        self._settle()
        whole = np.asarray(Image.open(self.slots.save(os.path.join(self.folder, "whole.png"))).convert("RGB"))
        self.assertFalse(np.array_equal(whole[:, 4:], data[:, 4:]), "off: the whole map again")
        self.assertTrue(np.array_equal(self.slots._shown(self.slots._preview), data), "and nothing dimmed")

    def test_a_region_goes_with_its_map_and_is_never_saved_with_the_swaps(self):
        """A region is one scene's selection on one map; the swaps are kept between maps and sessions."""
        import json

        self._two_parts()
        self.slots.register_region("Selection", lambda path: (self.LEFT, self.RIGHT))
        self.ui.chk_region.setChecked(True)
        self.assertIsNotNone(self.slots._region)
        saved = json.loads(self.ui.settings.value(self.slots.SWAPS_KEY))
        self.assertEqual([sorted(swap) for swap in saved], [["from", "to", "width"]])
        stored = [key for key in self.ui.state.qsettings.keys() if key.split("/")[-2:-1] == ["chk_region"]]
        self.assertEqual(stored, [], "the box is not stored, so a panel built again starts with it off")
        self.assertTrue(self.slots.open(self.path))  # another map
        self.assertFalse(self.ui.chk_region.isChecked())
        self.assertIsNone(self.slots._region)

    def _limit(self) -> str:
        """Turn the box on; what the panel said (the footer cuts a long line's middle, so the words are read
        where they are said)."""
        from unittest import mock

        with mock.patch.object(self.slots, "_say") as say:
            self.ui.chk_region.setChecked(True)
        return say.call_args[0][0] if say.call_args else ""

    def test_a_region_the_host_cannot_give_is_refused_and_says_why(self):
        self._two_parts()

        def refuses(path):
            raise ValueError("The map repeats across its faces.")

        self.slots.register_region("Selection", refuses)
        self.assertEqual(self._limit(), "The map repeats across its faces.")
        self.assertFalse(self.ui.chk_region.isChecked())
        self.slots.register_region("Selection", lambda path: (np.zeros((0, 3, 2)), self.RIGHT))
        self.assertEqual(self._limit(), "No face of the selection reads this map.")
        self.assertFalse(self.ui.chk_region.isChecked())
        self.assertIsNone(self.slots._region)
        self.slots.register_region("Selection", None)
        self.assertEqual(self._limit(), "No selection to limit to here.", "asked in code, with no host offering one")
        self.assertFalse(self.ui.chk_region.isChecked())

    def test_hooks_handed_before_the_first_show_keep_the_saved_swaps(self):
        """Bug: a host hands the panel its hooks before it shows it (``launch(name, show=False)``), and the saved
        swaps come back as rows on that first show. ``register_region`` stored the rows (none yet) over the saved
        ones, so every open from Maya or Blender forgot the swaps. Fixed: 2026-12-13."""
        import json

        from extapps.texture_maps.color_swap.launcher import ColorSwapUI

        ui = ColorSwapUI()
        self.addCleanup(ui.deleteLater)
        saved = json.dumps([{"from": "#2F5430", "to": "#D9701E", "width": 25}])
        ui.settings.setValue(ui.slots.SWAPS_KEY, saved)
        ui.slots.register_source("Selected Objects", lambda: [])
        ui.slots.register_region("Selection", lambda path: ([], []))
        ui.slots.register_repoint(lambda old, new: 0)
        self.assertFalse(ui.slots.limit_to_region(True), "asked in code before a map is open")
        self.assertEqual(ui.settings.value(ui.slots.SWAPS_KEY), saved, "nothing is stored before the rows are back")
        ui.show()
        for _ in range(20):
            self.app.processEvents()
        self.assertEqual([str(swap["from"]).upper() for swap in ui.slots.swaps()], ["#2F5430"])

    def test_a_region_that_fails_is_said_and_leaves_no_limit(self):
        """Bug: only a host's ValueError was caught. Any other failure of the host, or UVs no mask can be made of,
        escaped the box's slot with the box left on and the region half set, so every redraw failed after it.
        Fixed: 2026-12-13."""
        self._two_parts()

        def fails(path):
            raise RuntimeError("The scene could not be read.")

        self.slots.register_region("Selection", fails)
        self.assertEqual(self._limit(), "The scene could not be read.")
        self.assertFalse(self.ui.chk_region.isChecked())
        thrown = [[(0.1, 0.1), (0.2, 0.1), (5000.0, 0.3)]]  # a UV point thrown 5,000 tiles out
        self.slots.register_region("Selection", lambda path: (thrown, self.RIGHT))
        self.assertIn("5,000 tiles", self._limit())
        self.assertFalse(self.ui.chk_region.isChecked())
        self.assertIsNone(self.slots._region)
        self.slots.refresh()  # and the panel still draws

    def test_a_region_other_faces_lie_over_says_they_change_too(self):
        """UVs laid over each other read the same texels: the swap reaches those faces, and the panel says so."""
        self._two_parts()
        self.slots.register_region("Selection", lambda path: (self.LEFT, self.LEFT))
        self.assertEqual(self._limit(), "Limited to the selection; faces over 100% of it change too.")
        self.assertTrue(self.ui.chk_region.isChecked(), "still limited: the part is its own")
        self.slots.register_region("Selection", lambda path: (self.LEFT, self.RIGHT))
        self.assertEqual(self._limit(), "Limited to the selection: 50% of the map.")

    # ---- the output field's disable action: Save writes over the source ----------------------------------------------
    def _output_action(self):
        """The Output field's disable action (its option box): the button a person clicks."""
        from uitk import DisableOption

        return self.ui.txt001.option_box.find_option(DisableOption)

    def _overwrite(self):
        """Disable the Output field as a click on its action does; put back when the test ends."""
        action = self._output_action()
        self.assertIsNotNone(action, "the Output field has a disable action")
        self.addCleanup(self.slots.overwrite_source, False)
        action.widget.click()

    def _save(self):
        """Save as the button does; the path written, and what the panel said last (the footer cuts a long
        line's middle, so the words are read where they are said)."""
        from unittest import mock

        with mock.patch.object(self.slots, "_say") as say:
            written = self.slots.save_output()
        return written, (say.call_args[0][0] if say.call_args else "")

    def test_the_output_fields_disable_action_makes_save_write_over_the_source(self):
        """Asked 2026-12-13: a result saved over its source, by an action in the Output field's option box that
        disables the field. Off by default, so the source is written over only where a person says so."""
        swapped = os.path.join(self.folder, "tools_BaseColor_swapped.png")
        self.slots.add_swap("#2F5430", "#D9701E", 25)
        self.assertFalse(self.slots.overwrites())
        self.assertTrue(self.ui.txt001.isEnabled())
        self._overwrite()
        self.assertTrue(self.slots.overwrites())
        self.assertFalse(self.ui.txt001.isEnabled(), "the field is disabled while Save writes over the source")
        self.assertEqual(self.ui.txt001.text(), "", "and names no other map")
        self.assertIn("source", self.ui.txt001.placeholderText().lower())
        written, said = self._save()
        self.assertEqual(written, self.path)
        px = self._pixels(self.path)
        self.assertGreater(px[0][0], px[0][2] + 60)  # the source's green is orange now
        self.assertEqual(px[2], (128, 128, 128))
        self.assertEqual(os.listdir(self.folder), ["tools_BaseColor.png"], "no other map, and no part file left")
        self.assertEqual(said, "Saved over tools_BaseColor.png")
        self.assertFalse(os.path.exists(swapped))

    def test_a_blank_output_writes_the_default_name_beside_the_source(self):
        """Asked 2026-12-13: "Blank should give a default name from the original base name". A blank Output was
        refused ("Name the output map."); it writes ``<name>_swapped`` beside the source, the name the field fills
        with, and shows that name while it is blank."""
        default = os.path.join(self.folder, "tools_BaseColor_swapped.png")
        self.slots.add_swap("#2F5430", "#D9701E", 25)
        self.ui.txt001.setText("")
        self.assertEqual(self.ui.txt001.placeholderText(), "<tools_BaseColor_swapped.png>")
        self.assertEqual(self._save(), (default, "Saved tools_BaseColor_swapped.png"))
        self.assertEqual(self.ui.txt001.text(), "", "the field stays as the person left it")
        self.assertGreater(self._pixels(default)[0][0], self._pixels(default)[0][2] + 60)  # the green is orange
        self.assertEqual(self._pixels(self.path)[0], (46, 84, 47), "the source untouched")

    def test_a_blank_outputs_default_follows_the_open_map_and_the_scene_takes_it(self):
        other = os.path.join(self.folder, "crate_BaseColor.png")
        Image.new("RGB", (2, 1), (46, 84, 47)).save(other)
        asked = []
        self.slots.register_repoint(lambda old, new: asked.append((old, new)) or 1)
        self.ui.chk_use.setChecked(True)
        self.assertTrue(self.slots.open(other))
        self.slots.add_swap("#2F5430", "#D9701E", 25)
        self.ui.txt001.setText("")
        self.assertEqual(self.ui.txt001.placeholderText(), "<crate_BaseColor_swapped.png>")
        default = os.path.join(self.folder, "crate_BaseColor_swapped.png")
        self.assertEqual(self._save()[0], default)
        self.assertEqual(asked, [(other, default)])

    def test_an_enabled_output_never_names_the_source(self):
        """Overwriting is the action's alone: an Output naming the source writes nothing."""
        self.slots.add_swap("#2F5430", "#D9701E", 25)
        self.ui.txt001.setText(self.path)
        written, said = self._save()
        self.assertIsNone(written)
        self.assertIn("Not over the source", said)
        self.assertEqual(self._pixels(self.path)[0], (46, 84, 47), "the source untouched")

    def test_the_output_name_comes_back_when_overwriting_ends_and_follows_the_open_map(self):
        typed = os.path.join(self.folder, "result.png")
        self.ui.txt001.setText(typed)
        self._overwrite()
        self.assertTrue(self.slots.open(self.path))  # the same map again: the typed output is still its own
        self.slots.overwrite_source(False)
        self.assertTrue(self.ui.txt001.isEnabled())
        self.assertEqual(self.ui.txt001.text(), typed)
        self.assertEqual(self.ui.txt001.placeholderText(), "<tools_BaseColor_swapped.png>")
        self.slots.overwrite_source(True)
        other = os.path.join(self.folder, "crate_BaseColor.png")
        Image.new("RGB", (2, 2), (200, 30, 30)).save(other)
        self.assertTrue(self.slots.open(other))
        self.assertEqual(self.ui.txt001.text(), "", "still overwriting: the field names nothing")
        self.slots.overwrite_source(False)
        self.assertEqual(self.ui.txt001.text(), os.path.join(self.folder, "crate_BaseColor_swapped.png"))

    def test_the_disabled_output_is_kept_for_the_next_session(self):
        """The choice is a setting, as the sibling apps' disabled fields are: the panel built again starts with it,
        says so in the field, and still hands the name back."""
        from extapps.texture_maps.color_swap.launcher import ColorSwapUI

        typed = os.path.join(self.folder, "result.png")
        self.ui.txt001.setText(typed)
        self._overwrite()
        again = ColorSwapUI()
        self.addCleanup(again.deleteLater)
        self.addCleanup(again.close)
        again.show()
        for _ in range(20):
            self.app.processEvents()
        self.assertTrue(again.slots.overwrites())
        self.assertFalse(again.txt001.isEnabled())
        self.assertEqual(again.txt001.placeholderText(), again.slots.OVERWRITES)
        again.slots.overwrite_source(False)
        self.assertEqual(again.txt001.text(), typed)

    def test_the_scene_reads_an_overwritten_source_again(self):
        """With **Use the Result in the Scene** on, the host is handed the source as its own result: its textures
        read the file again."""
        asked = []
        self.slots.register_repoint(lambda old, new: asked.append((old, new)) or 2)
        self.slots.add_swap("#2F5430", "#D9701E")
        self.ui.chk_use.setChecked(True)
        self._overwrite()
        said = "Saved over tools_BaseColor.png; 2 texture(s) in the scene read it again."
        self.assertEqual(self._save(), (self.path, said))
        self.assertEqual(asked, [(self.path, self.path)])

    def test_a_write_that_fails_leaves_the_source_as_it_was(self):
        """A map is written whole or not at all: an encoder that dies part way (a full disk) must not leave the
        source cut short, which a write straight onto it does."""
        from unittest import mock

        def dies(image, handle, name):
            handle.write(b"\x89PNG")
            raise OSError("No space left on device")

        before = open(self.path, "rb").read()
        self.slots.add_swap("#2F5430", "#D9701E")
        self._overwrite()
        with mock.patch.dict(Image.SAVE, {"PNG": dies}):
            written, said = self._save()
        self.assertIsNone(written)
        self.assertEqual(open(self.path, "rb").read(), before)
        self.assertEqual(os.listdir(self.folder), ["tools_BaseColor.png"], "the part file is gone too")
        self.assertEqual(said, "Couldn't save tools_BaseColor.png: No space left on device")

    def test_the_view_is_set_to_take_dropped_files(self):
        """The drop test above hands the signal its paths; this holds the switch that lets a real drop reach it."""
        self.assertTrue(self.ui.image_view.acceptDrops())
        self.assertTrue(self.ui.image_view.viewport().acceptDrops())
        self.assertTrue(self.ui.image_view._file_drops)


if __name__ == "__main__":
    unittest.main()
