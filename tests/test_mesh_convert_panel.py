#!/usr/bin/python
# coding=utf-8
"""Tests for the standalone Mesh Converter panel (``mesh_convert``): its two tools, FBX to GLB and CAD to GLB,
each a page of the panel's toolbox, and the door a host's import row converts a CAD file through.

The engines are pythontk's and tested there (``MeshConvert.fbx_to_glb``, ``MeshConvert.cad_to_glb``); here the
real panel is built offscreen and the engine stood in, so what is held is the panel's own: which settings reach
the engine (a CAD file's detail is typed as a deviation and an angle; the named profiles are presets), what a
batch does with a file that fails, and when OpenCascade is offered for install. One real conversion runs where
OpenCascade is installed.
"""

import json
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import sys
import unittest
from unittest import mock

import pythontk as ptk

from uitk.testing import TestSandbox

TestSandbox.activate()


class _PanelCase(unittest.TestCase):
    """The panel, built once and shown offscreen; each test starts from the defaults."""

    @classmethod
    def setUpClass(cls):
        from qtpy.QtWidgets import QApplication

        from extapps.mesh_convert.launcher import MeshConvertUI

        cls.app = QApplication.instance() or QApplication(sys.argv)
        cls.ui = MeshConvertUI()
        cls.ui.show()
        for _ in range(10):
            cls.app.processEvents()
        cls.slots = cls.ui.slots

    @classmethod
    def tearDownClass(cls):
        cls.ui.deleteLater()
        cls.app.processEvents()

    def setUp(self):
        temp = ptk.TempArtifacts("mesh_convert_panel", policy="scoped")
        self.addCleanup(temp.cleanup)
        self.folder = temp.dir_path()
        standard = ptk.CadImport.PROFILES["standard"]
        self.ui.txt_cad_deviation.setText(f"{standard['chord']:g}")
        self.ui.txt_cad_angle.setText(f"{standard['angle']:g}")
        self.ui.cmb_cad_up.setCurrentIndex(0)
        self.ui.chk_cad_verify.setChecked(False)
        self.slots.install_package = None
        self.slots.source_dir = ""

    def _settle(self):
        for _ in range(8):
            self.app.processEvents()

    def _levels(self):
        """The detail levels the fields state: ``(name, chord, angle)`` each."""
        return [(p["name"], p["chord"], p["angle"]) for p in self.slots.cad_options()["profiles"]]

    def _file(self, name):
        path = os.path.join(self.folder, name)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("stand-in")
        return path

    def _engine(self, **kwargs):
        """Stand in the engine's ``cad_to_glb`` (default: it names a GLB beside the source)."""
        kwargs.setdefault("side_effect", lambda path, **_: os.path.splitext(path)[0] + ".glb")
        return mock.patch.object(self.slots.engine, "cad_to_glb", **kwargs)

    def _picks(self, *paths):
        return mock.patch.object(self.slots.sb, "file_dialog", return_value=list(paths))

    def _opencascade(self, ready=True):
        return mock.patch.object(self.slots, "ensure_opencascade", return_value=ready)


class TestTheTools(_PanelCase):
    def test_each_conversion_is_a_page_with_its_own_button(self):
        box = self.ui.toolbox
        self.assertEqual([box.itemText(index) for index in range(box.count())], ["FBX to GLB", "CAD to GLB"])
        self.assertEqual(self.ui.b000.text(), "Convert FBX Files")
        self.assertEqual(self.ui.b001.text(), "Convert CAD Files")
        self.assertIs(self.ui.b000.parentWidget(), self.ui.page_fbx)
        self.assertIs(self.ui.b001.parentWidget(), self.ui.page_cad)

    def test_the_card_tells_each_tool(self):
        titles = [title for title, _ in self.slots.HELP_SPEC["sections"]]
        self.assertEqual(titles, ["FBX to GLB", "CAD to GLB"])
        self.assertIn("CAD to GLB", self.ui.header.help_html())

    def test_a_host_opens_the_panel_on_a_page_by_name(self):
        self.addCleanup(self.slots.show_page, "fbx")
        self.slots.show_page("cad")
        self.assertIs(self.ui.toolbox.currentWidget(), self.ui.page_cad)
        self.slots.show_page("fbx")
        self.assertIs(self.ui.toolbox.currentWidget(), self.ui.page_fbx)

    def test_every_page_shows_whole_and_the_window_stands_at_it(self):
        """No page clipped behind a scrollbar, none padded to the other's height."""
        self.addCleanup(self.slots.show_page, "fbx")
        heights = {}
        for name, page in (("fbx", self.ui.page_fbx), ("cad", self.ui.page_cad)):
            with self.subTest(page=name):
                self.slots.show_page(name)
                self._settle()
                area = page.parentWidget().parentWidget()
                need = page.sizeHint().height()
                self.assertFalse(area.verticalScrollBar().isVisible())
                self.assertGreaterEqual(area.viewport().height(), need)
                self.assertLessEqual(area.viewport().height(), need + 2)
                heights[name] = self.ui.height()
        self.assertGreater(heights["cad"], heights["fbx"])  # the taller page: the window followed


