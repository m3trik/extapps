# !/usr/bin/python
# coding=utf-8
"""Tests for the standalone Look Match panel, driven as a person drives it.

A small real session (two light layers and an emission layer, a reference
rendered from a known mix, two regions) opened in the real panel: edits are
typed, dragged and rolled into the mix table, regions are picked, proposals
accepted, and what each gesture did is read back from the mix and the view.
"""

import importlib.util
import json
import os
import shutil
import sys
import time
import unittest
from unittest import mock

from uitk.testing import TestSandbox

TestSandbox.activate()  # before the first QSettings: never the developer's panel state

import numpy as np
import pythontk as ptk
from PIL import Image
from qtpy import QtCore, QtGui, QtWidgets

H, W = 24, 32


def _ensure_app():
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication(sys.argv)


def _wait(predicate, seconds=20.0):
    """Process events until *predicate* holds (a background task's callback)."""
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        if predicate():
            return True
        time.sleep(0.02)
    return False


def _session(folder: str, worker: bool = False, reference: str = "reference.png") -> str:
    """A session: key (lights the left), fill (flat), glow (emission); the
    reference is the mix key 1.0 + fill 0.5; the session opens at key 0.4."""
    reference = os.path.join(folder, reference)
    xx = np.mgrid[0:H, 0:W][1] / W
    store = ptk.LightLayers(os.path.join(folder, "layers"))
    key = np.repeat(np.exp(-((xx - 0.25) ** 2) / 0.02)[..., None], 3, 2).astype(np.float32)
    store.add(
        "key",
        key,
        spec={"lights": [{"name": "L_KEY", "type": "spot", "pos": [0, 200, 100], "aim": [0, 90, 200], "cone": 40}]},
    )
    store.add(
        "fill",
        np.full((H, W, 3), 0.2, np.float32),
        spec={"lights": [{"name": "L_FILL", "type": "area", "pos": [0, 300, 0], "rot": [-90, 0, 0]}]},
    )
    store.add(
        "glow",
        np.full((H, W, 3), 0.05, np.float32),
        kind="emission",
        target={"node": "MAT_PANELS", "attr": "emissive_intensity", "scale": 3.14},
    )
    truth = ptk.LightMix({"key": {"weight": 1.0}, "fill": {"weight": 0.5}})
    frame = ptk.LightPredictor(store).frame(truth)
    if ptk.ImgUtils.holds_light(reference):
        ptk.ImgUtils.cv2_write(reference, ptk.ImgUtils.srgb_to_linear(frame)[..., ::-1])
    else:
        Image.fromarray((frame * 255 + 0.5).astype(np.uint8)).save(reference)
    ptk.LookTarget(
        reference,
        [
            ptk.LookRegion("left", "area", {"rect": [0.05, 0.2, 0.45, 0.8]}, measures=["mean"]),
            ptk.LookRegion("right", "area", {"rect": [0.6, 0.2, 0.95, 0.8]}, measures=["mean"]),
        ],
    ).save(os.path.join(folder, "target.json"))
    os.makedirs(os.path.join(folder, "mixes"))
    truth.with_weights({"key": 0.4}).save(os.path.join(folder, "mixes", "start.json"))
    data = {
        "version": 1,
        "layers": "layers",
        "target": "target.json",
        "mix": "mixes/start.json",
        "size": [W, H],
        "template": "room.glb",
    }
    if worker:  # a bake worker on a scene; key from its last save, fill from an older one
        scene = os.path.join(folder, "room.ma")
        with open(scene, "w", encoding="utf-8") as f:
            f.write("//Maya ASCII")
        now = ptk.LightLayerScene.of(scene)
        for name, record in (("key", now), ("fill", dict(now, mtime=now["mtime"] - 60))):
            info = store.info(name)
            store.add(name, store.load(name), spec=info["spec"], replace=True, scene=record, settings={"resolution": 256})
        data["loop"] = {"queue": "queue", "worker": {"module": "mayatk.light_utils.light_layer_baker", "scene": "room.ma"}}
    path = os.path.join(folder, "session.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f)
    return path


class _PanelCase(unittest.TestCase):
    #: The session names a bake worker (Update layers).
    WORKER = False
    REFERENCE = "reference.png"

    @classmethod
    def setUpClass(cls):
        cls.app = _ensure_app()

    def setUp(self):
        from extapps.look_match.launcher import LookMatchUI

        self.temp = ptk.TempArtifacts("test_look_match_panel", policy="scoped")
        self.addCleanup(self.temp.cleanup, force=True)
        self.folder = str(self.temp.dir_path())
        self.path = _session(self.folder, self.WORKER, self.REFERENCE)
        self.ui = LookMatchUI()
        self.ui.resize(1100, 600)
        self.ui.show()
        self.addCleanup(self.ui.close)
        self.slots = self.ui.slots
        QtWidgets.QApplication.processEvents()
        self.assertTrue(self.slots.open_session(self.path))
        self.assertTrue(_wait(lambda: self.slots.session == self.path), "the session never loaded")

    # ------------------------------------------------------------------ helpers
    def settle(self, seconds=20.0):
        """Wait as a person does: until the view has caught up with the mix
        (no refresh pending, no analysis running)."""
        slots = self.slots
        self.assertTrue(
            _wait(
                lambda: not slots._refresh_timer.isActive()
                and not slots._quick_timer.isActive()
                and not {"analyse", "difference", "difference at once"} & set(slots._tasks)
                and not slots._stale,
                seconds,
            ),
            "the view never caught up",
        )

    def answer(self, **answers):
        """Answer the panel's dialogs: ``answer(confirm=True)``,
        ``answer(input_dialog="a name")``. Yields the doubles by name."""
        return mock.patch.multiple(
            self.slots.sb, **{name: mock.Mock(return_value=value) for name, value in answers.items()}
        )

    def row(self, name):
        return self.slots._rows[name]

    def cell(self, name, column):
        return self.slots.ui.tbl_mix.item(self.row(name), column)

    def weight(self, name):
        return self.slots.match.mix.weight(name)

    def mouse(self, kind, pos, button, buttons):
        viewport = self.slots.ui.tbl_mix.viewport()
        local = QtCore.QPointF(pos)
        QtWidgets.QApplication.sendEvent(
            viewport,
            QtGui.QMouseEvent(
                kind, local, QtCore.QPointF(viewport.mapToGlobal(local.toPoint())), button, buttons, QtCore.Qt.NoModifier
            ),
        )

    def weight_cell_centre(self, name):
        table = self.slots.ui.tbl_mix
        table.scrollToItem(self.cell(name, self.slots.WEIGHT))
        return QtCore.QPointF(table.visualItemRect(self.cell(name, self.slots.WEIGHT)).center())

    def pick_region(self, name):
        table = self.slots.ui.tbl_regions
        for i in range(table.rowCount()):
            if table.item(i, 1).text() == name:
                table.selectRow(i)
                return
        self.fail(f"no region {name}")


class TestStatusColorsReadThePalette(unittest.TestCase):
    """Within / outside / unmeasured are the shared status tiers."""

    def test_status_colors_are_palette_tiers(self):
        from extapps.look_match.slots import LookMatchSlots

        status = ptk.Palette.status()
        self.assertEqual(
            LookMatchSlots.STATUS_COLORS,
            {
                True: str(status["success"][0]),
                False: str(status["warn"][0]),
                None: str(status["locked"][0]),
            },
        )


class TestOpening(_PanelCase):
    def test_a_session_shows_its_mix_regions_and_comparison(self):
        rows = self.slots._rows
        self.assertEqual(set(rows), {"key", "fill"})  # the mix's layers (glow is off it)
        self.assertEqual(self.ui.tbl_regions.rowCount(), 2)
        self.assertIn("of 2 regions within tolerance", self.ui.lbl_headline.text())
        self.assertEqual(self.ui.cmp_view.view_a.image_size(), (W, H))
        self.ui.chk_all.setChecked(True)  # every layer in the store
        self.assertIn("glow", self.slots._rows)

    def test_a_later_open_wins_over_one_still_loading(self):
        other_folder = os.path.join(self.folder, "other")
        os.makedirs(other_folder)
        other = _session(other_folder)
        self.assertTrue(self.slots.open_session(other))
        self.assertTrue(self.slots.open_session(self.path))  # asked for while the other loads
        self.assertTrue(_wait(lambda: self.slots._opening is None))
        _wait(lambda: False, 0.5)  # any late callback has had its chance
        self.assertEqual(self.slots.session, self.path)

    def test_what_a_session_was_asked_stays_with_it(self):
        """A region's owners asked of one session never land in the next, even
        when the next has a region of that name."""
        import threading

        release = threading.Event()
        real = ptk.LookMatch.owners

        def slow(match, region, *args, **kwargs):
            release.wait(10)
            return real(match, region, *args, **kwargs)

        with mock.patch.object(ptk.LookMatch, "owners", slow):
            self.pick_region("left")
            other_folder = os.path.join(self.folder, "other")
            os.makedirs(other_folder)
            other = _session(other_folder)
            self.slots.open_session(other)
            self.assertTrue(_wait(lambda: self.slots.session == other))
            release.set()
            _wait(lambda: "owners" not in self.slots._tasks, 10)
        self.assertNotIn("left", self.slots._owners)

    def test_a_session_switch_never_waits_on_the_old_viewer(self):
        process = mock.Mock()
        process.wait.side_effect = lambda timeout=None: time.sleep(1.0)
        asked = []
        self.slots.service = (process, "http://127.0.0.1:5997/")
        with mock.patch.object(ptk.LookCapture, "client", return_value=mock.Mock(invoke=lambda op, **kw: asked.append(op))):
            started = time.time()
            self.slots.stop_service(wait=False)
            self.assertLess(time.time() - started, 0.5)
            self.assertIsNone(self.slots.service)
            self.assertTrue(_wait(lambda: asked == ["stop"], 5))

    def test_a_file_that_is_not_a_session_is_refused_with_why(self):
        bad = os.path.join(self.folder, "notes.json")
        with open(bad, "w", encoding="utf-8") as f:
            json.dump({"hello": 1}, f)
        self.assertFalse(self.slots.open_session(bad))
        self.assertEqual(self.slots.session, self.path)  # the open session stays


class TestEditingTheMix(_PanelCase):
    def test_a_typed_weight_changes_the_mix_and_undo_puts_it_back(self):
        left_before = self.slots.preview[12, 6].mean()
        self.cell("key", self.slots.WEIGHT).setData(QtCore.Qt.EditRole, 1.0)
        self.assertEqual(self.weight("key"), 1.0)
        self.settle()
        self.assertGreater(self.slots.preview[12, 6].mean(), left_before)
        self.ui.b_undo.click()
        self.assertAlmostEqual(self.weight("key"), 0.4)
        self.ui.b_redo.click()
        self.assertEqual(self.weight("key"), 1.0)

    def test_a_middle_drag_scrubs_a_weight_as_one_undo_step(self):
        start = self.weight("key")
        steps = self.slots.undo.count()
        point = self.weight_cell_centre("key")
        drag = QtCore.QPointF(self.slots.SCRUB_DOUBLING_PX, 0)
        self.mouse(QtCore.QEvent.MouseButtonPress, point, QtCore.Qt.MiddleButton, QtCore.Qt.MiddleButton)
        self.mouse(QtCore.QEvent.MouseMove, point + drag / 2, QtCore.Qt.NoButton, QtCore.Qt.MiddleButton)
        self.mouse(QtCore.QEvent.MouseMove, point + drag, QtCore.Qt.NoButton, QtCore.Qt.MiddleButton)
        self.mouse(QtCore.QEvent.MouseButtonRelease, point + drag, QtCore.Qt.MiddleButton, QtCore.Qt.NoButton)
        self.assertAlmostEqual(self.weight("key"), start * 2.0, places=6)
        self.assertEqual(self.slots.undo.count(), steps + 1)
        self.slots.undo.undo()
        self.assertAlmostEqual(self.weight("key"), start)

    def test_a_drag_moves_the_picture_now_and_the_scores_when_it_pauses(self):
        score = self.slots.score
        point = self.weight_cell_centre("key")
        self.mouse(QtCore.QEvent.MouseButtonPress, point, QtCore.Qt.MiddleButton, QtCore.Qt.MiddleButton)
        self.mouse(QtCore.QEvent.MouseMove, point + QtCore.QPointF(60, 0), QtCore.Qt.NoButton, QtCore.Qt.MiddleButton)
        _wait(lambda: False, 0.05)  # the quick tier runs on the next turn of the loop
        self.assertEqual(self.slots.preview.shape[:2], (H, W))  # half size, shown at full
        self.assertIs(self.slots.score, score)  # not scored mid-gesture
        self.mouse(QtCore.QEvent.MouseButtonRelease, point + QtCore.QPointF(60, 0), QtCore.Qt.MiddleButton, QtCore.Qt.NoButton)
        self.assertTrue(_wait(lambda: self.slots.score is not score, 3))

    def test_wheel_notches_roll_a_weight_and_undo_as_one(self):
        start = self.weight("key")
        point = self.weight_cell_centre("key")
        viewport = self.slots.ui.tbl_mix.viewport()
        for _ in range(3):
            QtWidgets.QApplication.sendEvent(
                viewport,
                QtGui.QWheelEvent(
                    point,
                    QtCore.QPointF(viewport.mapToGlobal(point.toPoint())),
                    QtCore.QPoint(),
                    QtCore.QPoint(0, 120),
                    QtCore.Qt.NoButton,
                    QtCore.Qt.NoModifier,
                    QtCore.Qt.NoScrollPhase,
                    False,
                ),
            )
        self.assertAlmostEqual(self.weight("key"), start * self.slots.WHEEL_STEP**3, places=6)
        self.slots.undo.undo()
        self.assertAlmostEqual(self.weight("key"), start)

    def test_a_colour_temperature_undone_to_none_shows_none(self):
        cell = self.cell("key", self.slots.KELVIN)
        self.assertEqual(cell.text(), "—")  # white: no temperature yet
        cell.setData(QtCore.Qt.EditRole, 3200.0)
        self.assertEqual(self.slots.match.mix.kelvin("key"), 3200.0)
        self.slots.undo.undo()
        self.assertIsNone(self.slots.match.mix.kelvin("key"))
        delegate = self.ui.tbl_mix.itemDelegateForColumn(self.slots.KELVIN)
        self.assertIsNone(delegate.value_of(self.ui.tbl_mix.indexFromItem(cell)))  # no number, no bar
        self.assertEqual(cell.text(), "—")

    def test_the_picture_follows_an_edit_made_while_the_scores_are_still_working(self):
        import threading

        release = threading.Event()
        real = type(self.slots)._analyse

        def slow(*args):
            release.wait(10)
            return real(*args)

        with mock.patch.object(type(self.slots), "_analyse", staticmethod(slow)):
            self.cell("key", self.slots.WEIGHT).setData(QtCore.Qt.EditRole, 0.8)
            self.assertTrue(_wait(lambda: "analyse" in self.slots._tasks, 3))
            before = self.slots.preview[12, 6].copy()
            self.cell("key", self.slots.WEIGHT).setData(QtCore.Qt.EditRole, 1.2)  # while scoring
            _wait(lambda: self.slots.preview[12, 6].mean() > before.mean(), 5)  # the scores are held for 10
            self.assertGreater(self.slots.preview[12, 6].mean(), before.mean())
            release.set()
            self.settle()
        self.assertAlmostEqual(self.weight("key"), 1.2)
        expected = self.slots.match.predict(self.slots._effective_mix(), (W, H))
        np.testing.assert_allclose(self.slots.preview, expected, atol=1e-6)  # the mix as it is

    def test_solo_and_mute_change_the_view_not_the_mix(self):
        before = self.slots.preview[12, 6].mean()
        self.cell("key", self.slots.MUTE).setCheckState(QtCore.Qt.Checked)
        self.settle()
        self.assertLess(self.slots.preview[12, 6].mean(), before)
        self.assertAlmostEqual(self.weight("key"), 0.4)  # the mix is unchanged
        self.cell("key", self.slots.MUTE).setCheckState(QtCore.Qt.Unchecked)
        self.cell("fill", self.slots.SOLO).setCheckState(QtCore.Qt.Checked)
        self.settle()
        np.testing.assert_allclose(self.slots.preview[12, 6], self.slots.preview[12, 28], atol=0.02)


class TestRegionsAndProposals(_PanelCase):
    def test_a_picked_region_shows_who_lights_it_and_solve_proposes(self):
        self.pick_region("left")
        self.assertEqual(self.slots.region, "left")
        self.settle()
        self.assertIsNotNone(self.slots._detail)  # its close-up
        share = self.cell("key", self.slots.SHARE).data(QtCore.Qt.EditRole)
        self.assertGreater(share, 0.4)  # the key owns the left
        self.assertTrue(_wait(lambda: "left" in self.slots._owners))
        self.assertEqual(self.ui.cmb_solve.itemText(0), "key")  # the owner first
        self.ui.cmb_solve.setCurrentText("key")
        self.ui.b_solve.click()
        self.assertTrue(_wait(lambda: self.slots.proposal is not None))
        self.assertTrue(self.ui.frm_proposal.isVisible())
        proposed = self.slots.proposal.weight("key")
        self.assertAlmostEqual(proposed, 1.0, delta=0.15)  # the reference's own
        self.assertAlmostEqual(self.weight("key"), 0.4)  # nothing changes until accepted
        ghost = self.cell("key", self.slots.WEIGHT).data(self.slots.GHOST_ROLE)
        self.assertAlmostEqual(ghost, proposed)
        self.ui.b_accept.click()
        self.assertAlmostEqual(self.weight("key"), proposed)
        self.assertFalse(self.ui.frm_proposal.isVisible())
        self.slots.undo.undo()
        self.assertAlmostEqual(self.weight("key"), 0.4)

    def test_a_solve_that_fails_says_why(self):
        """Only a region the layer cannot reach (ValueError) was caught: any
        other failure left the footer on "Solving..." for good."""
        self.pick_region("left")
        self.ui.cmb_solve.setCurrentIndex(self.ui.cmb_solve.findText("key"))
        with mock.patch.object(ptk.LookMatch, "solve", side_effect=RuntimeError("the predictor broke")):
            self.ui.b_solve.click()
            self.assertTrue(_wait(lambda: "solve" not in self.slots._tasks, 10))
        self.assertIn("the predictor broke", self.ui.footer.statusText())
        self.assertIsNone(self.slots.proposal)

    def test_an_edit_discards_a_proposal(self):
        self.pick_region("left")
        self.ui.cmb_solve.setCurrentIndex(self.ui.cmb_solve.findText("key"))
        self.ui.b_solve.click()
        self.assertTrue(_wait(lambda: self.slots.proposal is not None))
        self.assertTrue(self.ui.frm_proposal.isVisible())
        self.cell("fill", self.slots.WEIGHT).setData(QtCore.Qt.EditRole, 0.6)
        self.assertIsNone(self.slots.proposal)
        self.assertFalse(self.ui.frm_proposal.isVisible())

    def test_fit_moves_only_the_ticked_layers(self):
        self.ui.b_fit.click()  # nothing ticked: it says so
        self.assertIsNone(self.slots.proposal)
        self.cell("key", self.slots.FREE).setCheckState(QtCore.Qt.Checked)
        menu = self.ui.b_fit.option_box.menu
        menu.chk_fit_selected.setChecked(False)
        menu.spn_fit_tolerance.setValue(0.0)  # no "good enough": all the way
        menu.spn_fit_regularize.setValue(0.0)  # and no pull back
        self.ui.b_fit.click()
        self.assertTrue(_wait(lambda: self.slots.proposal is not None, 60))
        self.assertAlmostEqual(self.slots.proposal.weight("fill"), 0.5)
        self.assertAlmostEqual(self.slots.proposal.weight("key"), 1.0, delta=0.1)

    def caption(self):
        return self.ui.cmp_view._caption_a.text()

    def shown(self):
        """The picture shown as A, as an array."""
        image = self.ui.cmp_view._images[0].toImage().convertToFormat(QtGui.QImage.Format_RGB888)
        rows = np.frombuffer(image.constBits(), np.uint8, image.sizeInBytes()).reshape(image.height(), -1)
        return rows[:, : image.width() * 3].reshape(image.height(), image.width(), 3).astype(int)

    def show_difference(self, a="preview", b="reference"):
        for mode in ("Split", "Difference"):  # the panel opens in the mode it was left in
            self.ui.cmb_mode.setCurrentIndex(self.ui.cmb_mode.findText(mode))
        for combo, key in ((self.ui.cmb_a, a), (self.ui.cmb_b, b)):
            combo.setCurrentIndex(combo.findData(key))
        self.settle()

    def test_difference_mode_shows_one_picture(self):
        view = self.ui.cmp_view.view_a
        view.scale(4, 4)
        view._fitting = False  # framed by the user, on some place
        view.centerOn(8, 6)
        framed = view.view_state()
        self.show_difference()
        self.assertEqual(self.ui.cmp_view.mode(), "a")
        self.assertEqual(view.view_state(), framed)  # still on that place
        self.assertTrue(self.caption().startswith("Preview against Reference: "), self.caption())
        self.assertIn("% of the picture", self.caption())  # how much of it, not only that it differs
        self.assertIn("image.differs", self.ui.cmp_view.toolTip())  # and where, in the report's words
        shown = self.shown()
        self.assertEqual(shown.shape[:2], (H, W))  # what the regions are drawn over
        blue, red = shown[..., 2] - shown[..., 0], shown[..., 0] - shown[..., 2]
        self.assertGreater(blue[:, : W // 2].max(), 150)  # the key is weaker than the reference's: darker
        self.assertLess(red.max(), 50)

    def test_the_difference_follows_the_mix_and_says_when_there_is_none(self):
        self.show_difference()
        before = self.caption()
        self.cell("key", self.slots.WEIGHT).setData(QtCore.Qt.EditRole, 1.0)  # the reference's own mix
        self.settle()
        self.assertNotEqual(self.caption(), before)
        self.assertEqual(self.caption(), "Preview against Reference: the same picture")
        self.assertLess(np.ptp(self.shown(), axis=2).max(), 3)  # gray all over
        self.cell("key", self.slots.WEIGHT).setData(QtCore.Qt.EditRole, 3.0)
        self.settle()
        shown = self.shown()
        self.assertGreater((shown[..., 0] - shown[..., 2]).max(), 150)  # stronger: lighter
        self.assertEqual(self.ui.cmp_view.mode(), "a")

    def test_the_one_reason_for_all_of_it_is_what_the_line_says(self):
        frame = self.slots.reference
        warmer = np.clip(frame * np.float32([1, 0.93, 0.8]), 0, 1)
        for changed, says in ((frame * np.float32(0.9), " times as bright"), (warmer, "all of it is tinted"), (frame[:, ::-1], "left to right")):
            picture, said, details = self.slots._differs(changed, frame, (W, H), True)
            self.assertTrue(said.endswith(says), said)
            self.assertEqual(picture.shape, (H, W, 3))
            self.assertIn("1 fault", details)

    def test_the_line_and_its_tooltip_agree_while_a_slider_moves(self):
        """The line said "differs", the report under it "ok"."""
        frame = self.slots.reference
        for size in ((W, H), (W // 2, H // 2)):
            _, said, details = self.slots._differs(frame * np.float32(0.8), frame, size, False)
            self.assertTrue(said.startswith("differs in 1 place, "), said)
            self.assertIn("1 fault", details)

    def test_a_picture_that_holds_no_number_is_never_the_same(self):
        """All of it, a third of it, or infinitely bright: the line read "the same picture"."""
        torn = self.slots.reference.copy()
        torn[4:12, 4:28] = np.nan
        magenta = np.array(ptk.ImageCheck.NO_NUMBER)
        for changed, says, spoilt in (
            (torn, "192 pixels hold no number", 192),
            (torn * np.nan, "768 pixels hold no number", 768),
            (torn * 0 + np.inf, "768 pixels hold no number", 768),
        ):
            for whole in (True, False):
                picture, said, _ = self.slots._differs(changed, self.slots.reference, (W, H), whole)
                self.assertEqual(said, says)
                self.assertEqual((picture == magenta).all(axis=2).sum(), spoilt)
        self.show_difference()
        self.slots.preview = torn
        self.slots._show_compare()
        self.settle()
        self.assertEqual(self.caption(), "Preview against Reference: 192 pixels hold no number")

    def test_fit_runs_though_a_pixel_of_no_number_lies_in_the_frame(self):
        """In no region: the frame's own measures refused it, and the panel has no weight for those."""
        layers = self.slots.match.layers
        key = layers.load("key").copy()
        key[0, 0] = np.nan
        layers.add("key", key, replace=True, spec=layers.info("key")["spec"])
        before = self.slots.match
        self.assertTrue(self.slots.open_session(self.path))
        self.assertTrue(_wait(lambda: self.slots.match is not before), "the session never loaded")
        self.settle()
        self.cell("key", self.slots.FREE).setCheckState(QtCore.Qt.Checked)
        menu = self.ui.b_fit.option_box.menu
        menu.chk_fit_selected.setChecked(False)
        menu.spn_fit_tolerance.setValue(0.0)
        menu.spn_fit_regularize.setValue(0.0)
        self.ui.b_fit.click()
        self.assertTrue(_wait(lambda: self.slots.proposal is not None, 20), self.ui.footer.statusText())
        self.assertAlmostEqual(self.slots.proposal.weight("key"), 1.0, delta=0.1)

    def test_a_drag_compares_at_once_and_an_older_answer_never_replaces_a_newer(self):
        """The whole comparison takes seconds where all differs: a drag begun
        meanwhile shows its own, and the one from before it is dropped."""
        self.show_difference()
        import threading

        real, release, started = self.slots._differs, threading.Event(), threading.Event()

        def slow(a, b, size, whole):
            if whole:
                started.set()
                release.wait(10)
            return real(a, b, size, whole)

        with mock.patch.object(self.slots, "_differs", side_effect=slow):
            self.slots.preview = self.slots.preview.copy()  # an analysis landed: the whole one begins
            self.slots._show_compare()
            self.assertTrue(started.wait(5))
            old = self.caption()
            self.slots.match.mix = self.slots.match.mix.with_weights({"key": 1.0})
            self.slots._quick_refresh()  # a drag
            self.assertTrue(_wait(lambda: self.caption() != old, 5), "the drag waited for the older one")
            during = self.caption()
            release.set()
            self.assertTrue(_wait(lambda: "difference" not in self.slots._tasks, 10))
            self.assertEqual(self.caption(), during)

    def test_once_a_drag_pauses_the_whole_difference_stays(self):
        """However late the quick one of the same picture comes."""
        self.show_difference()

        def told(a, b, size, whole):
            time.sleep(0 if whole else 0.3)
            return np.zeros((H, W, 3), np.uint8), "whole" if whole else "quick", ""

        with mock.patch.object(self.slots, "_differs", side_effect=told):
            self.slots._quick_refresh()
            self.slots._quick_refresh()  # asked again while the first is read
            self.slots._show_compare()
            self.settle()
        self.assertEqual(self.caption(), "Preview against Reference: whole")

    def test_a_reference_of_other_geometry_is_not_held_against_pixel_by_pixel(self):
        """A photo from about the same place: the difference tells brighter and
        darker, and says that it is no more than that."""
        self.settle()
        with mock.patch.object(ptk.LookTarget, "one_geometry", return_value=False) as asked:
            self.show_difference()
            asked.assert_called_with(tuple(self.slots.size))
            self.assertIn("not the same geometry", self.caption())
            self.assertIn("pixel by pixel", self.ui.cmp_view.toolTip())
            self.assertEqual(self.shown().shape[:2], (H, W))
            mix = self.ui.cmb_b.itemData(self.ui.cmb_b.count() - 1)
            self.show_difference(b=mix)  # two of our own frames always show the same
            self.assertNotIn("geometry", self.caption())
        self.assertEqual(self.ui.cmp_view._labels[1], "")

    def test_a_difference_with_a_frame_not_rendered_says_so(self):
        self.show_difference()
        self.show_difference(a="webxr")
        self.assertIn("none rendered", self.caption())
        self.assertEqual(self.shown().max(), 0)  # never the last difference under these names
        self.ui.cmb_mode.setCurrentIndex(self.ui.cmb_mode.findText("Side by side"))
        self.assertEqual(self.ui.cmp_view.toolTip(), "")

    def test_a_region_not_measured_says_why(self):
        self.slots.match.target.regions.append(
            ptk.LookRegion("sliver", "area", {"rect": [0.5, 0.5, 0.5, 0.5]}, measures=["mean"])
        )
        self.slots._schedule_refresh()
        self.settle()
        table = self.ui.tbl_regions
        row = next(i for i in range(table.rowCount()) if table.item(i, 1).text() == "sliver")
        self.assertEqual(table.item(row, 0).text(), "-")
        self.assertIn("not measured: ", table.item(row, 0).toolTip())
        self.assertIn("of 2 regions", self.ui.lbl_headline.text())
        self.assertNotIn("nan", self.ui.lbl_headline.toolTip())


class TestEditingRegions(_PanelCase):
    def target_names(self):
        return [r["name"] for r in json.load(open(os.path.join(self.folder, "target.json"), encoding="utf-8"))["regions"]]

    def draw_rect(self, start, end):
        view = self.ui.cmp_view.view_a
        viewport = view.viewport()

        def send(kind, x, y, button, buttons):
            local = QtCore.QPointF(view.mapFromScene(QtCore.QPointF(x, y)))
            QtWidgets.QApplication.sendEvent(
                viewport,
                QtGui.QMouseEvent(kind, local, QtCore.QPointF(viewport.mapToGlobal(local.toPoint())), button, buttons, QtCore.Qt.NoModifier),
            )

        send(QtCore.QEvent.MouseButtonPress, *start, QtCore.Qt.LeftButton, QtCore.Qt.LeftButton)
        send(QtCore.QEvent.MouseMove, *end, QtCore.Qt.NoButton, QtCore.Qt.LeftButton)
        send(QtCore.QEvent.MouseButtonRelease, *end, QtCore.Qt.LeftButton, QtCore.Qt.NoButton)

    def test_editing_shows_the_tools_and_a_drawn_box_becomes_a_scored_region(self):
        self.assertFalse(self.ui.frm_region_tools.isVisibleTo(self.ui))
        self.ui.b_edit_regions.click()
        self.assertTrue(self.ui.frm_region_tools.isVisibleTo(self.ui))
        self.assertFalse(self.ui.b_solve.isVisibleTo(self.ui))
        self.ui.b_draw_rect.click()
        with self.answer(input_dialog="bench"):
            self.draw_rect((4, 4), (16, 20))
        self.assertEqual(self.target_names(), ["left", "right", "bench"])
        self.settle()
        self.assertIn("bench", [r["region"] for r in self.slots.summary])
        self.assertEqual(self.ui.tbl_regions.rowCount(), 3)
        region = self.slots.match.target.region("bench")  # the box drawn, give or take a screen pixel
        np.testing.assert_allclose(region.shapes["ours"]["rect"], [4 / W, 4 / H, 16 / W, 20 / H], atol=0.02)

    def test_a_region_is_renamed_weighed_and_deleted_in_its_table(self):
        self.ui.b_edit_regions.click()
        self.pick_region("left")
        table = self.ui.tbl_regions
        row = next(i for i in range(table.rowCount()) if table.item(i, 1).text() == "left")
        table.item(row, self.slots.REGION_NAME).setText("left wall")
        self.assertEqual(self.target_names(), ["left wall", "right"])
        self.assertEqual(self.slots.region, "left wall")  # the selection follows
        table.item(row, self.slots.REGION_WEIGHT).setData(QtCore.Qt.EditRole, 3.0)
        self.assertEqual(self.slots.match.target.region("left wall").weight, 3.0)
        table.item(row, self.slots.REGION_NAME).setText("right")  # taken
        self.assertEqual(self.target_names(), ["left wall", "right"])
        with self.answer(confirm=True):
            self.ui.b_region_delete.click()
        self.assertEqual(self.target_names(), ["right"])
        self.assertIsNone(self.slots.region)

    def test_painted_regions_follow_their_layer_after_a_reload(self):
        self.ui.b_edit_regions.click()
        with self.answer(confirm=True), mock.patch.object(
            type(self.slots), "_reveal"
        ):
            self.ui.b_paint.click()
        markers = os.path.join(self.folder, "ref_markers.png")
        self.assertTrue(os.path.isfile(markers))
        spec = self.slots.match.target.region("left").shapes["ref"]
        self.assertEqual(spec["mask"], "ref_markers.png")
        before = int(self.slots.match.target.region("left").mask("ref", (W, H)).sum())
        # Repaint: "left" now covers the whole left half of the layer.
        layer = np.array(Image.open(markers).convert("RGBA"))
        layer[:, : W // 2] = list(spec["color"]) + [255]
        Image.fromarray(layer).save(markers)
        self.ui.b_reload.click()
        after = int(self.slots.match.target.region("left").mask("ref", (W, H)).sum())
        self.assertGreater(after, before)
        self.settle()
        self.assertEqual(self.ui.tbl_regions.rowCount(), 2)


class TestAsking(_PanelCase):
    """Every question goes through the panel's own prompt."""

    def test_the_answer_is_named_and_enter_never_destroys(self):
        for destroys, enter in ((False, "Move"), (True, "Cancel")):
            with self.subTest(destroys=destroys), self.answer(confirm=True):
                self.assertTrue(self.slots._confirm("Take <b>?", "Move", destroys=destroys))
                self.slots.sb.confirm.assert_called_once_with(
                    "Take &lt;b&gt;?", yes="Move", no="Cancel", default=enter
                )

    def test_a_region_or_a_mix_left_unnamed_is_not_made(self):
        mixes = os.path.join(self.folder, "mixes")
        saved = os.listdir(mixes)
        with self.answer(input_dialog=None):
            self.slots.save_mix_as()
            self.slots._on_shape_drawn("rect", [(0.1, 0.1), (0.5, 0.5)])
            self.ui.b_save_rig.click()
            self.assertEqual(self.slots.sb.input_dialog.call_count, 3)
        self.assertEqual([r.name for r in self.slots.match.target.regions], ["left", "right"])
        self.assertEqual(os.listdir(mixes), saved)

    def test_a_failure_shows_the_errors_words_as_text(self):
        with self.answer(message_box="Ok"):
            self.slots._show_failure("The WebXR render failed", RuntimeError("no <canvas>"))
            text = self.slots.sb.message_box.call_args.args[0]
        self.assertIn("The WebXR render failed", text)
        self.assertIn("no &lt;canvas&gt;", text)


class TestSaving(_PanelCase):
    def test_save_as_writes_a_mix_and_lists_it(self):
        self.cell("key", self.slots.WEIGHT).setData(QtCore.Qt.EditRole, 0.8)
        with self.answer(input_dialog="brighter key"):
            self.slots.save_mix_as()
        path = os.path.join(self.folder, "mixes", "brighter key.json")
        self.assertAlmostEqual(ptk.LightMix.load(path).weight("key"), 0.8)
        self.assertEqual(self.ui.cmb_mix.currentText(), "brighter key")
        self.assertGreaterEqual(self.ui.cmb_b.findText("Mix: brighter key"), 0)

    def test_save_as_names_the_file_it_wrote(self):
        """The store spells a name its own way ("warm.v2 (final)" saves as
        ``warm_v2 _final_.json``): the footer says the name saved, not the one
        typed."""
        with self.answer(input_dialog="warm.v2 (final)"):
            self.slots.save_mix_as()
        path = os.path.join(self.folder, "mixes", "warm_v2 _final_.json")
        self.assertTrue(os.path.isfile(path))
        self.assertEqual(self.ui.cmb_mix.currentText(), "warm_v2 _final_")
        self.assertEqual(self.ui.footer.statusText(), "Saved warm_v2 _final_.")

    def test_delete_sends_the_picked_mix_to_the_trash(self):
        path = os.path.join(self.folder, "mixes", "start.json")
        self.assertEqual(self.ui.cmb_mix.currentText(), "start")
        bin_dir = os.path.join(self.folder, "bin")
        os.makedirs(bin_dir)

        def to_bin(file_path):  # the platform trash: the file moves, restorable
            return shutil.move(file_path, os.path.join(bin_dir, os.path.basename(file_path)))

        with mock.patch.object(ptk.FileUtils, "can_trash", return_value=True), mock.patch.object(
            ptk.FileUtils, "move_to_trash", side_effect=to_bin
        ) as trash, mock.patch.object(self.slots, "_confirm", return_value=True) as confirm:
            self.slots.delete_mix()
        self.assertIn("Recycle Bin" if sys.platform.startswith("win") else "Trash", confirm.call_args[0][0])
        trash.assert_called_once_with(path)
        self.assertTrue(os.path.isfile(os.path.join(bin_dir, "start.json")))  # restorable
        self.assertEqual(self.ui.cmb_mix.findText("start"), -1)
        self.assertEqual(self.ui.cmb_b.findText("Mix: start"), -1)

    def test_save_to_the_rig_library_writes_a_rig_maya_applies(self):
        with self.answer(input_dialog="panel_test_rig"):
            self.ui.b_save_rig.click()
        rig = ptk.LightRigPayload.library().load("panel_test_rig")
        self.assertEqual(ptk.LightRigPayload.validate(rig).errors, [])
        self.assertEqual({light["name"] for light in rig["lights"]}, {"L_KEY", "L_FILL"})

    def test_save_to_the_rig_library_names_what_the_rig_left_out(self):
        # A version 1 layer's light the statement cannot hold (a gobo) is left
        # out of the rig (``source.notices``), a layer of nothing but such
        # lights wholly (``source.unbuilt``): the save says both.
        rig = self.slots.match.to_rig(self.slots.match.mix)
        said = "fill: L_PATTERN was left out: a gobo has no light statement term."
        rig.setdefault("source", {}).update(notices=[said], unbuilt=["glow"])
        with mock.patch.object(self.slots.match, "to_rig", return_value=rig), self.answer(input_dialog="panel_test_rig_said"):
            self.ui.b_save_rig.click()
        text = self.ui.footer.statusText()
        self.assertIn("panel_test_rig_said", text)
        self.assertIn(said, text)
        self.assertIn("glow", text)


class TestUpdatingLayers(_PanelCase):
    WORKER = True

    def test_update_bakes_what_an_older_save_made_and_keeps_the_mix(self):
        import threading

        self.assertTrue(self.ui.b_update.isVisible())
        self.assertEqual(self.ui.b_update.text(), "Update layers (1)")
        self.cell("key", self.slots.WEIGHT).setData(QtCore.Qt.EditRole, 0.7)  # an edit to keep
        scene = os.path.join(self.folder, "room.ma")
        queue_root = os.path.join(self.folder, "queue")
        jobs = []

        def bake(job):  # the worker: a bake folder per layer, its layer.json
            jobs.append(job)
            for name, payload in job["layers"].items():
                folder = os.path.join(job["output"], name)
                os.makedirs(folder, exist_ok=True)
                with open(os.path.join(folder, "layer.json"), "w", encoding="utf-8") as f:
                    json.dump({"name": name, "kind": "light", "spec": payload, "files": [], "scene": ptk.LightLayerScene.of(scene)}, f)
            return {"layers": {n: {"folder": os.path.join(job["output"], n)} for n in job["layers"]}}

        worker = threading.Thread(target=lambda: ptk.JobQueue(queue_root).serve(bake, poll=0.05, beat=0.1), daemon=True)

        def launch(app, args=None, env=None, **kw):  # what `launch` does: a worker comes up
            worker.start()
            return mock.Mock(returncode=0, stdout="", stderr="")

        def stop_worker():
            ptk.JobQueue(queue_root).stop()
            worker.join(10)

        self.addCleanup(stop_worker)
        store = self.slots.match.layers

        class _Client:
            def invoke(self_, op, timeout=None, **request):
                if op == "capture":
                    for folder in ptk.LookCapture.bake_folders(request["source"]):
                        with open(os.path.join(folder, "layer.json"), encoding="utf-8") as f:
                            info = json.load(f)
                        ptk.LightLayers(store.root).add(
                            info["name"], np.full((H, W, 3), 0.2, np.float32), spec=info["spec"], replace=True, scene=info["scene"]
                        )
                return {}

        process = mock.Mock()
        process.poll.return_value = None
        target = self.slots.match.target
        with mock.patch.object(ptk.AppLauncher, "run", side_effect=launch) as run, mock.patch.object(
            ptk.LookCapture, "spawn", return_value=(process, "http://127.0.0.1:5998/")
        ), mock.patch.object(ptk.LookCapture, "client", return_value=_Client()), self.answer(confirm=True):
            self.ui.b_update.click()
            self.assertTrue(_wait(lambda: "update" not in self.slots._tasks, 30))
        argv = json.loads(run.call_args.kwargs["env"]["PYTHONTK_ARGV"])
        self.assertEqual(argv[:4], ["-m", "mayatk.light_utils.light_layer_baker", "launch", "--queue"])
        self.assertEqual(sorted(jobs[0]["layers"]), ["fill"])  # only what the old save made
        self.assertTrue(ptk.LightLayerScene.matches(self.slots.match.layers.info("fill")["scene"], scene))
        self.assertEqual(self.ui.b_update.text(), "Update layers (0)")
        self.assertFalse(self.ui.b_update.isEnabled())
        self.assertAlmostEqual(self.weight("key"), 0.7)  # the mix is the panel's still
        self.assertIs(self.slots.match.target, target)  # regions untouched: masks kept
        self.assertTrue(self.slots.undo.canUndo())
        self.slots.stop_worker()  # the panel launched it: it ends it
        self.assertTrue(os.path.exists(os.path.join(queue_root, ptk.JobQueue.STOP)) or not worker.is_alive())

    def test_an_update_names_each_light_its_bake_left_out(self):
        # The worker bakes a layer without a light the statement cannot hold
        # and names it in the layer's notices: the panel says it, not only the
        # hidden worker's log.
        said = "L_PATTERN was left out: a gobo has no light statement term."
        process = mock.Mock()
        process.poll.return_value = None
        with mock.patch.object(
            ptk.AppLauncher, "run", return_value=mock.Mock(returncode=0, stdout="", stderr="")
        ), mock.patch.object(ptk.LookCapture, "spawn", return_value=(process, "http://127.0.0.1:5994/")), mock.patch.object(
            ptk.LookCapture, "client", return_value=mock.Mock()
        ), self.answer(confirm=True), mock.patch.object(
            ptk.LookLoop, "rebake", lambda loop, names, folder: {"layers": {"fill": {"notices": [said]}}}
        ):
            self.ui.b_update.click()
            self.assertTrue(_wait(lambda: "update" not in self.slots._tasks, 10))
        text = self.ui.footer.statusText()
        self.assertIn("fill", text)
        self.assertIn(said, text)

    def _update_then_open_another(self):
        """Update layers, and open another session (with a worker of its own)
        while the bake runs; returns the other session's folder."""
        import threading

        release = threading.Event()
        other_folder = os.path.join(self.folder, "other")
        os.makedirs(other_folder)
        other = _session(other_folder, worker=True)
        process = mock.Mock()
        process.poll.return_value = None
        with mock.patch.object(
            ptk.AppLauncher, "run", return_value=mock.Mock(returncode=0, stdout="", stderr="")
        ), mock.patch.object(ptk.LookCapture, "spawn", return_value=(process, "http://127.0.0.1:5995/")), mock.patch.object(
            ptk.LookCapture, "client", return_value=mock.Mock()
        ), self.answer(confirm=True), mock.patch.object(
            ptk.LookLoop, "rebake", lambda loop, names, folder: release.wait(10) and {}
        ):
            self.ui.b_update.click()
            self.assertIn("update", self.slots._tasks)
            self.slots.open_session(other)
            self.assertTrue(_wait(lambda: self.slots.session == other))
            release.set()
            self.assertTrue(_wait(lambda: "update" not in self.slots._tasks, 10))
        return other_folder

    def test_an_update_that_outlives_its_session_frees_the_button(self):
        """The next session opened while the bake ran: the button stayed on
        "Updating layers..." and disabled, in a session with nothing updating."""
        self._update_then_open_another()
        self.assertEqual(self.ui.b_update.text(), "Update layers (1)")
        self.assertTrue(self.ui.b_update.isEnabled())

    def test_the_worker_stopped_is_the_one_this_panel_launched(self):
        """After a session switch, the stop went to the open session's queue --
        a worker this panel never launched -- and the launched one was left."""
        other_folder = self._update_then_open_another()
        self.slots.stop_worker()
        self.assertTrue(os.path.exists(os.path.join(self.folder, "queue", ptk.JobQueue.STOP)))
        self.assertFalse(os.path.exists(os.path.join(other_folder, "queue", ptk.JobQueue.STOP)))

    def test_a_panel_closed_for_good_stops_keeping_the_worker_up(self):
        """The lease renewal outlived a panel destroyed mid-Update (its end,
        which stops the renewal, died with the panel): the worker's lease never
        lapsed, so the Maya it bakes in stayed up for the host's whole life."""
        import threading

        release = threading.Event()
        self.addCleanup(release.set)
        renewals = []
        real_lease = ptk.JobQueue.lease
        process = mock.Mock()
        process.poll.return_value = None
        self.slots._lease_timer.setInterval(20)
        with mock.patch.object(
            ptk.AppLauncher, "run", return_value=mock.Mock(returncode=0, stdout="", stderr="")
        ), mock.patch.object(ptk.LookCapture, "spawn", return_value=(process, "http://127.0.0.1:5992/")), mock.patch.object(
            ptk.LookCapture, "client", return_value=mock.Mock()
        ), self.answer(confirm=True), mock.patch.object(
            ptk.LookLoop, "rebake", lambda loop, names, folder: release.wait(10) and {}
        ), mock.patch.object(
            ptk.JobQueue, "lease", lambda queue, seconds: (renewals.append(seconds), real_lease(queue, seconds))
        ):
            self.ui.b_update.click()
            self.assertTrue(_wait(lambda: len(renewals) > 2, 5))  # renewing while it bakes
            self._cleanups = [c for c in self._cleanups if c[0] != self.ui.close]  # gone for good
            self.ui.deleteLater()
            QtWidgets.QApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
            renewed = len(renewals)
            _wait(lambda: False, 0.3)
            self.assertEqual(len(renewals), renewed)
            release.set()

    def test_a_session_with_no_worker_hides_the_button(self):
        plain = os.path.join(self.folder, "plain")
        os.makedirs(plain)
        path = _session(plain)
        self.slots.open_session(path)
        self.assertTrue(_wait(lambda: self.slots.session == path))
        self.assertFalse(self.ui.b_update.isVisible())


class TestWebXr(_PanelCase):
    def test_a_render_starts_a_fresh_viewer_and_shows_its_frame(self):
        asked = []
        process = mock.Mock()
        process.poll.return_value = None

        class _Client:
            def invoke(self_, op, timeout=None, **request):
                asked.append(op)
                if op == "exact":  # the viewer's frame: the prediction stands in
                    frame = self.slots.match.predict(ptk.LightMix.from_dict(request["mix"]), (W, H))
                    Image.fromarray((frame * 255 + 0.5).astype(np.uint8)).save(request["out"])
                return {}

        with mock.patch.object(ptk.LookCapture, "spawn", return_value=(process, "http://127.0.0.1:5999/")) as spawn, mock.patch.object(
            ptk.LookCapture, "client", return_value=_Client()
        ):
            self.ui.b_render.click()
            self.assertTrue(_wait(lambda: "webxr" in self.slots.frames))
            spawn.assert_called_once_with(self.path)  # its own viewer, never a running one
            self.assertEqual(self.ui.cmb_a.itemData(self.ui.cmb_a.currentIndex()), "webxr")
            self.assertIn("this mix", self.ui.lbl_trust.text())
            self.cell("key", self.slots.WEIGHT).setData(QtCore.Qt.EditRole, 0.9)
            self.settle()
            self.assertIn("an earlier mix", self.ui.lbl_trust.text())
            self.ui.b_render.click()  # the viewer is up: no second start
            self.assertTrue(_wait(lambda: asked.count("exact") == 2 and "render" not in self.slots._tasks))
            spawn.assert_called_once()
            self.slots.stop_service()
        self.assertEqual(asked[-1], "stop")
        process.wait.assert_called()


    def test_a_frame_of_another_shape_is_refused(self):
        """Squashed to the session's, every region would read the wrong place."""

        class _Client:
            def invoke(self_, op, timeout=None, **request):
                if op == "exact":
                    Image.new("RGB", (W, W)).save(request["out"])
                return {}

        process = mock.Mock()
        process.poll.return_value = None
        with mock.patch.object(ptk.LookCapture, "spawn", return_value=(process, "http://127.0.0.1:5999/")), mock.patch.object(
            ptk.LookCapture, "client", return_value=_Client()
        ), mock.patch.object(self.slots, "_show_failure") as failed:
            self.ui.b_render.click()
            self.assertTrue(_wait(lambda: failed.called))
            self.assertIn("another shape", str(failed.call_args.args[1]))
            self.assertNotIn("webxr", self.slots.frames)
            self.assertNotIn("render", self.slots._tasks)
            self.slots.stop_service()


class TestTheViewerService(_PanelCase):
    """The capture service is started off the UI thread -- minutes, the first
    time -- by a render and by Update layers alike."""

    def test_a_render_and_an_update_asking_at_once_share_one_viewer(self):
        import threading

        started, release, calls, urls = threading.Event(), threading.Event(), [], []
        process = mock.Mock()
        process.poll.return_value = None

        def spawn(session, *args, **kwargs):
            calls.append(session)
            started.set()
            release.wait(10)
            return process, "http://127.0.0.1:5996/"

        with mock.patch.object(ptk.LookCapture, "spawn", side_effect=spawn):
            askers = [threading.Thread(target=lambda: urls.append(self.slots._ensure_service())) for _ in range(2)]
            for asker in askers:
                asker.start()
            self.assertTrue(started.wait(5))
            time.sleep(0.2)  # the second asks while the first is starting
            release.set()
            for asker in askers:
                asker.join(10)
        self.assertEqual(len(calls), 1)  # two viewers: one never stopped
        self.assertEqual(urls, ["http://127.0.0.1:5996/"] * 2)
        self.slots.service = None

    def test_a_viewer_started_for_the_last_session_never_renders_the_next(self):
        """A session opened while its predecessor's viewer was starting: the
        viewer came up after the switch had stopped none, and the next
        session's renders went to the old session's template."""
        import threading

        release, calls, asked = threading.Event(), [], []
        old, new = mock.Mock(), mock.Mock()
        old.poll.return_value = new.poll.return_value = None

        def spawn(session, *args, **kwargs):
            calls.append(session)
            if len(calls) == 1:
                release.wait(10)
                return old, "http://127.0.0.1:5993/"
            return new, "http://127.0.0.1:5994/"

        other_folder = os.path.join(self.folder, "other")
        os.makedirs(other_folder)
        other = _session(other_folder)
        client = mock.Mock(invoke=lambda op, **kw: asked.append(op))
        with mock.patch.object(ptk.LookCapture, "spawn", side_effect=spawn), mock.patch.object(
            ptk.LookCapture, "client", return_value=client
        ):
            starting = threading.Thread(target=self.slots._ensure_service)
            starting.start()
            self.assertTrue(_wait(lambda: len(calls) == 1, 5))
            self.slots.open_session(other)
            self.assertTrue(_wait(lambda: self.slots.session == other))
            release.set()
            starting.join(10)
            url = self.slots._ensure_service()
            self.assertTrue(_wait(lambda: "stop" in asked, 5))  # the old one ends
            self.slots.service = None
        self.assertEqual(url, "http://127.0.0.1:5994/")
        self.assertEqual(calls, [self.path, other])


@unittest.skipUnless(importlib.util.find_spec("cv2"), "cv2 not installed")
class TestAReferenceOfLight(_PanelCase):
    """A session whose reference is an EXR: what it is held to and painted on is its file."""

    REFERENCE = "reference.exr"

    caption, show_difference = TestRegionsAndProposals.caption, TestRegionsAndProposals.show_difference

    def test_it_is_compared_pixel_by_pixel(self):
        self.show_difference()
        self.assertIn("% of the picture", self.caption())
        self.cell("key", self.slots.WEIGHT).setData(QtCore.Qt.EditRole, 1.0)  # the reference's own mix
        self.settle()
        self.assertEqual(self.caption(), "Preview against Reference: the same picture")

    def test_it_can_be_painted_on(self):
        with self.answer(confirm=True), mock.patch.object(type(self.slots), "_reveal") as shown:
            self.slots.b_paint()
            shown.assert_called_once()
        self.assertTrue(os.path.isfile(os.path.join(self.folder, "ref_markers.png")))

    def test_one_that_is_gone_says_so(self):
        self.slots.match.target.reference = os.path.join(self.folder, "gone.exr")
        with self.answer(confirm=True), mock.patch.object(type(self.slots), "_reveal") as shown:
            self.slots.b_paint()
            shown.assert_not_called()
        self.assertIn("gone.exr", self.ui.footer.statusText())


if __name__ == "__main__":
    unittest.main()
