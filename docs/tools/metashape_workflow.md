# Metashape Workflow

![The Metashape Workflow: the project, its source frames, the run's settings and the log](../images/metashape_workflow.png)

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

Part of [extapps](../../README.md): `extapps metashape_workflow`, or tentacle's Materials menu in Maya and Blender. Runs
against Metashape's Python API when it is licensed, and falls back to a print-only mock mode otherwise.

## What sets it apart

- **Two-stage runs, so the frames are prepared where the tools are.** `metashape.exe`'s bundled Python has no cv2 or
  PIL, so curation, exposure equalization and masking run first in the panel's own Python (`run_combined
  --prep-only`, each logged to `<name>_prep_qc.json`), then Metashape runs on the prepared frames. Mesh cleanup
  (PyMeshLab) chains after it the same way (`--post-only`, `<name>_post_qc.json`).
- **One preset store for the panel and the command line.** A preset is a semantic run template (`preview`, `high`,
  `specular_metal`, or one you save) that `run_combined --preset` reads too, layered over the quality tiers: an
  explicit flag beats a preset, and a preset beats the tier's values.
- **Mock mode for development and CI.** With Metashape missing or unlicensed, the whole pipeline runs as prints
  (`MetashapeWorkflow(..., mock_mode=True)` forces it), so a run can be checked without a license.

## How it behaves

- **A real run needs a licensed Metashape Pro**, or a reachable license server, and its Python module:
  `pip install "https://download.agisoft.com/Metashape-2.2.1-cp37.cp38.cp39.cp310.cp311-none-win_amd64.whl"`.
  Frame extraction from video needs `opencv-python`.
- **Quality** (`--quality`, `balanced` by default) sets align and depth downscale and the face count: `draft` 4 and
  low, `balanced` 2 and medium, `max` 1 and high.
- **A video source is cut into frames first**, the sharpest per time window (pythontk's `FrameExtractor`); extracting
  a clip again clears its earlier frames.
- **A preset saved from the panel** lands in the user tier, where it shadows a shipped preset of the same name, and
  is offered to Metashape runs only.
- **The input reaches Metashape nearly as shot**: deduplication, the percentile cull and triage are opt-in, since each
  deletes input.

## Scripting

```python
from extapps.photogrammetry.metashape_workflow import MetashapeWorkflow

wf = MetashapeWorkflow(project_path="D:/scans/crate", name="crate",
                       progress=lambda stage, frac: print(stage))  # each stage as it starts
wf.create_chunk("Main Chunk")
wf.add_images("D:/scans/crate/frames")   # a folder (not recursive) or a list of paths
wf.align_photos(downscale=2)
wf.generate_depth_maps(downscale=2)
wf.build_model()
wf.build_texture()
wf.save_project()
wf.export_model()                         # OBJ by default; PLY, STL and FBX too
```

The mesh stages after Metashape (`refine_mesh`, `bake_vertex_color`, `clean_mesh_advanced`, `run_mesh_stages`) need
the `extapps[mesh]` extra (PyMeshLab); without it they are skipped and the QC says so. Headless, the same run is
`python -m extapps.photogrammetry.metashape_workflow.run_combined --name crate --preset specular_metal` (`--help`
lists every flag).

## Links

- [Photogrammetry tuning](../reference/photogrammetry_tuning.md): the noise levers, the presets and where they live.
