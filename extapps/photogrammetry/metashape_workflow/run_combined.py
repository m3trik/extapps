#!/usr/bin/python
# coding=utf-8
"""Driver script for multi-session combined runs.

Usage::

    python -m extapps.photogrammetry.metashape_workflow.run_combined --name my_project
    # ...or with an explicit profile:
    python -m extapps.photogrammetry.metashape_workflow.run_combined --profile /path/to/photogrammetry.json

Roots and prep defaults come from the photogrammetry **profile** (see
:mod:`extapps.photogrammetry.profile`): explicit ``--profile`` →
``$PHOTOGRAMMETRY_PROFILE`` → ``<user-config>/uitk/extapps/photogrammetry.json``
→ packaged default. Any CLI flag overrides the profile value.

Discovers immediate subdirectories of ``input-root`` as source captures,
equalizes exposures across them, then runs the full Phase 1+2+3 pipeline into
``output-root/<name>/``. Falls back to mock mode when the Metashape SDK isn't
importable so the plumbing exercises end-to-end on any environment.

``--preset NAME`` lays an opt-in run template (profile ``presets``) over the
align/depth/filter/masking defaults for difficult captures; see
``docs/reference/photogrammetry_tuning.md``.

``--prep-only`` runs ONLY the input pre-processing (curation, cross-capture
equalization, optional rembg masks) in the current interpreter and prints the
prepared dir(s) — the venv-side half of the panel's two-stage run: Metashape's
bundled Python has no cv2/PIL, so prep can never run inside ``metashape.exe
-r``; the panel's ``MetashapeRunner`` chains a ``--prep-only`` pass under its
own Python first and feeds the result to the metashape.exe stage.
"""
from __future__ import annotations

import argparse
import json
import os
import sys

# Machine-readable result line a ``--prep-only`` run prints last (parsed by the
# panel's MetashapeRunner to feed the prepared dir into the metashape.exe
# stage). Kept greppable/stable: ``PREP_RESULT_JSON={"dirs": [...], "masks": N}``.
PREP_RESULT_PREFIX = "PREP_RESULT_JSON="

if __package__ in (None, ""):
    # Executed directly as a top-level script — e.g. ``metashape.exe -r
    # run_combined.py`` inside Metashape's bundled Python (how MetashapeConnection
    # drives it headless). There is no package context, so package-relative
    # imports raise ImportError; put the package roots on sys.path and use
    # absolute imports instead. Under ``python -m`` __package__ is set, so the
    # else branch (normal relative imports) runs.
    # __file__ = <repo>/extapps/extapps/photogrammetry/metashape_workflow/run_combined.py
    # 4 dirnames up = <repo>/extapps (the dir holding the importable ``extapps``).
    _pkg_parent = os.path.dirname(
        os.path.dirname(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        )
    )
    if _pkg_parent not in sys.path:
        sys.path.insert(0, _pkg_parent)
    _sibling_pythontk = os.path.join(os.path.dirname(_pkg_parent), "pythontk")
    if os.path.isdir(_sibling_pythontk) and _sibling_pythontk not in sys.path:
        sys.path.insert(0, _sibling_pythontk)
    from extapps.photogrammetry.metashape_workflow._metashape_workflow import (
        MetashapeWorkflow,
    )
    from extapps.photogrammetry._run_cli import SfmRunCli
    from extapps.photogrammetry.prep_stages import PrepStagesMixin
else:
    from ._metashape_workflow import MetashapeWorkflow
    from .._run_cli import SfmRunCli
    from ..prep_stages import PrepStagesMixin


def _stop_after(label, mp) -> int:
    """Finish an ``--stop-after`` run: emit the QC sidecar + processing-report
    PDF and finalize. The project is persisted only when ``--save-project`` was
    given — the "no .psx unless asked" contract holds for stop-after runs too
    (and a late first save is the documented empty-``.files`` trap)."""
    if mp.save_project_enabled:
        mp.save_project()
    else:
        print("(no .psx kept - pass --save-project to keep a reopenable project)")
    mp.export_qc()  # Metashape report PDF: sparse cloud, cameras, overlap, reproj.
    sidecar = mp.finalize_run(success=True)
    print(f"\nStopped after '{label}' (--stop-after). QC sidecar: {sidecar}")
    return 0


