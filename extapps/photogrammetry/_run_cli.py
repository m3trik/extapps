# !/usr/bin/python
# coding=utf-8
"""What the ``run_combined`` command lines share.

* :class:`RunCli` -- the start of every runner: the profile, the preset and the
  quality tier, read before the options they supply defaults to.
* :class:`SfmRunCli` -- the two image-in engines (Metashape, RealityScan) on
  top of it: the options both take, the sources they name, and the stages run
  before and after the engine's own. One declaration, so a flag means the same
  to both and an A/B run feeds both the same frames.

Imports nothing Metashape's bundled Python lacks (no Qt, cv2 or PIL):
``metashape.exe -r`` loads this module.
"""
from __future__ import annotations

import argparse
import functools
import os
import sys
from typing import Any, Callable, Dict, List, Optional, Sequence

from .profile import IMAGE_EXTS, QUALITY_TIERS, Profile

GATE_MODES = ("warn", "halt")


class RunExit(Exception):
    """Ends a run before its first stage.

    Parameters:
        code: The process exit code.
        message: Printed to stderr when given.
    """

    def __init__(self, code: int, message: str = "") -> None:
        super().__init__(message)
        self.code = code


class RunCli:
    """The start of a runner: ``--profile``, ``--quality`` and ``--preset``,
    parsed first because the rest of the options take their defaults from them.

    Parameters:
        engine: The engine's preset scope (:meth:`Profile.preset_store`).
        argv: The command line, or ``None`` for ``sys.argv``.
        quality_help: What ``--quality`` sets on this engine.
        preset_help: What ``--preset`` sets on this engine.

    Attributes:
        args: The options parsed so far.
        profile: The active profile.
        preset: The preset's values (empty without one).

    Raises:
        RunExit: ``--init-profile`` was given (code 0), or the preset is
            unknown (2).
    """

    def __init__(
        self,
        engine: str,
        argv: Optional[Sequence[str]],
        *,
        quality_help: str,
        preset_help: str,
    ) -> None:
        pre = argparse.ArgumentParser(add_help=False)
        pre.add_argument("--profile", default=None,
                         help="Path to a photogrammetry profile JSON. Default: "
                              "$PHOTOGRAMMETRY_PROFILE / user-config / packaged.")
        pre.add_argument("--init-profile", action="store_true",
                         help="Write an editable example profile to the user-config "
                              "location (or --profile path) and exit.")
        pre.add_argument("--quality", choices=QUALITY_TIERS, default=None,
                         help=quality_help)
        pre.add_argument("--preset", default=None, help=preset_help)
        self._parent = pre
        self.args, _ = pre.parse_known_args(argv)
        if self.args.init_profile:
            ready = Profile.init_user_profile(self.args.profile)
            print(f"Profile ready at: {ready}  (edit it, or point --profile / "
                  "$PHOTOGRAMMETRY_PROFILE elsewhere; existing files are left intact)")
            raise RunExit(0)
        self.profile = Profile.get_profile(self.args.profile)
        try:
            self.preset = Profile.get_preset(self.args.preset, engine)
        except ValueError as e:
            raise RunExit(2, f"error: {e}") from e
        if self.preset:
            print(f"[preset] '{self.args.preset}' applied over defaults "
                  f"(explicit flags still override).")

    @staticmethod
    def entry(main: Callable[..., int]) -> Callable[..., int]:
        """Decorate a runner's ``main(argv)``: its output is UTF-8, and a
        :class:`RunExit` becomes its message and its exit code."""

        @functools.wraps(main)
        def run(argv: Optional[Sequence[str]] = None) -> int:
            # Windows consoles default to cp1252; status lines and paths may
            # hold other characters, and one must never abort a run.
            for stream in (sys.stdout, sys.stderr):
                try:
                    stream.reconfigure(encoding="utf-8", errors="replace")
                except Exception:
                    pass  # a replaced stream (a test's, a host's) may not have it
            try:
                return main(argv)
            except RunExit as e:
                if str(e):
                    print(e, file=sys.stderr)
                return e.code

        return run

    def parser(self, description: Optional[str]) -> argparse.ArgumentParser:
        """The runner's own parser, which already holds the options read here."""
        return argparse.ArgumentParser(description=description, parents=[self._parent])

    def quality(self, preset_tier: Optional[str] = None) -> str:
        """The quality tier: ``--quality``, else *preset_tier*, else the profile's.

        Raises:
            RunExit: The tier is unknown. argparse checks only what the command
                line passed, never a default.
        """
        tier = self.args.quality or preset_tier or self.profile.get("quality", "balanced")
        if tier not in QUALITY_TIERS:
            raise RunExit(2, f"error: unknown quality {tier!r} (from preset/profile); "
                             f"expected one of {list(QUALITY_TIERS)}.")
        return tier


