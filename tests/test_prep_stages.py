# !/usr/bin/python
# coding=utf-8
"""Tests for the stages both image-in engines inherit
(:mod:`extapps.photogrammetry.prep_stages`)."""
import os
import shutil
import tempfile
import unittest
from unittest import mock

import pythontk

from extapps.photogrammetry.metashape_workflow import MetashapeWorkflow
from extapps.photogrammetry.prep_stages import PrepStagesMixin
from extapps.photogrammetry.realityscan_workflow import RealityScanWorkflow

ENGINES = (MetashapeWorkflow, RealityScanWorkflow)


class GenerateMasksTest(unittest.TestCase):
    """``generate_masks`` is one stage for both engines, and a mock run only
    records it: rembg downloads a model and masks every frame."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="prep_stages_")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.generator = mock.MagicMock(name="MaskGenerator")
        for patch in (
            mock.patch.object(pythontk, "MaskGenerator", self.generator, create=True),
            mock.patch.object(
                RealityScanWorkflow, "get_realityscan_version", return_value="test"
            ),
        ):
            patch.start()
            self.addCleanup(patch.stop)

    def _workflow(self, engine):
        return engine(
            project_path=os.path.join(self.tmp, engine.__name__),
            name="m",
            mock_mode=True,
        )

    def test_a_mock_run_never_reaches_the_mask_generator(self):
        for engine in ENGINES:
            with self.subTest(engine=engine.__name__):
                self.generator.reset_mock()
                wf = self._workflow(engine)

                masks_dir = wf.generate_masks(source_dir=self.tmp)

                self.generator.assert_not_called()
                self.assertEqual(masks_dir, os.path.join(wf.project_path, "masks"))
                stage = wf.qc.data["stages"]["generate_masks"]
                self.assertEqual(stage["source_dir"], self.tmp)
                self.assertEqual(stage["model"], "u2net")

    def test_a_real_run_masks_every_frame(self):
        self.generator.return_value.is_available.return_value = True
        self.generator.return_value.generate_masks.return_value = ["a_mask.png"]
        for engine in ENGINES:
            with self.subTest(engine=engine.__name__):
                wf = self._workflow(engine)
                wf.mock_mode = False

                self.assertEqual(wf.generate_masks(self.tmp, "out"), "out")
                self.assertEqual(wf.qc.data["stages"]["generate_masks"]["count"], 1)

    def test_a_missing_rembg_is_a_warning_and_no_masks(self):
        self.generator.return_value.is_available.return_value = False
        for engine in ENGINES:
            with self.subTest(engine=engine.__name__):
                wf = self._workflow(engine)
                wf.mock_mode = False

                self.assertIsNone(wf.generate_masks(self.tmp))
                self.assertIn("rembg", str(wf.qc.data["warnings"]))

    def test_no_engine_keeps_a_copy(self):
        for engine in ENGINES:
            self.assertIs(engine.generate_masks, PrepStagesMixin.generate_masks)


if __name__ == "__main__":
    unittest.main()
