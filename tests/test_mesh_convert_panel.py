#!/usr/bin/python
# coding=utf-8
"""Tests for the standalone Mesh Converter panel (``mesh_convert``): From and To, listed from the engine's own
tables, each source's settings and presets, one Convert over the engine's route between them, and the door a
host's import row converts a CAD file through.

The engines are pythontk's and tested there (``MeshConvert.convert`` and its steps); here the real panel is built
offscreen and the steps stood in, so what is held is the panel's own: which settings reach the engine (a CAD file's
detail is typed as a deviation and an angle; the named profiles are presets), what a batch does with a file that
fails, and when a package is offered for install. Real conversions run where OpenCascade is installed.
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
        self._pick("fbx", "glb")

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

    def _pick(self, source, target=None):
        """From set to *source*, To to *target*."""
        self.slots.show_page(source)
        if target:
            self.ui.cmb_to.setCurrentIndex(self.ui.cmb_to.findData(target))

    def _step(self, method, **kwargs):
        """Stand in one of the engine's steps (default: it names its output beside its input). On the class:
        ``MeshConvert.convert`` reads the steps there."""
        extension = {"fbx_to_glb": ".glb", "cad_to_glb": ".glb", "usd_to_glb": ".glb", "gltf_to_fbx": ".fbx"}[method]
        kwargs.setdefault("side_effect", lambda path, **_: os.path.splitext(path)[0] + extension)
        return mock.patch.object(ptk.MeshConvert, method, **kwargs)

    def _engine(self, **kwargs):
        """Stand in the engine's ``cad_to_glb``."""
        return self._step("cad_to_glb", **kwargs)

    def _picks(self, *paths):
        return mock.patch.object(self.slots.sb, "file_dialog", return_value=list(paths))

    def _packages(self, ready=True):
        """Every package a route needs present (or declined)."""
        return mock.patch.object(self.slots, "ensure_package", return_value=ready)