def _mask_dir(masks_root: str, index: int, source_dir: str) -> str:
    """Per-source mask directory — index-prefixed so same-basename captures
    can't clobber each other. Single naming source of truth shared by the
    in-engine rembg fallback, the ``--prep-only`` pre-generation, and the
    pre-generated-mask import (all three must agree or masks go unfound)."""
    return os.path.join(
        masks_root, f"{index:02d}_{os.path.basename(os.path.normpath(source_dir))}"
    )


def _pregenerate_masks(sources, project_dir) -> int:
    """rembg background masks for every source dir (``--prep-only --use-masks``).

    Written to the same per-source dirs the engine-side rembg fallback uses, so
    the metashape.exe stage finds and imports them instead of re-deriving —
    the only way file masks can exist at all in the production context
    (Metashape's bundled Python has no rembg/PIL). Returns the mask count
    (0 when rembg is unavailable — the engine stage then falls back to
    Metashape's native AI masking, which needs its model downloaded)."""
    try:
        from pythontk import MaskGenerator
    except ImportError:
        print("[prep masks] pythontk MaskGenerator unavailable; skipping.")
        return 0
    gen = MaskGenerator()
    if not gen.is_available():
        print(
            "[prep masks] rembg/PIL not installed in this Python - masks left "
            "to the engine stage (native AI masking, which requires its model; "
            "`pip install rembg` here to pre-generate file masks instead)."
        )
        return 0
    masks_root = os.path.join(project_dir, "masks")
    total = 0
    for i, src in enumerate(sources):
        per_src = _mask_dir(masks_root, i, src)
        written = gen.generate_masks(src, per_src)
        total += len(written)
        print(f"[prep masks] {len(written)} mask(s) -> {per_src}")
    return total


def _run_prep_only(args, sources, project_dir) -> int:
    """``--prep-only``: run ONLY the input pre-processing (curation, cross-
    capture equalization, optional rembg masks) in *this* interpreter, then
    print the prepared source dir(s) and exit.

    This is how pre-processing actually reaches the production path: the
    panel's MetashapeRunner executes this under the panel's full Python
    (cv2/PIL available) before launching ``metashape.exe -r`` — whose bundled
    Python can never run these stages — and feeds the printed dirs into that
    second stage with ``--skip-curate --skip-equalize``. Also usable manually:
    run it in a venv, then pass the printed dir to any later metashape run.

    QC lands in its own ``<name>_prep_qc.json`` sidecar (the engine run's
    ``<name>_qc.json`` would otherwise overwrite it)."""
    mp = SfmRunCli.file_workflow(MetashapeWorkflow, args, project_dir, "prep")
    try:
        sources = SfmRunCli.run_prep_stages(mp, args, sources)
        masks = _pregenerate_masks(sources, project_dir) if args.use_masks else 0
    except Exception as e:
        print(f"\nPrep failed: {e}", file=sys.stderr)
        mp.finalize_run(success=False)
        return 1
    sidecar = mp.finalize_run(success=True)
    print(f"\nPrep done. QC sidecar: {sidecar}")
    for s in sources:
        print(f"  prepared source: {s}")
    print(PREP_RESULT_PREFIX + json.dumps({"dirs": list(sources), "masks": masks}))
    return 0


