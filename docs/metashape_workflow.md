# Metashape Workflow

<!-- help:metashape_workflow -->
<!-- Generated from the panel's HELP_SPEC by m3trik/scripts/sync_tool_help.py: change the panel, never this block. -->

Drive Agisoft Metashape photogrammetry headless from the local install — project setup, source frames, run mode, and tuning presets shared with the CLI.

1. Set a **Project Name** and pick a **Source** (frames folder or video clip(s) to extract).
2. Optionally set an **Output Root** (else the profile default).
3. Pick a **Run Mode** (full / align-only / refine-only).
4. Choose a tuning **preset** (e.g. specular\_metal) and/or tweak the parameters.
5. Press **Run Workflow** and watch the log stream.

> Align-only / Refine-only stop after alignment and write only a QC report PDF + sidecar (no mesh) — a fast A/B of input prep before a multi-hour full bake. Inspect them via the header menu's 'Open Output Folder'.

> Needs Agisoft Metashape installed (auto-discovered, or set $METASHAPE\_EXE). Presets are shared with the headless run\_combined --preset.
<!-- /help:metashape_workflow -->

Part of [extapps](README.md): `extapps metashape_workflow`, or tentacle's Materials menu in Maya and Blender. Runs
against Metashape's Python API when it is licensed, and falls back to a print-only mock mode otherwise.

## What sets it apart

- **Two-stage runs, so the frames are prepared where the tools are.** `metashape.exe`'s bundled Python has no cv2 or
  PIL, so curation, exposure equalization and masking run first in the panel's own Python (`run_combined
  --prep-only`, each logged to `<name>_prep_qc.json`), then Metashape runs on the prepared frames. Mesh cleanup
  (PyMeshLab) chains after it the same way (`--post-only`, `<name>_post_qc.json`).
- **One preset store for the panel and the command line.** A preset is a semantic run template (`preview`, `high`,
  `specular_metal`, or one you save) that `run_combined --preset` reads too, layered over the quality tiers: an
  explicit flag beats a preset, and a preset beats the tier's values. Tuning guidance:
  [TUNING.md](../extapps/photogrammetry/TUNING.md).
- **Mock mode for development and CI.** With Metashape missing or unlicensed, the whole pipeline runs as prints
  (`MetashapeWorkflow(..., mock_mode=True)` forces it), so a run can be checked without a license.

## Reference

### Install

```bash
pip install extapps                            # brings in pythontk, uitk, qtpy
pip install opencv-python                      # only for frame extraction
pip install "https://download.agisoft.com/Metashape-2.2.1-cp37.cp38.cp39.cp310.cp311-none-win_amd64.whl"
```

A licensed Metashape Pro install or a reachable license server is needed for a real run.

### From code

```python
from extapps.photogrammetry.metashape_workflow import MetashapeWorkflow

wf = MetashapeWorkflow(
    project_path="path/to/project",
    name="my_project",
    progress=lambda stage, frac: print(f"→ {stage}"),  # fired at each stage start
)
wf.create_chunk("Main Chunk")
wf.add_images("path/to/images")           # directory (non-recursive) or list of paths
wf.align_photos(downscale=2)
wf.generate_depth_maps(downscale=2)
wf.build_model()
wf.build_texture()
wf.save_project()
wf.export_model()                         # default OBJ; PLY/STL/FBX also supported
```

- `MetashapeWorkflow` (`api.describe`, or `help()`): `create_chunk`, `add_images`, `align_photos`,
  `generate_depth_maps`, `build_model`, `build_texture`, `save_project`, `export_model`, and the PyMeshLab stages
  shared with the RealityScan engine (`measure_mesh`, `refine_mesh`, `bake_vertex_color`, `clean_mesh_advanced`,
  `run_mesh_stages`; the `extapps[mesh]` extra, else an honest QC skip). Module helpers: `is_metashape_available`,
  `is_license_valid`, `get_metashape_version`, `get_image_filepaths`.
- `--quality draft|balanced|max` sets align and depth downscale 4, 2 or 1 and the face count low, medium or high
  (`balanced` by default).
- Frames from video: pythontk's `FrameExtractor` (`extract_frames`, `get_video_info`).
- Presets: JSON in [`presets/metashape/`](../extapps/photogrammetry/presets/metashape/); a preset saved from the
  panel lands in the user store ([TUNING.md](../extapps/photogrammetry/TUNING.md)).
