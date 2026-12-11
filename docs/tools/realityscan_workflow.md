# RealityScan Workflow

![The RealityScan Workflow: the project, its source frames, the run's settings and the log](../images/realityscan_workflow.png)

<!-- help:realityscan_workflow -->
<!-- Generated from the panel's HELP_SPEC by m3trik/scripts/sync_tool_help.py: change the panel, never this block. -->

Drive RealityScan photogrammetry headless from the local install — project setup, source frames, and tuning presets shared with the CLI.

1. Set a **Project Name** and a **Source** (a frames folder, or video clips to extract); an **Output Root** is optional.
2. Choose a tuning **preset** or tweak the parameters, then press **Run Workflow**.

> The rows are RealityScan's command-line knobs (quality, component floor, simplify) and the shared pre-processing; its strongest noise levers are its own GUI settings (the tuning guide).

> Needs RealityScan (found, $REALITYSCAN\_EXE or the profile's apps.realityscan\_exe). Deliverables publish to the synced output root.

> Headless: start RealityScan, sign in and enable **Workflow ▸ Real-time Assistance** (its REST server); without it a run needs an interactive desktop session.
<!-- /help:realityscan_workflow -->

Part of [extapps](../../README.md): `extapps realityscan_workflow`, or tentacle's Materials menu in Maya and Blender.

## What sets it apart

- **The frames are cleaned up first.** Near duplicates and blurred frames are dropped and exposure is evened out
  across shoots, before RealityScan starts. **Prep preview** reports what would be dropped without running anything.
- **The same stages as the Metashape panel**, so one capture can go through both and the results be compared.
- **A preset works in the panel and on the command line**, where an explicit setting always wins over it.

## How it behaves

- **Headless runs use a RealityScan you started**: signed in, with **Workflow ▸ Real-time Assistance** on. Without
  it a run needs a desktop session.
- **Projects stay on a local drive**, never in a synced folder; the finished files are copied to the synced one.
- **The strongest noise settings are RealityScan's own**, set once in its window: the
  [tuning guide](../reference/photogrammetry_tuning.md) lists them.

## Scripting

```bash
python -m extapps.photogrammetry.realityscan_workflow.run_combined --name crate --preset specular_metal
```

`--help` lists every setting.

## Links

- [Photogrammetry tuning](../reference/photogrammetry_tuning.md): the noise settings, the presets and where they
  live.
- [Metashape Workflow](metashape_workflow.md), the same for Agisoft Metashape.