def _run_post_only(args, project_dir) -> int:
    """``--post-only``: run ONLY the PyMeshLab mesh stages on the already-
    exported model, in *this* interpreter, then exit.

    The export-side twin of ``--prep-only``: metashape.exe's bundled Python
    can never import pymeshlab, so the panel's MetashapeRunner chains this
    under the panel venv after the engine stage exports the model. Also
    usable manually against any prior run's output.

    QC lands in its own ``<name>_post_qc.json`` sidecar (the engine run's
    ``<name>_qc.json`` is already finalized by the time this runs)."""
    mp = SfmRunCli.file_workflow(MetashapeWorkflow, args, project_dir, "post")
    # The suffixed QC name shifts _default_model_path; aim at the real export.
    model_path = os.path.join(project_dir, f"{args.name}.obj")
    # The workflow above is mock-constructed purely to keep the Metashape SDK
    # out of this interpreter -- but this pass is the ONE path that does real
    # work, and MeshStagesMixin._mesh_input reads mock_mode as "a missing input
    # is expected here", downgrading it to a quiet [mock] skip. Without this
    # check a missing export runs no stage at all and still finalizes green.
    if not os.path.isfile(model_path):
        print(
            f"\n--post-only: exported model not found: {model_path}",
            file=sys.stderr,
        )
        mp.finalize_run(success=False)
        return 1
    try:
        final_mesh = mp.run_mesh_stages(
            model_path=model_path, **SfmRunCli.mesh_options(args)
        )
    except Exception as e:
        print(f"\nMesh post-processing failed: {e}", file=sys.stderr)
        mp.finalize_run(success=False)
        return 1
    sidecar = mp.finalize_run(success=True)
    print(f"\nMesh post-processing done. QC sidecar: {sidecar}")
    # Name the derived file explicitly: the stages write <stem>_clean /
    # _refined beside the export, so the deliverable is not <name>.obj.
    if final_mesh and os.path.normpath(final_mesh) != os.path.normpath(model_path):
        print(f"Final mesh: {final_mesh}")
    return 0