class TestCadSettings(_PanelCase):
    def test_the_fields_open_on_the_standard_detail(self):
        standard = ptk.CadImport.PROFILES["standard"]
        self.assertEqual(self.ui.txt_cad_deviation.prefix, "Deviation mm:")
        self.assertEqual(self.ui.txt_cad_angle.prefix, "Angle:")
        self.assertEqual(
            self.slots.cad_options(),
            {
                "profiles": ptk.CadImport.levels(standard["chord"], standard["angle"]),
                "up_axis": "z",
                "verify": False,
            },
        )

    def test_the_designer_file_opens_the_fields_on_the_standard_detail(self):
        """``setUp`` writes the Standard values into both fields, so what the ``.ui`` holds for a first open is
        read from the file: its literals must stay the profile's."""
        import xml.etree.ElementTree as ET

        import extapps.mesh_convert

        standard = ptk.CadImport.PROFILES["standard"]
        ui = os.path.join(os.path.dirname(extapps.mesh_convert.__file__), "mesh_convert.ui")
        root = ET.parse(ui).getroot()
        for name, value in (("txt_cad_deviation", standard["chord"]), ("txt_cad_angle", standard["angle"])):
            widget = root.find(f".//widget[@name='{name}']")
            text = widget.find("./property[@name='text']/string").text
            self.assertEqual(text, f"{value:g}", name)

    def test_a_blank_field_takes_the_default_its_placeholder_shows(self):
        standard = ptk.CadImport.PROFILES["standard"]
        self.ui.txt_cad_deviation.setText("")
        self.ui.txt_cad_angle.setText("")
        self.assertEqual(self.ui.txt_cad_deviation.placeholderText(), f"{standard['chord']:g}")
        self.assertEqual(self.ui.txt_cad_angle.placeholderText(), f"{standard['angle']:g}")
        self.assertEqual(self._levels(), [("0-02mm", standard["chord"], standard["angle"])])

    def test_one_deviation_is_one_mesh_and_several_are_lod_levels(self):
        self.ui.txt_cad_deviation.setText("0.5")
        self.ui.txt_cad_angle.setText("12")
        self.assertEqual(self._levels(), [("0-5mm", 0.5, 12.0)])
        self.ui.txt_cad_deviation.setText("0.1, 0.005 mm")
        self.assertEqual(self._levels(), [("0-005mm", 0.005, 12.0), ("0-1mm", 0.1, 12.0)])
        self.ui.txt_cad_angle.setText("15, 3")  # one per deviation, in its order
        self.assertEqual(self._levels(), [("0-005mm", 0.005, 3.0), ("0-1mm", 0.1, 15.0)])

    def test_the_up_axis_lists_the_engines_axes(self):
        combo = self.ui.cmb_cad_up
        self.assertEqual(combo.count(), len(ptk.CadImport.UP_AXES))
        combo.setCurrentIndex(1)
        self.assertEqual(self.slots.cad_options()["up_axis"], ptk.CadImport.UP_AXES[1])

    def test_the_levels_and_the_refine_switch_reach_the_engine(self):
        self.ui.txt_cad_deviation.setText("0.005, 0.1")
        self.ui.chk_cad_verify.setChecked(True)
        step = self._file("product.step")
        with self._engine() as convert:
            glb = self.slots.cad_to_glb(step)
        self.assertEqual(glb, os.path.join(self.folder, "product.glb"))
        convert.assert_called_once_with(
            step, profiles=ptk.CadImport.levels([0.005, 0.1], 8.0), up_axis="z", verify=True
        )

    def test_what_a_field_does_not_take_is_refused_in_words(self):
        for deviation, angle, said in (
            ("fine", "8", "'fine' is not a number."),
            ("0", "8", "A deviation is in mm, above 0, not 0.0."),
            ("0.02, 0.1", "3, 8, 15", "Angles: one for every level, or one per deviation (2), not 3."),
            ("0.02", "95", "An angle is in degrees, above 0 and below 90, not 95.0."),
        ):
            with self.subTest(deviation=deviation, angle=angle):
                self.ui.txt_cad_deviation.setText(deviation)
                self.ui.txt_cad_angle.setText(angle)
                with self._engine() as convert, self.assertRaises(ValueError) as caught:
                    self.slots.cad_to_glb(self._file("product.step"))
                self.assertEqual(str(caught.exception), said)
                convert.assert_not_called()


