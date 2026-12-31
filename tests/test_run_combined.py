# !/usr/bin/python
# coding=utf-8
"""Tests for the ``run_combined`` drivers and what they share
(:mod:`extapps.photogrammetry._run_cli`).

The engine-level publish behavior is covered by ``PublishOutputsTest`` in
``test_realityscan_workflow.py``; this module holds regressions keyed to the
``run_combined`` driver modules themselves.
"""
import contextlib
import importlib
import io
import json
import os
import shutil
import tempfile
import unittest
from unittest import mock


class PublishExcludesLegacyProjectTest(unittest.TestCase):
    """publish_outputs must exclude the RealityScan working project file for BOTH the
    RealityScan (.rsproj) and the legacy RealityCapture (.rcproj) extension.

    The engine picks project_ext = 'rcproj' whenever the exe basename lacks
    'realityscan' (legacy install), so a --save-project run leaves <name>.rcproj
    in the scratch project dir. Publishing it would push RealityScan working state into
    the cloud-synced deliverable root — exactly what the exclusion prevents.
    """

    def setUp(self):
        from extapps.photogrammetry.realityscan_workflow.run_combined import (
            publish_outputs,
        )

        self.publish_outputs = publish_outputs
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_rcproj_is_not_published(self):
        proj = os.path.join(self.tmp, "scratch", "welding")
        os.makedirs(proj)
        for rel in ("welding.obj", "welding.mtl", "welding.rcproj"):
            with open(os.path.join(proj, rel), "w") as fh:
                fh.write("x")
        pub = os.path.join(self.tmp, "synced", "welding")

        n = self.publish_outputs(proj, pub)

        self.assertEqual(n, 2)  # obj + mtl, but NOT the .rcproj working project
        self.assertTrue(os.path.isfile(os.path.join(pub, "welding.obj")))
        self.assertTrue(os.path.isfile(os.path.join(pub, "welding.mtl")))
        self.assertFalse(
            os.path.isfile(os.path.join(pub, "welding.rcproj")),
            "legacy RealityCapture .rcproj working project must not be published",
        )

    def test_rcproj_exclusion_is_case_insensitive(self):
        proj = os.path.join(self.tmp, "scratch2", "welding")
        os.makedirs(proj)
        with open(os.path.join(proj, "welding.RCPROJ"), "w") as fh:
            fh.write("x")
        pub = os.path.join(self.tmp, "synced2", "welding")

        n = self.publish_outputs(proj, pub)

        self.assertEqual(n, 0)
        self.assertFalse(os.path.isfile(os.path.join(pub, "welding.RCPROJ")))