class TestTheConversions(_PanelCase):
    def _showing(self):
        """Which source's settings are on screen."""
        return [name for name in ("fbx", "cad") if not getattr(self.ui, f"page_{name}").isHidden()]

    @staticmethod
    def _items(combo):
        return [(combo.itemText(index), combo.itemData(index)) for index in range(combo.count())]

    def test_from_and_to_list_the_engines_formats(self):
        engine = ptk.MeshConvert
        self.assertEqual(self.ui.cmb_from.current_text_prefix, "From:  ")
        self.assertEqual(self.ui.cmb_to.current_text_prefix, "To:  ")
        self.assertEqual(self._items(self.ui.cmb_from), [(engine.FORMATS[n].label, n) for n in engine.sources()])
        self.assertEqual(self._items(self.ui.cmb_to), [(engine.FORMATS[n].label, n) for n in engine.targets()])

    def test_to_offers_only_what_froms_files_become(self):
        to = self.ui.cmb_to
        for source in ptk.MeshConvert.sources():
            with self.subTest(source=source):
                self._pick(source)
                offered = [to.itemData(i) for i in range(to.count()) if to.model().item(i).isEnabled()]
                self.assertEqual(offered, list(ptk.MeshConvert.targets(source)))
                self.assertIn(to.currentData(), offered)

    def test_a_target_from_cannot_reach_becomes_one_it_can(self):
        self._pick("cad", "fbx")
        self._pick("usd")
        self.assertEqual(self.ui.cmb_to.currentData(), "fbx")  # USD reaches FBX: kept
        self._pick("fbx")
        self.assertEqual(self.ui.cmb_to.currentData(), "glb")

    def test_from_names_each_formats_extensions(self):
        from qtpy import QtCore

        combo = self.ui.cmb_from
        for name in ptk.MeshConvert.sources():
            extensions = ", ".join(ptk.MeshConvert.FORMATS[name].extensions)
            self.assertEqual(combo.itemData(combo.findData(name), QtCore.Qt.ToolTipRole), extensions)
            self.assertIn(extensions, combo.toolTip())

    def test_every_route_runs_from_one_tall_convert_button(self):
        row = self.ui.cmb_from.maximumHeight()
        button = self.ui.b000
        self.assertEqual(button.text(), "Convert")
        self.assertEqual((button.minimumHeight(), button.maximumHeight()), (2 * row, 2 * row))
        self.assertIs(button.parentWidget(), self.ui.central_widget)

    def test_picking_a_source_shows_only_its_settings_and_presets(self):
        row = self.ui.cmb_preset.option_box.container or self.ui.cmb_preset
        for source, showing in (("cad", ["cad"]), ("usd", []), ("glb", []), ("fbx", ["fbx"])):
            with self.subTest(source=source):
                self._pick(source)
                self.assertEqual(self._showing(), showing)
                self.assertEqual(not row.isHidden(), bool(showing))

    def test_convert_says_where_each_file_goes_and_what_it_installs(self):
        for source, target, said in (
            ("cad", "fbx", ["becomes FBX", "_cad", ptk.CadImport.DISTRIBUTION]),
            ("usd", "fbx", ["becomes FBX", "beside it", ptk.UsdLayers.DISTRIBUTION]),
            ("fbx", "glb", ["becomes GLB", "beside it", "FBX2glTF"]),
            ("glb", "fbx", ["becomes FBX", "beside it"]),
        ):
            with self.subTest(route=(source, target)):
                self._pick(source, target)
                tip = self.ui.b000.toolTip()
                for words in said:
                    self.assertIn(words, tip)

    def test_the_card_names_every_route(self):
        """The card's line of routes is the engine's: each group of sources that convert to the same formats."""
        engine = ptk.MeshConvert
        label = lambda name: engine.FORMATS[name].label  # noqa: E731
        groups = {}
        for source in engine.sources():
            groups.setdefault(engine.targets(source), []).append(source)
        routes = "; ".join(
            f"{' and '.join(f'<b>{label(s)}</b>' for s in sources)} to {' or '.join(label(t) for t in targets)}"
            for targets, sources in groups.items()
        )
        lines = dict(self.slots.HELP_SPEC["sections"])["From and To"]
        self.assertTrue(lines[0].endswith(f": {routes}."), lines[0])

    def test_the_card_tells_each_source(self):
        titles = [title for title, _ in self.slots.HELP_SPEC["sections"]]
        self.assertEqual(titles, ["From and To", "FBX", "CAD", "USD and GLB"])
        self.assertIn(ptk.CadImport.formats_label(), self.ui.header.help_html())

    def test_a_host_opens_the_panel_on_a_source_by_name(self):
        self.slots.show_page("cad")
        self.assertEqual((self.ui.cmb_from.currentData(), self._showing()), ("cad", ["cad"]))
        self.slots.show_page("fbx")
        self.assertEqual((self.ui.cmb_from.currentData(), self._showing()), ("fbx", ["fbx"]))
        with self.assertRaisesRegex(ValueError, "'obj'"):
            self.slots.show_page("obj")

    def test_the_window_stands_at_the_settings_shown(self):
        """Its fields whole, the window no taller than they need."""
        heights = {}
        for name in ("fbx", "cad"):
            with self.subTest(source=name):
                self.slots.show_page(name)
                self._settle()
                page = getattr(self.ui, f"page_{name}")
                self.assertGreaterEqual(page.height(), page.sizeHint().height())
                heights[name] = self.ui.height()
        self.assertGreater(heights["cad"], heights["fbx"])  # the taller set: the window followed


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


