# !/usr/bin/python
# coding=utf-8
"""Driver script for multi-session combined RealityScan runs.

Usage::

    python -m extapps.photogrammetry.realityscan_workflow.run_combined --name my_project

Roots and prep defaults come from the photogrammetry **profile** (see
:mod:`extapps.photogrammetry.profile`; override with ``--profile``). ``--input-root``
defaults to the profile's input dir. ``--output-root`` defaults to the profile's
**local** scratch dir (``scratch_root/realityscan_out``): RealityScan's live multi-GB project
I/O must NOT run inside a cloud-sync folder, or the sync client and RealityScan fight over the
files (placeholder/.new churn, "file not found" on save). Publish the finished export
to the synced comparison dir afterwards.

Discovers immediate subdirectories of ``--input-root`` as source captures,
optionally curates (dHash + sharpness) and equalizes exposures across them,
then runs the full RealityScan pipeline into ``--output-root/<name>/``: align → model
at the ``--quality`` tier (draft/balanced/max → RealityScan preview/normal/high) →
clean → simplify (to fit the UV budget) → unwrap + texture → export.

Mirrors :mod:`extapps.photogrammetry.metashape_workflow.run_combined` so the two engines
take identical CLI shape — easier to A/B compare.

``--preset NAME`` lays an opt-in run template (profile ``presets``) over the
defaults for difficult captures; see ``docs/reference/photogrammetry_tuning.md`` for the templates
and the GUI-only levers RealityScan's CLI can't reach.
"""
from __future__ import annotations

import argparse
import os
import sys

if __package__ in (None, ""):
    # Executed directly as a top-level script (no package context) — package-
    # relative imports would ImportError. Put the package roots on sys.path and
    # use absolute imports. Mirrors metashape_workflow/run_combined.py; under
    # `python -m` (the normal entry) __package__ is set, so the else branch runs.
    # 4 dirnames up from this file = <repo>/extapps (holds the ``extapps`` pkg).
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
    from extapps.photogrammetry.realityscan_workflow._realityscan_workflow import (
        RealityScanWorkflow,
    )
    from extapps.photogrammetry._run_cli import SfmRunCli
    from extapps.photogrammetry.prep_stages import PrepStagesMixin
else:
    from ._realityscan_workflow import RealityScanWorkflow
    from .._run_cli import SfmRunCli
    from ..prep_stages import PrepStagesMixin


# Intermediate working dirs the prep stages write inside the project dir —
# multi-GB frame copies, not deliverables. Never published to the synced root.
_PUBLISH_EXCLUDE_DIRS = frozenset({"curated", "equalized", "logs", "masks"})


def publish_outputs(project_dir: str, publish_dir: str):
    """Copy finished deliverables from local scratch to the synced output root.

    RealityScan must work in local scratch (cloud-sync fights its live multi-GB project
    I/O), so the static post-run deliverables are published separately. Copies
    everything in ``project_dir`` EXCEPT the project file (``.rsproj`` for
    RealityScan / ``.rcproj`` for legacy RealityCapture — RealityScan working state, not
    a deliverable) and the prep-stage intermediates (``curated/`` /
    ``equalized/`` frame copies, ``masks/``, ``logs/`` — publishing those
    pushed multi-GB image trees into the cloud-sync root). Returns the item
    count copied, or ``None`` when the source and destination resolve to the
    same directory (nothing to do). Best-effort: a copy error is reported but
    doesn't fail the run (the scratch copy survives).
    """
    import shutil

    if os.path.abspath(project_dir) == os.path.abspath(publish_dir):
        return None
    try:
        os.makedirs(publish_dir, exist_ok=True)
        entries = sorted(os.listdir(project_dir))
    except OSError as e:
        # e.g. the synced share is offline/unwritable — best-effort: report and
        # return so a publish failure never turns a successful run into a
        # reported failure (the local scratch copy still has the deliverables).
        print(f"[publish] could not access {publish_dir}: {e}", file=sys.stderr)
        return 0
    count = 0
    for entry in entries:
        if entry.lower().endswith((".rsproj", ".rcproj")):
            # RealityScan writes .rsproj; legacy RealityCapture writes .rcproj.
            # Both are working state, not a deliverable — never publish either.
            continue
        src = os.path.join(project_dir, entry)
        if entry.lower() in _PUBLISH_EXCLUDE_DIRS and os.path.isdir(src):
            continue
        dst = os.path.join(publish_dir, entry)
        try:
            if os.path.isdir(src):
                shutil.copytree(src, dst, dirs_exist_ok=True)
            else:
                shutil.copy2(src, dst)
            count += 1
        except OSError as e:
            print(f"[publish] could not copy {entry}: {e}", file=sys.stderr)
    return count