class TestCadPresets(_PanelCase):
    """Hero, Standard and Realtime are presets of the two fields, not a list
    of switches: built in, read-only, beside the user's own."""

    def _builtin(self):
        folder = self.slots.BUILTIN_PRESET_DIR
        found = {}
        for name in sorted(os.listdir(folder)):
            with open(os.path.join(folder, name), encoding="utf-8") as handle:
                found[os.path.splitext(name)[0]] = json.load(handle)
        return found

    def test_the_builtin_presets_are_the_engines_named_profiles(self):
        presets = self._builtin()
        self.assertEqual(sorted(presets), sorted(name.title() for name in ptk.CadImport.PROFILES))
        for name, limits in ptk.CadImport.PROFILES.items():
            with self.subTest(preset=name):
                preset = presets[name.title()]
                self.assertEqual(float(preset["txt_cad_deviation"]), limits["chord"])
                self.assertEqual(float(preset["txt_cad_angle"]), limits["angle"])
                self.assertTrue(preset["_meta"]["description"])

    def test_the_header_menu_lists_them_and_one_fills_the_fields(self):
        presets = self.ui.header.menu.presets
        self.assertTrue(self.ui.header.menu.add_presets)
        for name in ("Hero", "Standard", "Realtime"):
            self.assertIn(name, presets.list())
        self.ui.cmb_cad_up.setCurrentIndex(1)  # a detail preset leaves the other settings be
        self.assertTrue(presets.load("Hero"))
        hero = ptk.CadImport.PROFILES["hero"]
        self.assertEqual(self._levels(), [("0-005mm", hero["chord"], hero["angle"])])
        self.assertEqual(self.ui.cmb_cad_up.currentIndex(), 1)

    def test_a_preset_of_ones_own_holds_the_whole_cad_page(self):
        presets = self.ui.header.menu.presets
        self.ui.txt_cad_deviation.setText("0.004, 0.25")
        self.ui.txt_cad_angle.setText("2, 20")
        self.ui.cmb_cad_up.setCurrentIndex(1)
        self.ui.chk_cad_verify.setChecked(True)
        self.assertTrue(presets.save("Panels"))
        self.addCleanup(presets.delete, "Panels")
        self.setUp()  # back to the defaults
        self.assertTrue(presets.load("Panels"))
        self.assertEqual(self._levels(), [("0-004mm", 0.004, 2.0), ("0-25mm", 0.25, 20.0)])
        self.assertEqual(self.slots.cad_options()["up_axis"], ptk.CadImport.UP_AXES[1])
        self.assertTrue(self.slots.cad_options()["verify"])


class TestCadButton(_PanelCase):
    def test_each_picked_file_converts_and_the_next_dialog_starts_there(self):
        first, second = self._file("a.step"), self._file("b.igs")
        with self._picks(first, second), self._opencascade(), self._engine() as convert:
            self.slots.b001(self.ui.b001)
        self.assertEqual([call.args[0] for call in convert.call_args_list], [first, second])
        self.assertEqual(os.path.normpath(self.slots.source_dir), os.path.normpath(self.folder))
        self.assertTrue(self.ui.b001.isEnabled())

    def test_the_dialog_offers_the_engines_formats(self):
        with self._picks() as dialog, self._opencascade(), self._engine() as convert:
            self.slots.b001(self.ui.b001)
        self.assertEqual(
            dialog.call_args.kwargs["file_types"], [f"*{ext}" for ext in ptk.CadImport.EXTENSIONS]
        )
        convert.assert_not_called()

    def test_a_file_that_fails_is_named_and_the_rest_convert(self):
        bad, good = self._file("bad.step"), self._file("good.step")

        def convert(path, **_):
            if path == bad:
                raise RuntimeError("no shape in the file")
            return os.path.splitext(path)[0] + ".glb"

        with self._picks(bad, good), self._opencascade(), self._engine(side_effect=convert) as engine:
            with self.assertLogs(self.slots.logger, level="ERROR") as logs:
                self.slots.b001(self.ui.b001)
        self.assertEqual(engine.call_count, 2)
        self.assertIn("bad.step", "\n".join(logs.output))
        self.assertIn("no shape in the file", "\n".join(logs.output))

    def test_a_field_that_holds_no_number_converts_nothing_and_says_why(self):
        self.ui.txt_cad_deviation.setText("fine")
        with self._picks(self._file("a.step")), self._opencascade() as offered, self._engine() as convert:
            with self.assertLogs(self.slots.logger, level="WARNING") as logs:
                self.slots.b001(self.ui.b001)
        convert.assert_not_called()
        offered.assert_not_called()  # said before any install is offered
        self.assertIn("CAD to GLB: 'fine' is not a number.", "\n".join(logs.output))

    def test_opencascade_declined_converts_nothing(self):
        with self._picks(self._file("a.step")), self._opencascade(False), self._engine() as convert:
            self.slots.b001(self.ui.b001)
        convert.assert_not_called()