class TestPresets(_PanelCase):
    """Presets sit above Convert and are From's own: Hero, Standard and Realtime are CAD's, presets of its two
    fields, built in and read-only beside the user's own; FBX's are the user's alone."""

    def _builtin(self):
        folder = os.path.join(self.slots.BUILTIN_PRESET_DIR, "cad")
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

    def test_the_preset_row_sits_above_convert_not_in_the_header(self):
        self.assertFalse(getattr(self.ui.header.menu, "add_presets", False))
        layout = self.ui.central_widget.layout()
        row = self.ui.cmb_preset.option_box.container or self.ui.cmb_preset
        self.assertEqual(layout.indexOf(row) + 1, layout.indexOf(self.ui.b000))

    def test_each_source_lists_its_own_presets(self):
        presets = self.ui.presets
        self._pick("cad")
        self.assertEqual(presets.preset_dir.parts[-2:], ("mesh_convert", "cad"))
        for name in ("Hero", "Standard", "Realtime"):
            self.assertIn(name, presets.list())
        self._pick("fbx")
        self.assertEqual(presets.preset_dir.parts[-2:], ("mesh_convert", "fbx"))
        self.assertNotIn("Hero", presets.list())

    def test_a_cad_preset_fills_the_cad_fields_and_leaves_the_rest(self):
        presets = self.ui.presets
        self._pick("cad")
        self.ui.cmb_cad_up.setCurrentIndex(1)  # a detail preset leaves the other settings be
        self.assertTrue(presets.load("Hero"))
        hero = ptk.CadImport.PROFILES["hero"]
        self.assertEqual(self._levels(), [("0-005mm", hero["chord"], hero["angle"])])
        self.assertEqual(self.ui.cmb_cad_up.currentIndex(), 1)

    def test_a_builtin_preset_loads_without_a_warning(self):
        """A detail level sets Deviation and Angle on purpose (Up Axis is the file's, Refine a cost), so its load
        warns of no setting it leaves."""
        import logging

        presets = self.ui.presets
        self._pick("cad")
        warned = []

        class _Catcher(logging.Handler):
            def emit(self, record):
                warned.append(record.getMessage())

        catcher = _Catcher(level=logging.WARNING)
        presets.logger.addHandler(catcher)
        self.addCleanup(presets.logger.removeHandler, catcher)
        for name in ("Hero", "Standard", "Realtime"):
            self.assertTrue(presets.load(name))
        self.assertEqual(warned, [])

    def test_a_preset_of_ones_own_holds_the_whole_cad_page(self):
        presets = self.ui.presets
        self._pick("cad")
        self.ui.txt_cad_deviation.setText("0.004, 0.25")
        self.ui.txt_cad_angle.setText("2, 20")
        self.ui.cmb_cad_up.setCurrentIndex(1)
        self.ui.chk_cad_verify.setChecked(True)
        self.assertTrue(presets.save("Panels"))
        self.addCleanup(presets.delete, "Panels")
        self.setUp()  # back to the defaults
        self._pick("cad")
        self.assertTrue(presets.load("Panels"))
        self.assertEqual(self._levels(), [("0-004mm", 0.004, 2.0), ("0-25mm", 0.25, 20.0)])
        self.assertEqual(self.slots.cad_options()["up_axis"], ptk.CadImport.UP_AXES[1])
        self.assertTrue(self.slots.cad_options()["verify"])

    def test_an_fbx_preset_holds_the_fbx_switches_alone(self):
        presets = self.ui.presets
        self._pick("fbx")
        self.addCleanup(self.ui.chk_draco.setChecked, False)
        self.addCleanup(self.ui.chk_overwrite.setChecked, True)
        self.ui.chk_draco.setChecked(True)
        self.ui.chk_overwrite.setChecked(False)
        self.assertTrue(presets.save("Web"))
        self.addCleanup(presets.delete, "Web")
        self.ui.chk_draco.setChecked(False)
        self.ui.chk_overwrite.setChecked(True)
        self.ui.txt_cad_deviation.setText("0.3")
        self.assertTrue(presets.load("Web"))
        self.assertEqual((self.ui.chk_draco.isChecked(), self.ui.chk_overwrite.isChecked()), (True, False))
        self.assertEqual(self.ui.txt_cad_deviation.text(), "0.3")  # not FBX's: left be

    def test_presets_saved_before_go_to_the_cad_folder_once(self):
        presets = self.ui.presets
        root = presets.get_presets_root() / self.slots.PRESET_DIR
        marker = root / self.slots.CARRIED_MARKER
        if marker.exists():
            marker.unlink()
        with open(root / "Old.json", "w", encoding="utf-8") as fh:
            json.dump({"txt_cad_deviation": "0.5"}, fh)
        self.addCleanup(lambda: (root / "Old.json").unlink(missing_ok=True))
        carried = root / "cad" / "Old.json"
        self.addCleanup(lambda: carried.unlink(missing_ok=True))
        self.slots._carry_presets_by_source(presets)
        self.assertTrue(carried.is_file())
        self.assertTrue(marker.is_file())
        carried.unlink()  # one the person deletes stays deleted
        self.slots._carry_presets_by_source(presets)
        self.assertFalse(carried.exists())