@SfmRunCli.entry
def main(argv=None) -> int:
    cli = SfmRunCli(
        "metashape",
        argv,
        quality_help="Reconstruction quality preset (profile default if "
                     "omitted): draft (fast) / balanced / max (highest). Sets "
                     "align+depth downscale and mesh density; explicit "
                     "--align-downscale / --depth-downscale / --face-count win.",
        preset_help="Opt-in run template from the profile's 'presets' (e.g. "
                    "specular_metal). Lays a difficult environment's tuned "
                    "knobs (align/depth downscale, depth filter, face count, "
                    "masking) over the defaults; explicit flags still win. "
                    "Omit for plain defaults. See the tuning guide.",
    )
    prof, preset = cli.profile, cli.preset
    rec = prof.get("reconstruct", {})
    # Quality preset -> per-engine knobs (1 = highest-res align/depth; HighFaceCount).
    # A --preset may override any of these specific knobs (it wins over --quality's
    # derived value but loses to an explicit per-knob flag).
    qp = {
        "draft":    {"align": 4, "depth": 4, "faces": "low"},
        "balanced": {"align": 2, "depth": 2, "faces": "medium"},
        "max":      {"align": 1, "depth": 1, "faces": "high"},
    }[cli.quality(preset.get("quality"))]
    qp = {
        "align": preset.get("align_downscale", qp["align"]),
        "depth": preset.get("depth_downscale", qp["depth"]),
        "faces": preset.get("face_count", qp["faces"]),
    }

    p = cli.parser(__doc__)
    cli.add_arguments(
        p,
        decimate_note="Runs in a Python with pymeshlab (the panel chains a "
                      "--post-only pass; inside metashape.exe it records a QC "
                      "skip).",
    )
    p.add_argument("--video", nargs="+", default=None, metavar="VIDEO",
                   help="One or more video files to extract source frames from "
                        "(sharpest-per-second) into a single frames dir, which is "
                        "then used as the sole source. The video counterpart to "
                        "--frames-dir (mutually exclusive with it). Requires "
                        "OpenCV in the running interpreter: absent in Metashape's "
                        "bundled Python, so use the UI panel (it extracts first) "
                        "or run this under a normal Python; otherwise pre-extract "
                        "and pass --frames-dir.")
    p.add_argument("--output-root", default=prof["metashape_output_root"])
    p.add_argument("--prep-only", action="store_true",
                   help="Run ONLY the input pre-processing stages (curation, "
                        "cross-capture equalization, and - with --use-masks - "
                        "rembg background masks) in THIS interpreter, print the "
                        "prepared source dir(s) as a PREP_RESULT_JSON line, and "
                        "exit. Run it under a Python with opencv - the stages "
                        "can never run inside metashape.exe's bundled Python. "
                        "The panel's runner invokes this automatically before "
                        "its metashape.exe stage; manually, feed the printed "
                        "dir to a later run via --frames-dir with "
                        "--skip-curate --skip-equalize.")
    p.add_argument("--post-only", action="store_true",
                   help="Run ONLY the PyMeshLab mesh post-processing stages "
                        "(repair, optional remesh/decimate, optional vertex-"
                        "color bake, QC gate) on the already-exported model, "
                        "in THIS interpreter, then exit. Run it under a Python "
                        "with pymeshlab - the stages can never run inside "
                        "metashape.exe's bundled Python. The panel's runner "
                        "invokes this automatically after its metashape.exe "
                        "stage exports the model.")
    p.add_argument("--dedupe-cameras", action=argparse.BooleanOptionalAction,
                   default=bool(preset.get("dedupe_cameras", False)),
                   help="Disable near-duplicate camera poses after alignment "
                        "(keeps the sharper of each pair). OPT-IN: the distance "
                        "threshold is in arbitrary chunk units, so the cull is "
                        "scale-dependent and varies run to run - and disabled "
                        "cameras are excluded from depth mapping, not just "
                        "texturing. Enable only on captures with genuinely "
                        "redundant static footage.")
    p.add_argument("--skip-refine", action=argparse.BooleanOptionalAction,
                   default=bool(preset.get("skip_refine", False)),
                   help="Skip gradual-selection alignment refinement. Refinement "
                        "is self-guarded (won't decimate sparse clouds), but this "
                        "lets you bypass it entirely.")
    p.add_argument("--stop-after", choices=("align", "refine"), default=None,
                   help="Stop after the named stage instead of running the full "
                        "depth/mesh/texture pipeline, then write the QC sidecar + "
                        "Metashape processing-report PDF (sparse cloud, camera "
                        "coverage, image-overlap, reprojection stats) and exit. "
                        "Use to A/B input-prep cheaply: alignment is where input "
                        "quality shows up, and an align-only run is minutes vs the "
                        "multi-hour full bake. 'align' = before refinement; "
                        "'refine' = after.")
    p.add_argument("--use-masks", action=argparse.BooleanOptionalAction,
                   default=bool(preset.get("mask_background", False)),
                   help="Mask the background before alignment, with Metashape "
                        "2.2's native AI masking when available, else rembg + "
                        "generateMasks (needs rembg installed), and apply the "
                        "masks at feature matching (filter_mask) so background "
                        "features can't drive the solve. A --preset with "
                        "mask_background set turns this on by default; "
                        "--no-use-masks overrides it back off.")
    p.add_argument("--save-project", action=argparse.BooleanOptionalAction,
                   default=bool(preset.get("save_project", False)),
                   help="Save a reopenable Metashape project (.psx + full .files: "
                        "sparse cloud, depth maps, model, texture) so a later run "
                        "can reopen it and re-run only the stages you want (e.g. "
                        "re-texture) without redoing alignment/depth. Default off "
                        "(deliverables only: OBJ/texture/report/QC, no .psx). The "
                        "path is established at chunk creation so the dense data "
                        "actually persists.")
    p.add_argument("--align-downscale", type=int, default=qp["align"],
                   help="Match-photos downscale (1 = full res / highest quality). "
                        "Preset-derived from --quality.")
    p.add_argument("--depth-downscale", type=int, default=qp["depth"],
                   help="Depth-map downscale (1 = Ultra). Preset-derived from --quality.")
    p.add_argument("--face-count", choices=("low", "medium", "high"),
                   default=qp["faces"],
                   help="Mesh density (Metashape FaceCount). Preset-derived from --quality.")
    p.add_argument("--depth-filter",
                   choices=("mild", "moderate", "aggressive", "none"),
                   default=preset.get("depth_filter", "mild"),
                   help="Depth-map filtering aggressiveness (Metashape FilterMode). "
                        "Default 'mild' (highest detail) reproduces per-pixel depth "
                        "noise into the mesh on specular/low-texture surfaces (e.g. "
                        "reflective metal); raise to 'moderate' to denoise the "
                        "geometry while keeping full-res depth. Independent of --quality.")
    p.add_argument(
        "--texture-size", default=preset.get("texture_size", "auto"),
        help="Texture page resolution. 'auto' (default) derives it from the "
             "source frames' long edge: next power-of-two, capped at 8192 "
             "(4532px→8192, 3840→4096, 1920→2048); multi-view bake holds ~source "
             "detail so this avoids upscaling noise. Pass an int to force a size.",
    )
    p.add_argument("--triage-quality", type=float,
                   default=preset.get("triage_quality", 0.0),
                   help="Disable cameras below this Metashape Image/quality score "
                        "(analyzeImages) before alignment - a strong cull for "
                        "genuinely messy input (0.5 is the usual value). OPT-IN "
                        "(default 0 = off): Image/quality correlates with "
                        "texture, so on low-texture / specular subjects it "
                        "disables good frames wholesale, and it stacks on top of "
                        "the curation stage's blur culling.")
    p.add_argument("--generic-preselection", action=argparse.BooleanOptionalAction,
                   default=bool(preset.get("generic_preselection", True)),
                   help="Fast low-res pairwise image preselection before "
                        "matching (Metashape's own default). The key lever to "
                        "fully align featureless / specular captures, where "
                        "reference preselection has no camera coords to work "
                        "from. On by default; --no-generic-preselection turns it "
                        "off for well-textured, geo-referenced sets.")
    p.add_argument("--keypoint-limit", type=int,
                   default=preset.get("keypoint_limit", 60000),
                   help="matchPhotos keypoint limit (features detected per "
                        "photo). Default 60000 - the verified robust-alignment "
                        "value (the tuning guide); Metashape's stock 40000 under-aligns "
                        "low-texture / specular surfaces.")
    p.add_argument("--tiepoint-limit", type=int,
                   default=preset.get("tiepoint_limit", 10000),
                   help="matchPhotos tiepoint limit (tie points kept per photo; "
                        "0 = unlimited). Higher = denser cloud + more robust "
                        "alignment on hard sets.")
    p.add_argument("--clean-min-component", type=int,
                   default=preset.get("min_component_size",
                                      rec.get("min_component_size", 100)),
                   help="Delete disconnected mesh islands smaller than N faces "
                        "(removeComponents) - the main lever against floater "
                        "'snow'. 0 disables. On specular / low-texture metal do "
                        "NOT crank this (strips real detail without fixing depth "
                        "noise). Default from the profile's "
                        "reconstruct.min_component_size (or --preset). Parity "
                        "with the RealityScan runner's flag of the same name.")
    p.add_argument("--smooth-strength", type=int,
                   default=preset.get("smooth_strength", 0),
                   help="Laplacian mesh-smoothing passes after cleanup (0 = "
                        "none). A light value (1) denoises specular geometry; "
                        "high values melt real detail.")
    p.add_argument("--close-holes", type=int,
                   default=preset.get("close_holes", 30),
                   help="Close mesh holes up to this percent of the total mesh "
                        "size (closeHoles). 0 disables.")
    p.add_argument("--calibrate-colors", action=argparse.BooleanOptionalAction,
                   default=bool(preset.get("calibrate_colors", False)),
                   help="Run Metashape's calibrateColors (incl. white balance) "
                        "before texturing. OPT-IN: with cross-capture exposure "
                        "equalization already applied to the source frames, this "
                        "stacks a second color transform into the deliverable "
                        "albedo. Enable for mixed-lighting captures that skip "
                        "equalization.")
    p.add_argument("--video-window-sec", type=float,
                   # Preset-controllable (the tuning guide lists it; panel-saved
                   # presets snapshot the widget) — a replayed preset must
                   # extract at its saved window, not silently at 1.0.
                   default=float(preset.get("video_window_sec", 1.0)),
                   help="With --video: extraction window in seconds - one "
                        "sharpest frame is kept per window. 1.0 (~1 fps) suits a "
                        "slow orbit; lower it (0.25-0.5) for fast handheld moves "
                        "so small-baseline overlap isn't starved. Default from "
                        "--preset when it carries video_window_sec.")
    p.add_argument(
        "--export-colmap", nargs="?", const="__AUTO__", default=None,
        help="Also export a COLMAP dataset (images/ + sparse/0/) for the "
             "gaussian-splat track (Brush / SuGaR). With no value, writes to "
             "<gsplat_scratch_root>/<name>_colmap. Exported right after "
             "alignment, before the long mesh stages.",
    )
    p.add_argument(
        "--colmap-max-cameras", type=int,
        default=prof.get("gsplat", {}).get("colmap_max_cameras", 0),
        help="Cap COLMAP-exported cameras to ~N (even stride). 0 = all aligned. "
             "The splat trainers (esp. SuGaR's vanilla-3DGS on an 8 GB GPU) bog "
             "down badly past a few hundred views; 300-400 is a sane cap.",
    )
    args = p.parse_args(argv)

    if args.post_only:
        # Before source resolution on purpose: a post pass needs only the
        # exported model under --output-root/--name — re-extracting video
        # frames or failing on a since-moved frames dir here would be wrong.
        project_dir = os.path.join(args.output_root, args.name)
        os.makedirs(project_dir, exist_ok=True)
        return _run_post_only(args, project_dir)

    if args.video and args.frames_dir:
        print("error: --video and --frames-dir are mutually exclusive "
              "(both name the single source capture).", file=sys.stderr)
        return 2
    if args.video:
        # Video source(s): extract frames into one dir under the project, then
        # treat that dir as the single prepared capture.
        frames_dir = os.path.join(args.output_root, args.name, "_extracted_frames")
        print(f"Extracting frames from {len(args.video)} video(s) -> {frames_dir}")
        frames = PrepStagesMixin.extract_videos_to_dir(
            args.video, frames_dir, window_sec=args.video_window_sec, log=print
        )
        if not frames:
            print("error: no frames extracted - OpenCV is unavailable in this "
                  "interpreter (Metashape's bundled Python has no cv2) or the "
                  "videos were unreadable. Pre-extract frames and pass "
                  "--frames-dir, or run under a Python with opencv installed.",
                  file=sys.stderr)
            return 1
        sources = [frames_dir]
    else:
        sources = SfmRunCli.find_sources(args)
    SfmRunCli.print_sources(sources)

    project_dir = os.path.join(args.output_root, args.name)
    os.makedirs(project_dir, exist_ok=True)

    if args.prep_only:
        return _run_prep_only(args, sources, project_dir)

    if args.curate_preview:
        SfmRunCli.preview_curation(MetashapeWorkflow, args, project_dir, sources)
        return 0

    # Resolve texture size (curation/equalize preserve resolution, so derive
    # from the original frames now). cv2/PIL may be absent in Metashape's
    # bundled Python -> derive_texture_size falls back to 8192.
    if str(args.texture_size).lower() == "auto":
        sample = PrepStagesMixin.first_image_in_dirs(sources)
        texture_size = PrepStagesMixin.derive_texture_size(sample)
        print(f"Texture size: {texture_size} (auto, from {sample})")
    else:
        texture_size = int(args.texture_size)
        print(f"Texture size: {texture_size} (explicit)")

    mp = MetashapeWorkflow(
        project_path=project_dir,
        name=args.name,
        gate_mode=args.gate_mode,
        # Checkpointing only persists a useful project when we're keeping one;
        # both are driven by --save-project (default off = no .psx at all).
        checkpoint_each_stage=args.save_project,
        save_project=args.save_project,
    )
    print(mp.get_license_info())
    if mp.mock_mode:
        print(
            "Running in MOCK MODE - Metashape SDK not importable. "
            "QC sidecar will still be written; no mesh produced."
        )

    try:
        mp.create_chunk(f"{args.name} (combined)")

        sources = SfmRunCli.run_prep_stages(mp, args, sources)

        mp.add_image_dirs(sources)

        if args.use_masks:
            # Pre-generated file masks first: a ``--prep-only`` stage (the
            # panel's venv prep, or a manual venv run) may already have written
            # rembg masks into the shared per-source dirs. Importing them is
            # deterministic and works in every context — including
            # metashape.exe -r, where neither rembg nor (without its
            # downloaded model) native AI masking is guaranteed. Otherwise:
            # Metashape 2.2+'s built-in AI masking (runs inside the SDK), then
            # the in-process rembg fallback for older SDKs / venv runs.
            masks_root = os.path.join(project_dir, "masks")
            pre_generated = [
                per_src
                for i, src in enumerate(sources)
                for per_src in [_mask_dir(masks_root, i, src)]
                if os.path.isdir(per_src)
                and any(f.lower().endswith("_mask.png") for f in os.listdir(per_src))
            ]
            if pre_generated:
                for per_src in pre_generated:
                    mp.import_masks(per_src)
            elif not mp.generate_masks_native():
                for i, src in enumerate(sources):
                    per_src = _mask_dir(masks_root, i, src)
                    out = mp.generate_masks(source_dir=src, masks_dir=per_src)
                    if out:
                        mp.import_masks(out)

        if args.triage_quality > 0:
            mp.triage_images(quality_threshold=args.triage_quality)
        else:
            print("[triage] skipped (--triage-quality 0): all cameras kept.")
        def _maybe_export_colmap() -> None:
            # COLMAP export for the splat track — right after align/refine
            # (poses are finalized; the mesh stages don't affect cameras), so
            # the dataset is ready before the multi-hour depth/model work AND
            # on --stop-after runs (align-only + splat dataset is the natural
            # cheap invocation; it used to exit without exporting).
            if args.export_colmap is None:
                return
            colmap_dir = (
                args.export_colmap
                if args.export_colmap != "__AUTO__"
                else os.path.join(prof["gsplat_scratch_root"], f"{args.name}_colmap")
            )
            mp.export_colmap(colmap_dir, max_cameras=args.colmap_max_cameras)

        mp.align_photos_with_retry(
            downscale=args.align_downscale,
            generic_preselection=args.generic_preselection,
            keypoint_limit=args.keypoint_limit,
            tiepoint_limit=args.tiepoint_limit,
            min_aligned_pct=50.0,
            # Masks must also gate feature *matching*, or background features
            # still drive the solve and the masks only affect depth maps.
            filter_mask=args.use_masks,
        )
        if args.stop_after == "align":
            _maybe_export_colmap()
            return _stop_after("align", mp)
        if not args.skip_refine:
            mp.refine_alignment()
        _maybe_export_colmap()
        if args.stop_after == "refine":
            return _stop_after("refine", mp)

        if args.dedupe_cameras:
            mp.dedupe_cameras_by_pose()
        else:
            print("[dedupe] skipped (opt-in: --dedupe-cameras).")

        if args.calibrate_colors:
            mp.calibrate_colors()
        else:
            print("[calibrate-colors] skipped (opt-in: --calibrate-colors).")
        mp.generate_depth_maps(
            downscale=args.depth_downscale, filter_mode=args.depth_filter
        )
        mp.build_model(face_count=args.face_count)
        mp.clean_mesh(
            remove_components_face_threshold=args.clean_min_component,
            close_holes_level=args.close_holes,
            smooth_strength=args.smooth_strength,
        )
        mp.build_texture(texture_size=texture_size)
        if args.save_project:
            mp.save_project()  # final save of the reopenable project
        mp.export_model()
        # PyMeshLab file-level stages: real work only in a Python that has
        # pymeshlab (direct venv runs); inside metashape.exe they record an
        # honest QC skip and the panel runner chains a --post-only venv pass.
        mp.run_mesh_stages(**SfmRunCli.mesh_options(args))
        mp.export_qc()
        sidecar = mp.finalize_run(success=True)
        print(f"\nDone. QC sidecar: {sidecar}")
        return 0
    except Exception as e:
        print(f"\nWorkflow failed: {e}", file=sys.stderr)
        mp.finalize_run(success=False)
        raise


if __name__ == "__main__":
    sys.exit(main())