@SfmRunCli.entry
def main(argv=None) -> int:
    cli = SfmRunCli(
        "realityscan",
        argv,
        quality_help="Reconstruction quality preset (profile/--preset "
                     "default if omitted): draft / balanced / max. Maps to "
                     "RealityScan's mesh preset (preview / normal / high). Ignored "
                     "with --blockout.",
        preset_help="Opt-in run template from the profile's 'presets' (e.g. "
                    "specular_metal). Lays a difficult environment's tuned "
                    "knobs over the defaults below; explicit flags still "
                    "win. Omit for plain defaults. See the tuning guide.",
    )
    prof, preset = cli.profile, cli.preset
    rec = prof.get("reconstruct", {})
    if preset.get("mask_background"):
        # RealityScan mask import isn't wired (import_masks is a stub); be explicit
        # rather than silently dropping a requested noise lever.
        print("[preset] note: mask_background is set, but RealityScan mask "
              "import is not wired here - mask the subject / set a tight "
              "reconstruction region in RealityScan's GUI (see the tuning guide).")

    p = cli.parser(__doc__)
    # The resolved tier, so a bad one fails here and not at build_model, hours in.
    p.set_defaults(quality=cli.quality(preset.get("quality")))
    cli.add_arguments(
        p,
        decimate_note="Runs inline (this interpreter is the panel venv); "
                      "distinct from --simplify, which is RealityScan-native and "
                      "pre-unwrap.",
    )
    p.add_argument(
        "--output-root", default=prof["realityscan_scratch_root"],
        help="Root for the RealityScan project + intermediate dirs. Defaults to the "
             "profile's LOCAL scratch (scratch_root/realityscan_out): RealityScan must not work "
             "in a cloud-sync folder. Publish the finished export separately.",
    )
    p.add_argument(
        "--blockout", default=None,
        help="Optional path to a low-poly mesh; when given, build_model is "
             "skipped and the texture bakes onto the imported mesh.",
    )
    p.add_argument(
        "--simplify", type=int,
        default=preset.get("simplify_target", rec.get("simplify_target", 20_000_000)),
        help="Simplify the high model to ~N triangles before unwrap so the UV "
             "atlas fits the texture budget (fixes RealityScan's 'increase maximal "
             "texture count/resolution' unwrap failure). Texture quality is "
             "unaffected. Set 0 to disable. Default from the profile's "
             "reconstruct.simplify_target (or --preset).",
    )
    p.add_argument(
        "--clean-min-component", type=int,
        default=preset.get("min_component_size", rec.get("min_component_size", 100)),
        help="Mesh-cleanup floor: delete disconnected components smaller than N "
             "triangles (RealityScan -setMinComponentSize). The main CLI-reachable lever "
             "against speckle / 'snow' floaters; a last touch, since a high value "
             "deletes real detail. Default from the profile's "
             "reconstruct.min_component_size (or --preset). 0 disables.",
    )
    p.add_argument("--save-project", action=argparse.BooleanOptionalAction,
                   default=bool(preset.get("save_project", False)),
                   help="Keep a reopenable RealityScan project (.rsproj) so a later run "
                        "can reopen it and re-run only some stages. RealityScan always "
                        "writes its project during the run (state persistence), "
                        "so by DEFAULT (off) the local .rsproj is removed after "
                        "export, leaving only the deliverables. Note: via --rsnode "
                        "the project is saved in the node's own project store "
                        "under --name and is never downloaded, so reopening it "
                        "here requires a local run (--rsnode off).")
    p.add_argument("--texture-size", default=preset.get("texture_size", "auto"),
                   help="'auto' (default) derives from source long edge (capped "
                        "8192). NOTE: RealityScan's bake size is GUI/settings-controlled, "
                        "not CLI. This is RECORDED in QC but not applied; set it "
                        "once in RealityScan's texturing settings (it persists).")
    p.add_argument("--realityscan-exe", dest="realityscan_exe", default=None,
                   help="Override the RealityScan.exe path. "
                        "Default: REALITYSCAN_EXE env or standard install.")
    p.add_argument("--rsnode", choices=("auto", "on", "off"), default="auto",
                   help="RSNode REST transport (drives a running, signed-in "
                        "RealityScan headlessly from any session): 'auto' uses it "
                        "when a node is reachable else falls back to the CLI "
                        "launcher; 'on' requires it; 'off' forces the CLI. "
                        "Env REALITYSCAN_RSNODE overrides 'auto'.")
    p.add_argument("--rsnode-url", default=None,
                   help="RSNode base URL (default REALITYSCAN_RSNODE_URL env or "
                        "http://127.0.0.1:8000).")
    p.add_argument("--publish-root", default=prof["realityscan_output_root"],
                   help="Synced output root for finished deliverables. RealityScan works "
                        "in local scratch (--output-root), then on success the "
                        "deliverables (OBJ/MTL/textures/report/QC/logs, not the "
                        ".rsproj) are copied to <publish-root>/<name>. Default: the "
                        "profile's realityscan_output_root.")
    p.add_argument("--no-publish", action="store_true",
                   help="Skip publishing deliverables to the synced output root "
                        "(leave them only in local scratch).")
    p.add_argument("--mock", action="store_true",
                   help="Force mock mode: no RealityScan subprocess fired. "
                        "Useful for validating plumbing on the real input set.")
    args = p.parse_args(argv)

    sources = SfmRunCli.find_sources(args)
    SfmRunCli.print_sources(sources)

    if str(args.texture_size).lower() == "auto":
        sample = PrepStagesMixin.first_image_in_dirs(sources)
        texture_size = PrepStagesMixin.derive_texture_size(sample)
        print(f"Texture size: {texture_size} (auto, from {sample}; "
              f"RealityScan bake size is GUI-set - recorded only)")
    else:
        texture_size = int(args.texture_size)

    project_dir = os.path.join(args.output_root, args.name)
    os.makedirs(project_dir, exist_ok=True)

    if args.curate_preview:
        SfmRunCli.preview_curation(RealityScanWorkflow, args, project_dir, sources)
        return 0

    rs = RealityScanWorkflow(
        project_path=project_dir,
        name=args.name,
        realityscan_exe=args.realityscan_exe,
        mock_mode=True if args.mock else None,
        gate_mode=args.gate_mode,
        checkpoint_each_stage=args.save_project,
        use_rsnode={"auto": None, "on": True, "off": False}[args.rsnode],
        rsnode_url=args.rsnode_url,
    )
    print(rs.get_license_info())
    if rs.mock_mode:
        reason = "forced via --mock" if args.mock else "RealityScan not found"
        print(
            f"Running in MOCK MODE ({reason}). "
            "QC sidecar will still be written; no scene produced."
        )

    try:
        rs.create_chunk(f"{args.name} (combined)")

        sources = SfmRunCli.run_prep_stages(rs, args, sources)
        rs.add_image_dirs(sources)
        rs.align_photos_with_retry(min_aligned_pct=50.0)

        if args.blockout:
            rs.import_model(args.blockout)
        else:
            # Map the unified quality preset to RealityScan's mesh preset.
            quality_preset = {"draft": "preview", "balanced": "normal", "max": "high"}
            rs.build_model(face_count=quality_preset[args.quality])
            rs.clean_mesh(remove_components_face_threshold=args.clean_min_component)
            if args.simplify and args.simplify > 0:
                rs.simplify_model(args.simplify)

        rs.build_texture(texture_size=texture_size)
        if args.save_project:
            rs.save_project()
        rs.export_model()
        # PyMeshLab file-level stages (repair -> refine/measure -> gate ->
        # optional bake). This interpreter is the panel venv, so unlike the
        # Metashape driver they run inline for real — no post-chain needed.
        rs.run_mesh_stages(**SfmRunCli.mesh_options(args))
        rs.export_qc()
        sidecar = rs.finalize_run(success=True)
        if not args.save_project:
            # RealityScan writes its .rsproj during the run for state; with save-project
            # off, drop the local project file so only the deliverables remain
            # (exports are separate files, untouched). No-op for RSNode runs,
            # where the project lives in the node session, not on local disk.
            proj = getattr(rs, "_project_file", None)
            if proj and os.path.isfile(proj):
                try:
                    os.remove(proj)
                    print(f"[save-project off] removed local project {proj}")
                except OSError as e:
                    print(f"[save-project off] could not remove {proj}: {e}")
        if not args.no_publish and not rs.mock_mode:
            publish_dir = os.path.join(args.publish_root, args.name)
            published = publish_outputs(project_dir, publish_dir)
            if published is not None:
                print(f"Published {published} deliverable item(s) -> {publish_dir}")
        print(f"\nDone. QC sidecar: {sidecar}")
        return 0
    except Exception as e:
        print(f"\nWorkflow failed: {e}", file=sys.stderr)
        rs.finalize_run(success=False)
        raise


if __name__ == "__main__":
    sys.exit(main())