class SfmRunCli(RunCli):
    """The options and stages the two image-in engines share."""

    def add_arguments(self, p: argparse.ArgumentParser, decimate_note: str) -> None:
        """Add the options both engines take, their defaults from the preset,
        then the profile.

        Parameters:
            p: The runner's parser.
            decimate_note: Where this engine's mesh post-processing runs, for
                the help of ``--mesh-decimate-faces``.

        Raises:
            RunExit: The preset's ``gate_mode`` is unknown.
        """
        preset = self.preset
        cur = self.profile.get("curate", {})
        eq = self.profile.get("equalize", {})

        p.add_argument("--input-root", default=self.profile["input_root"],
                       help="Root containing per-capture subdirectories of frames. "
                            "Defaults to the profile's input root.")
        p.add_argument("--frames-dir", default=None,
                       help="A single, already-prepared capture directory (images/). "
                            "When given, it is the sole source and --input-root "
                            "subdir discovery is skipped: the single-capture "
                            "counterpart to --input-root (the UI panel passes this; "
                            "multi-session CLI runs use --input-root).")
        p.add_argument("--name", default="combined", help="Project basename.")

        # A preset saved on the panel holds every widget, the stage toggles
        # included: honored here, so replaying it reproduces the panel's run
        # (preprocess_input=False is the panel's switch for both prep stages).
        prep_off = not preset.get("preprocess_input", True)
        p.add_argument("--skip-curate", action=argparse.BooleanOptionalAction,
                       default=bool(preset.get("skip_curate", False) or prep_off),
                       help="Skip the dHash + sharpness curation before alignment.")
        p.add_argument("--curate-preview", action="store_true",
                       help="Dry-run: report curation survivor counts per dHash "
                            "threshold + the sharpness distribution, then exit (no "
                            "reconstruction). Use to tune --curate-hash-threshold on "
                            "a real set before a long run. Needs a Python with "
                            "opencv (the panel runs it in its own).")
        p.add_argument("--skip-equalize", action=argparse.BooleanOptionalAction,
                       default=bool(preset.get("skip_equalize", False) or prep_off),
                       help="Skip cross-session exposure equalization.")
        p.add_argument("--curate-hash-threshold", type=int,
                       default=preset.get("curate_hash_threshold",
                                          cur.get("hash_threshold", 0)),
                       help="dHash Hamming distance for content-dedup clustering. "
                            "Default 0 = no dedup (blur culling still applies) - the "
                            "right default for the primary ingest path (continuous "
                            "video / single-pass captures), where near-identical "
                            "frames carry exactly the small-baseline overlap SfM "
                            "triangulates from. 5 = near-identical only; raise past "
                            "that only for redundant static photo sets, and check "
                            "the QC over-curation warning.")
        p.add_argument("--curate-sharpness-floor", type=float,
                       default=cur.get("sharpness_floor", 0.0),
                       help="Reject any frame whose Laplacian variance is below this "
                            "absolute floor (scene-dependent; prefer the percentile).")
        p.add_argument("--curate-sharpness-percentile", type=float,
                       default=preset.get("curate_sharpness_percentile",
                                          cur.get("sharpness_percentile", 0.0)),
                       help="Relative blur cutoff: drop frames below this percentile "
                            "of the set's own sharpness distribution. Default 0 = "
                            "off - a percentile cut ALWAYS removes that share of the "
                            "set, even when every frame is sharp (video frames are "
                            "already sharpest-per-window at extraction); the "
                            "median-fraction guard below handles genuinely defocused "
                            "frames.")
        p.add_argument("--curate-min-sharpness-frac", type=float,
                       default=preset.get("curate_min_sharpness_frac",
                                          cur.get("min_sharpness_fraction_of_median", 0.15)),
                       help="Median-relative blur guard: also drop frames below this "
                            "fraction of the survivor-median sharpness. Catches "
                            "catastrophically defocused frames the percentile misses. "
                            "Set 0 to disable.")
        p.add_argument("--keep-per-cluster", type=int,
                       default=preset.get("keep_per_cluster",
                                          cur.get("keep_per_cluster", 1)),
                       help="Keep top-K sharpest per dHash cluster.")
        p.add_argument("--equalize-strength", type=float,
                       default=preset.get("equalize_strength", eq.get("strength", 0.5)),
                       help="Exposure-match blend 0–1. <1 preserves each frame's "
                            "local contrast. 1.0 = full Reinhard match.")
        p.add_argument("--equalize-reference", choices=("first", "median", "global"),
                       default=preset.get("equalize_reference",
                                          eq.get("reference", "median")),
                       help="Target distribution for equalization. 'median' avoids "
                            "letting the first capture's color cast dominate.")

        gate_mode = preset.get("gate_mode", "warn")
        if gate_mode not in GATE_MODES:
            # As with the quality tier, a typo must fail: a preset that meant
            # "halt" would lose its hard stop.
            raise RunExit(2, f"error: unknown gate_mode {gate_mode!r} (from preset); "
                             f"expected {'/'.join(GATE_MODES)}.")
        p.add_argument("--gate-mode", choices=GATE_MODES, default=gate_mode)

        p.add_argument("--mesh-decimate-faces", type=int,
                       default=preset.get("mesh_decimate_faces", 0),
                       help="PyMeshLab curvature-weighted quadric decimation of the "
                            f"exported mesh to N faces (0 = off). {decimate_note}")
        p.add_argument("--mesh-remesh-pct", type=float,
                       default=preset.get("mesh_remesh_pct", 0.0),
                       help="PyMeshLab isotropic remesh of the exported mesh toward "
                            "a uniform edge length, as a percent of the bbox "
                            "diagonal (0 = off). The evenness pass before "
                            "--mesh-decimate-faces on unevenly dense scans.")
        p.add_argument("--bake-vertex-color", type=int,
                       default=preset.get("bake_vertex_color", 0),
                       help="Bake per-vertex color to an N-px texture on "
                            "auto-generated UVs (PyMeshLab; 0 = off). For "
                            "vertex-colored meshes with no texture pass.")
        p.add_argument("--mesh-lod-levels", type=int, choices=range(0, 9), metavar="N",
                       default=preset.get("mesh_lod_levels", 0),
                       help="Write a LOD chain of the final mesh beside it, N "
                            "levels in all (<name>_LOD0..N-1, each half the last's "
                            "faces, measured in the QC sidecar; PyMeshLab; 0 = "
                            "off).")

    @staticmethod
    def find_sources(args: argparse.Namespace) -> List[str]:
        """The capture folders the command line names: ``--frames-dir`` alone,
        else every subfolder of ``--input-root`` that holds images.

        Raises:
            RunExit: There is none.
        """
        if args.frames_dir:
            if not os.path.isdir(args.frames_dir):
                raise RunExit(1, f"--frames-dir does not exist: {args.frames_dir}")
            return [args.frames_dir]
        sources = Profile.discover_source_dirs(args.input_root)
        if not sources:
            raise RunExit(1, f"No image-bearing subdirs under {args.input_root}")
        return sources

    @staticmethod
    def print_sources(sources: Sequence[str]) -> None:
        """List each source folder with its image count."""
        print(f"Discovered {len(sources)} source dir(s):")
        for s in sources:
            count = sum(1 for f in os.listdir(s) if f.lower().endswith(IMAGE_EXTS))
            print(f"  - {s}  ({count} images)")

    @staticmethod
    def file_workflow(
        workflow: Callable[..., Any], args: argparse.Namespace, project_dir: str, suffix: str
    ) -> Any:
        """A *workflow* for a pass that works on files alone.

        It is made in mock mode, which keeps the engine out of this
        interpreter, and named ``<name>_<suffix>``, so its QC sidecar never
        overwrites the engine run's ``<name>_qc.json``.
        """
        return workflow(
            project_path=project_dir,
            name=f"{args.name}_{suffix}",
            mock_mode=True,
            gate_mode=args.gate_mode,
            checkpoint_each_stage=False,
        )

    @staticmethod
    def _curation_options(args: argparse.Namespace) -> Dict[str, Any]:
        """The curation knobs a run and its preview both take."""
        percentile = args.curate_sharpness_percentile
        return {
            "sharpness_floor_percentile": percentile if percentile > 0 else None,
            "min_sharpness_fraction_of_median": args.curate_min_sharpness_frac,
            "keep_per_cluster": args.keep_per_cluster,
        }

    @staticmethod
    def preview_curation(
        workflow: Callable[..., Any],
        args: argparse.Namespace,
        project_dir: str,
        sources: Sequence[str],
    ) -> None:
        """``--curate-preview``: report what curation would keep, over the
        standard thresholds, the user's own and 0 (no dedup)."""
        wf = SfmRunCli.file_workflow(workflow, args, project_dir, "prep")
        wf.preview_curation(
            sources,
            hash_thresholds=sorted({0, 5, 8, 10, 12, 15, args.curate_hash_threshold}),
            **SfmRunCli._curation_options(args),
        )
        wf.finalize_run(success=True)

    @staticmethod
    def run_prep_stages(
        wf: Any, args: argparse.Namespace, sources: Sequence[str]
    ) -> List[str]:
        """Curate, then equalize, *sources* as the command line asks.

        The stages pass the frames through with a warning where cv2 is missing,
        so this is safe in any interpreter.

        Returns:
            The source folders to use from here on.
        """
        if not args.skip_curate:
            sources = wf.curate_input_set(
                sources,
                hash_threshold=args.curate_hash_threshold,
                sharpness_floor=args.curate_sharpness_floor,
                **SfmRunCli._curation_options(args),
            )
        if not args.skip_equalize and len(sources) > 1:
            sources = wf.equalize_exposures(
                sources,
                strength=args.equalize_strength,
                reference_strategy=args.equalize_reference,
            )
        elif not args.skip_equalize:
            print(
                "[equalize] skipped: single capture - cross-set exposure matching "
                "needs >=2 captures; re-encoding a lone set only risks SfM feature "
                "quality for no benefit (the engine balances color itself)."
            )
        return sources

    @staticmethod
    def mesh_options(args: argparse.Namespace) -> Dict[str, Any]:
        """The mesh options as ``MeshStagesMixin.run_mesh_stages`` takes them."""
        return {
            "remesh_target_pct": args.mesh_remesh_pct,
            "decimate_target_faces": args.mesh_decimate_faces,
            "bake_texture_size": args.bake_vertex_color,
            "lod_levels": args.mesh_lod_levels,
        }