class RunCliTest(unittest.TestCase):
    """The start, the options and the stages the runners share."""

    ENGINES = ("metashape", "realityscan", "gaussian_splat", "sugar_mesh")
    #: The two that take images, with what keeps a run off a real application.
    IMAGE_ENGINES = {
        "metashape": ("MetashapeWorkflow", []),
        "realityscan": ("RealityScanWorkflow", ["--mock", "--rsnode", "off"]),
    }

    def setUp(self):
        from pythontk import UserConfig
        import extapps.photogrammetry.profile as pp

        self.tmp = tempfile.mkdtemp(prefix="run_cli_")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        env = mock.patch.dict(os.environ)
        env.start()
        self.addCleanup(env.stop)
        os.environ[UserConfig.CONFIG_ROOT_ENV_VAR] = os.path.join(self.tmp, "cfg")
        os.environ.pop(pp.PROFILE_ENV, None)
        for target in (
            mock.patch(
                "extapps.photogrammetry.realityscan_workflow.RealityScanWorkflow."
                "get_realityscan_version",
                return_value="test",
            ),
            mock.patch(
                "extapps.photogrammetry.metashape_workflow.MetashapeWorkflow."
                "is_metashape_available",
                return_value=False,
            ),
        ):
            target.start()
            self.addCleanup(target.stop)
        self.captures = os.path.join(self.tmp, "in")
        for name in ("a", "b"):
            os.makedirs(os.path.join(self.captures, name))
            open(os.path.join(self.captures, name, "f.jpg"), "wb").close()

    @staticmethod
    def _module(engine):
        return importlib.import_module(
            f"extapps.photogrammetry.{engine}_workflow.run_combined"
        )

    def _main(self, engine, *argv):
        """``(exit code, stdout, stderr)`` of a run."""
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = self._module(engine).main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def test_init_profile_writes_one_and_stops(self):
        for engine in self.ENGINES:
            with self.subTest(engine=engine):
                path = os.path.join(self.tmp, f"{engine}.json")
                code, out, _err = self._main(engine, "--init-profile", "--profile", path)
                self.assertEqual(code, 0)
                self.assertTrue(os.path.isfile(path))
                self.assertIn(path, out)

    def test_an_unknown_quality_in_the_profile_is_refused(self):
        path = os.path.join(self.tmp, "typo.json")
        with open(path, "w", encoding="utf-8") as fh:
            json.dump({"quality": "Draft "}, fh)
        for engine in self.ENGINES:
            with self.subTest(engine=engine):
                code, _out, err = self._main(engine, "--profile", path)
                self.assertEqual(code, 2)
                self.assertIn("unknown quality 'Draft '", err)

    def _prep_calls(self, engine, *argv):
        """The prep stages a mock run of *engine* reaches, in order, with what
        each was given."""
        workflow, mock_args = self.IMAGE_ENGINES[engine]
        cls = getattr(self._module(engine), workflow)
        calls = []

        def spy(name, result):
            def stage(_self, sources, **options):
                calls.append((name, [os.path.basename(s) for s in sources], options))
                return result(sources)

            return mock.patch.object(cls, name, stage)

        with spy("curate_input_set", list), spy("equalize_exposures", list), spy(
            "add_image_dirs", lambda _s: None
        ):
            code, out, _err = self._main(
                engine, "--output-root", os.path.join(self.tmp, "out", engine),
                "--texture-size", "2048", *mock_args, *argv,
            )
        self.assertEqual(code, 0)
        return calls, out

    def test_both_image_engines_prepare_the_same_frames(self):
        argv = [
            "--input-root", self.captures,
            "--curate-hash-threshold", "6", "--curate-sharpness-floor", "2",
            "--curate-sharpness-percentile", "5", "--curate-min-sharpness-frac", "0.3",
            "--keep-per-cluster", "2",
            "--equalize-strength", "0.7", "--equalize-reference", "first",
        ]
        expected = [
            ("curate_input_set", ["a", "b"], {
                "hash_threshold": 6, "sharpness_floor": 2.0,
                "sharpness_floor_percentile": 5.0,
                "min_sharpness_fraction_of_median": 0.3, "keep_per_cluster": 2,
            }),
            ("equalize_exposures", ["a", "b"],
             {"strength": 0.7, "reference_strategy": "first"}),
            ("add_image_dirs", ["a", "b"], {}),
        ]
        for engine in self.IMAGE_ENGINES:
            with self.subTest(engine=engine):
                self.assertEqual(self._prep_calls(engine, *argv)[0], expected)

    def test_a_single_capture_is_curated_and_not_equalized(self):
        for engine in self.IMAGE_ENGINES:
            with self.subTest(engine=engine):
                calls, out = self._prep_calls(
                    engine, "--frames-dir", os.path.join(self.captures, "a")
                )
                self.assertEqual(
                    [name for name, _s, _o in calls],
                    ["curate_input_set", "add_image_dirs"],
                )
                # 0 is "off", which the stage spells None.
                self.assertIsNone(calls[0][2]["sharpness_floor_percentile"])
                self.assertIn("[equalize] skipped: single capture", out)

    def test_a_preview_reports_and_leaves_the_engine_sidecar_alone(self):
        for engine, (workflow, mock_args) in self.IMAGE_ENGINES.items():
            with self.subTest(engine=engine):
                root = os.path.join(self.tmp, "preview", engine)
                cls = getattr(self._module(engine), workflow)
                with mock.patch.object(cls, "preview_curation") as preview:
                    code, _out, _err = self._main(
                        engine, "--input-root", self.captures, "--output-root", root,
                        "--name", "p", "--curate-preview",
                        "--curate-hash-threshold", "3", *mock_args,
                    )
                self.assertEqual(code, 0)
                self.assertEqual(
                    preview.call_args.kwargs["hash_thresholds"],
                    [0, 3, 5, 8, 10, 12, 15],
                )
                self.assertEqual(
                    [f for f in os.listdir(os.path.join(root, "p")) if f.endswith(".json")],
                    ["p_prep_qc.json"],
                )


if __name__ == "__main__":
    unittest.main()