class TestOpenCascadeOffer(_PanelCase):
    """OpenCascade is the one install the CAD tool needs: asked for on a click, never while the panel opens."""

    def _missing(self, installs=()):
        """OpenCascade not importable until something lands in *installs*."""
        from uitk import OptionalPackageManager

        return mock.patch.object(
            OptionalPackageManager, "available", side_effect=lambda *_: bool(installs)
        )

    def test_installed_asks_nothing(self):
        from uitk import OptionalPackageManager

        with mock.patch.object(OptionalPackageManager, "available", return_value=True):
            with mock.patch.object(self.slots.sb, "message_box") as prompt:
                self.assertTrue(self.slots.ensure_opencascade())
        prompt.assert_not_called()

    def test_missing_offers_the_cad_extras_requirement_by_the_tools_name(self):
        with self._missing(), mock.patch.object(self.slots.sb, "message_box", return_value="No") as prompt:
            self.assertFalse(self.slots.ensure_opencascade())
        question = prompt.call_args.args[0]
        self.assertIn("CAD to GLB", question)
        self.assertIn(ptk.CadImport.DISTRIBUTION, question)

    def test_a_host_installs_it_its_own_way(self):
        installed = []
        self.slots.install_package = installed.append
        with self._missing(installed), mock.patch.object(self.slots.sb, "message_box", return_value="Yes"):
            self.assertTrue(self.slots.ensure_opencascade())
        self.assertEqual(installed, [ptk.CadImport.requirement()])


class TestFbxButton(_PanelCase):
    def test_each_picked_fbx_converts_with_the_pages_switches(self):
        first, second = self._file("a.fbx"), self._file("b.fbx")
        self.ui.chk_draco.setChecked(True)
        self.addCleanup(self.ui.chk_draco.setChecked, False)
        self.ui.chk_check_materials.setChecked(False)
        self.addCleanup(self.ui.chk_check_materials.setChecked, True)
        with self._picks(first, second):
            with mock.patch.object(self.slots, "_ensure_binary_or_offer_download", return_value="fbx2gltf"):
                with mock.patch.object(
                    self.slots.engine, "fbx_to_glb", side_effect=lambda path, **_: path[:-3] + "glb"
                ) as convert:
                    self.slots.b000(self.ui.b000)
        self.assertEqual([call.args[0] for call in convert.call_args_list], [first, second])
        self.assertEqual(convert.call_args.kwargs["extra_args"], ["--draco"])
        self.assertFalse(convert.call_args.kwargs["strip_lights"])
        self.assertTrue(self.ui.b000.isEnabled())

    def test_a_file_that_exists_is_skipped_and_the_rest_convert(self):
        first, second = self._file("a.fbx"), self._file("b.fbx")

        def convert(path, **_):
            if path == first:
                raise FileExistsError(path)
            return path[:-3] + "glb"

        with self._picks(first, second):
            with mock.patch.object(self.slots, "_ensure_binary_or_offer_download", return_value="fbx2gltf"):
                with mock.patch.object(self.slots.engine, "fbx_to_glb", side_effect=convert) as engine:
                    with mock.patch.object(self.slots.engine, "check_glb_materials", return_value=[]):
                        with self.assertLogs(self.slots.logger, level="WARNING") as logs:
                            self.slots.b000(self.ui.b000)
        self.assertEqual(engine.call_count, 2)
        self.assertIn("Skipped", "\n".join(logs.output))


@unittest.skipUnless(ptk.CadImport.available(), "OpenCascade (pythontk[cad]) not installed")
class TestARealConversion(_PanelCase):
    def test_a_step_file_becomes_a_glb_in_its_own_folder(self):
        from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
        from OCP.STEPControl import STEPControl_StepModelType, STEPControl_Writer

        step = os.path.join(self.folder, "block.step")
        writer = STEPControl_Writer()
        writer.Transfer(BRepPrimAPI_MakeBox(10.0, 20.0, 30.0).Shape(), STEPControl_StepModelType.STEPControl_AsIs)
        writer.Write(step)

        with self._picks(step):
            self.slots.b001(self.ui.b001)
        glb = os.path.join(self.folder, "block_cad", "block_0-02mm.glb")
        self.assertTrue(os.path.isfile(glb), os.listdir(self.folder))
        with open(glb, "rb") as fh:
            self.assertEqual(fh.read(4), b"glTF")


if __name__ == "__main__":
    unittest.main()