class TestConvertCad(_PanelCase):
    def setUp(self):
        super().setUp()
        self._pick("cad", "glb")

    def test_each_picked_file_converts_and_the_next_dialog_starts_there(self):
        first, second = self._file("a.step"), self._file("b.igs")
        with self._picks(first, second), self._packages(), self._engine() as convert:
            self.slots.b000(self.ui.b000)
        self.assertEqual([call.args[0] for call in convert.call_args_list], [first, second])
        self.assertEqual(os.path.normpath(self.slots.source_dir), os.path.normpath(self.folder))
        self.assertTrue(self.ui.b000.isEnabled())

    def test_the_dialog_offers_the_engines_formats(self):
        with self._picks() as dialog, self._packages(), self._engine() as convert:
            self.slots.b000(self.ui.b000)
        self.assertEqual(
            dialog.call_args.kwargs["file_types"], [f"*{ext}" for ext in ptk.MeshConvert.FORMATS["cad"].extensions]
        )
        convert.assert_not_called()

    def test_a_file_that_fails_is_named_and_the_rest_convert(self):
        bad, good = self._file("bad.step"), self._file("good.step")

        def convert(path, **_):
            if path == bad:
                raise RuntimeError("no shape in the file")
            return os.path.splitext(path)[0] + ".glb"

        with self._picks(bad, good), self._packages(), self._engine(side_effect=convert) as engine:
            with self.assertLogs(self.slots.logger, level="ERROR") as logs:
                self.slots.b000(self.ui.b000)
        self.assertEqual(engine.call_count, 2)
        self.assertIn("bad.step", "\n".join(logs.output))
        self.assertIn("no shape in the file", "\n".join(logs.output))

    def test_a_field_that_holds_no_number_converts_nothing_and_says_why(self):
        self.ui.txt_cad_deviation.setText("fine")
        with self._picks(self._file("a.step")), self._packages() as offered, self._engine() as convert:
            with self.assertLogs(self.slots.logger, level="WARNING") as logs:
                self.slots.b000(self.ui.b000)
        convert.assert_not_called()
        offered.assert_not_called()  # said before any install is offered
        self.assertIn("CAD to GLB: 'fine' is not a number.", "\n".join(logs.output))

    def test_opencascade_declined_converts_nothing(self):
        with self._picks(self._file("a.step")), self._packages(False) as offered, self._engine() as convert:
            self.slots.b000(self.ui.b000)
        convert.assert_not_called()
        offered.assert_called_once_with(ptk.CadImport, "CAD to GLB")

    def test_cad_to_fbx_runs_the_engines_route_with_the_cad_settings(self):
        self._pick("cad", "fbx")
        self.ui.txt_cad_deviation.setText("0.005, 0.1")
        step = self._file("pump.step")
        with self._picks(step), self._packages() as offered, self._engine() as cad, self._step("gltf_to_fbx") as fbx:
            self.slots.b000(self.ui.b000)
        cad.assert_called_once_with(step, profiles=ptk.CadImport.levels([0.005, 0.1], 8.0), up_axis="z", verify=False)
        fbx.assert_called_once_with(os.path.splitext(step)[0] + ".glb", overwrite=True)
        offered.assert_called_once_with(ptk.CadImport, "CAD to FBX")


