# Brush Splat Workflow

![The Brush Splat Workflow: the project, its COLMAP dataset, the run's settings and the log](../images/gaussian_splat_workflow.png)

<!-- help:gaussian_splat_workflow -->
<!-- Generated from the panel's HELP_SPEC by m3trik/scripts/sync_tool_help.py: change the panel, never this block. -->

Train a 3D Gaussian Splat from a COLMAP dataset with Brush, and optionally publish it to engine formats (Unity .spz / web viewer).

1. Set a **Project Name** and a **COLMAP Dir** (images/ and sparse/0/, as Metashape's --export-colmap writes them); an **Output Root** is optional.
2. Pick a **Run Mode** and a tuning **preset**, then press **Run Workflow**.

> More training steps is the quality lever that costs no VRAM on an 8-10 GB card; more gaussian growth tends to run out of memory.

> Needs Brush: where it is missing, the first run offers to download it ($BRUSH\_EXE names one of your own). Train + Publish also needs splat-transform (npm i -g @playcanvas/splat-transform).

> Brush is a viewer too: the header menu opens it empty, or on the latest trained .ply.
<!-- /help:gaussian_splat_workflow -->

Part of [extapps](../../README.md): `extapps gaussian_splat_workflow`, or tentacle's Materials menu in Maya and
Blender.

## What sets it apart

- **From dataset to engine in one run.** **Train + Publish** clears the floating debris, then writes the splat for
  Unity (`.spz`) and the web (`.sog`, with a viewer page that opens on its own).
- **It takes what Metashape gives.** The COLMAP folder is the one Metashape's `--export-colmap` writes, so a capture
  becomes a mesh and a splat from one alignment.

## How it behaves

- **Files stay on a local drive**, never in a synced folder: the checkpoints run to hundreds of megabytes.
- **A trained splat can be published again** without training it twice (`--skip-brush --input-ply`).
- **Brush installs itself.** Where it is missing, the first run offers to download it, then carries on.

## Scripting

```bash
python -m extapps.photogrammetry.gaussian_splat_workflow.run_combined --colmap-dir D:/scans/crate/colmap --name crate --publish
```

`--help` lists every setting.

## Links

- [Metashape Workflow](metashape_workflow.md), which writes the dataset.
- [Photogrammetry tuning](../reference/photogrammetry_tuning.md): the presets and where they live.
