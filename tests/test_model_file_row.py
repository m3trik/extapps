# !/usr/bin/python
# coding=utf-8
"""Tests for the model file row (``extapps/_model_file_row.py``) the script
panels share: Marmoset, Substance and Unity Scripts.

The row is built on a bare parameter panel; the file dialog is stood in for.
"""

import sys
import types
import unittest

from qtpy import QtWidgets

from uitk.testing import TestSandbox

TestSandbox.activate()

from uitk import ParamPanelSlots  # noqa: E402


class _Dialog:
    """``Switchboard.file_dialog``: what it was asked, and the answer to give."""

    def __init__(self, answer):
        self.answer, self.asked = answer, []

    def __call__(self, **kwargs):
        self.asked.append(kwargs)
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


class TestModelFileRow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from uitk.widgets.optionBox.option_box_manager import OptionBoxManager

        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(sys.argv)
        OptionBoxManager.patch_common_widgets()  # what a Switchboard does for its panels

    def setUp(self):
        self.panel = ParamPanelSlots.__new__(ParamPanelSlots)
        self.window = QtWidgets.QWidget()
        self.addCleanup(self.window.deleteLater)
        group = QtWidgets.QGroupBox(self.window)
        QtWidgets.QVBoxLayout(group).addWidget(QtWidgets.QPushButton(group))
        self.panel.ui = types.SimpleNamespace(grp_process=group)
        self.panel.sb = types.SimpleNamespace(file_dialog=_Dialog(None))

    def _row(self, answer=None, **kwargs):
        from extapps._model_file_row import ModelFileRow

        self.panel.sb.file_dialog = self.dialog = _Dialog(answer)
        return ModelFileRow(
            self.panel, placeholder="(pick one)", tooltip="The model.", title="Pick a model:", **kwargs
        )

    def test_it_is_the_panels_first_row_and_reads_what_is_typed(self):
        row = self._row(path="C:/a/one.fbx")
        self.assertIs(self.panel.ui.grp_process.layout().itemAt(0).widget(), row.widget)
        self.assertEqual((row.label.text(), row.path), ("Model File:", "C:/a/one.fbx"))
        row.set_path("  C:/a/two.fbx ")
        self.assertEqual(row.path, "C:/a/two.fbx")
        row.set_path(None)
        self.assertEqual(row.path, "")

    def test_browse_starts_at_the_file_and_fills_the_field(self):
        row = self._row("C:/b/new.obj", path="C:/a/one.fbx", file_types=["*.obj"])
        row.widget.findChild(QtWidgets.QPushButton).click()
        self.assertEqual(row.path, "C:/b/new.obj")
        (asked,) = self.dialog.asked
        self.assertEqual(
            asked,
            {
                "file_types": ["*.obj"],
                "title": "Pick a model:",
                "start_dir": "C:/a",
                "allow_multiple": False,
            },
        )

    def test_a_canceled_or_failed_browse_keeps_the_file(self):
        for answer in (None, "", [], RuntimeError("no display")):
            row = self._row(answer, path="C:/a/one.fbx")
            row.browse()
            self.assertEqual(row.path, "C:/a/one.fbx", repr(answer))

    def test_a_saved_name_keeps_the_field_and_its_recent_files(self):
        row = self._row("C:/b/new.obj", saved_as="unit_model")
        self.assertEqual(row.edit.objectName(), "unit_model")
        recorded = []
        self.panel._record_recent = lambda edit, value: recorded.append((edit, value))
        row.browse()
        row.set_path("C:/b/three.fbx")
        self.assertEqual(recorded, [(row.edit, "C:/b/new.obj"), (row.edit, "C:/b/three.fbx")])


if __name__ == "__main__":
    unittest.main()