class TestConvertUsdAndGlb(_PanelCase):
    def test_usd_offers_usd_by_the_routes_name(self):
        self._pick("usd", "fbx")
        stage = self._file("room.usda")
        with self._picks(stage), self._packages() as offered:
            with self._step("usd_to_glb") as glb, self._step("gltf_to_fbx") as fbx:
                self.slots.b000(self.ui.b000)
        offered.assert_called_once_with(ptk.UsdLayers, "USD to FBX")
        self.assertTrue(ptk.TempArtifacts.contains(glb.call_args.kwargs["dst"]))  # between two steps: scratch
        self.assertEqual(fbx.call_args.kwargs["dst"], os.path.join(self.folder, "room.fbx"))

    def test_a_glb_converts_to_an_fbx_beside_it(self):
        self._pick("glb", "fbx")
        glb = self._file("crate.glb")
        with self._picks(glb), self._packages() as offered, self._step("gltf_to_fbx") as fbx:
            self.slots.b000(self.ui.b000)
        fbx.assert_called_once_with(glb, overwrite=True)
        offered.assert_not_called()  # nothing to install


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
        with self._missing(), mock.patch.object(self.slots.sb, "message_box", return_value="Not Now") as prompt:
            self.assertFalse(self.slots.ensure_opencascade())
        question = prompt.call_args.args[0]
        self.assertIn("CAD to GLB", question)
        self.assertIn(ptk.CadImport.DISTRIBUTION, question)

    def test_a_host_installs_it_its_own_way(self):
        installed = []
        self.slots.install_package = installed.append
        with self._missing(installed), mock.patch.object(self.slots.sb, "message_box", return_value="Install"):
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
                with self._step("fbx_to_glb") as convert:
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
                with self._step("fbx_to_glb", side_effect=convert) as engine:
                    with mock.patch.object(self.slots.engine, "check_glb_materials", return_value=[]):
                        with self.assertLogs(self.slots.logger, level="WARNING") as logs:
                            self.slots.b000(self.ui.b000)
        self.assertEqual(engine.call_count, 2)
        self.assertIn("Skipped", "\n".join(logs.output))

    def test_a_missing_fbx2gltf_is_offered(self):
        offer = self.slots._ensure_binary_or_offer_download
        answers = {"Download": "C:/tools/FBX2glTF.exe", "Not Now": None}

        def resolve(required=True, auto_install=False, prompt=True):
            if not auto_install:
                return None
            if not prompt("FBX2glTF is not installed. Download?"):
                raise FileNotFoundError("declined")
            return "C:/tools/FBX2glTF.exe"

        for answer, found in answers.items():
            with (
                self.subTest(answer=answer),
                mock.patch.object(self.slots.engine, "resolve_binary", side_effect=resolve),
                mock.patch.object(self.slots.sb, "message_box", return_value=answer) as asked,
            ):
                self.assertEqual(offer(), found)
                self.assertEqual(asked.call_args_list[0].args[1:], ("Download", "Not Now"))

    def test_material_issues_are_listed_under_their_file(self):
        findings = [{"material": "M<1>", "alpha_mode": "BLEND", "image": "a.png"}]
        with mock.patch.object(self.slots.sb, "text_view_dialog") as shown:
            self.slots._show_material_findings_dialog([("C:/x/a.glb", findings), ("C:/x/b.glb", findings)])
        text = shown.call_args.args[0]
        self.assertIn("2 material issue(s)", text)
        self.assertLess(text.index("a.glb"), text.index("M&lt;1&gt;"))
        self.assertLess(text.index("M&lt;1&gt;"), text.index("b.glb"))


@unittest.skipUnless(ptk.CadImport.available(), "OpenCascade (pythontk[cad]) not installed")
class TestARealConversion(_PanelCase):
    def _block(self):
        from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
        from OCP.STEPControl import STEPControl_StepModelType, STEPControl_Writer

        step = os.path.join(self.folder, "block.step")
        writer = STEPControl_Writer()
        writer.Transfer(BRepPrimAPI_MakeBox(10.0, 20.0, 30.0).Shape(), STEPControl_StepModelType.STEPControl_AsIs)
        writer.Write(step)
        return step

    def test_a_step_file_becomes_a_glb_in_its_own_folder(self):
        self._pick("cad", "glb")
        with self._picks(self._block()):
            self.slots.b000(self.ui.b000)
        glb = os.path.join(self.folder, "block_cad", "block_0-02mm.glb")
        self.assertTrue(os.path.isfile(glb), os.listdir(self.folder))
        with open(glb, "rb") as fh:
            self.assertEqual(fh.read(4), b"glTF")

    def test_a_step_file_becomes_an_fbx_in_its_own_folder(self):
        self._pick("cad", "fbx")
        with self._picks(self._block()):
            self.slots.b000(self.ui.b000)
        fbx = os.path.join(self.folder, "block_cad", "block_0-02mm.fbx")
        self.assertTrue(os.path.isfile(fbx), os.listdir(os.path.join(self.folder, "block_cad")))
        with open(fbx, "rb") as fh:
            self.assertEqual(fh.read(18), b"Kaydara FBX Binary")


if __name__ == "__main__":
    unittest.main()
