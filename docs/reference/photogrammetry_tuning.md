# Photogrammetry tuning

The settings that control reconstruction quality and noise in the mesh engines (Metashape, RealityScan) and the
splat engine, and the run templates (presets) that carry them.

## Presets

A preset is an opt-in run template: a JSON file of run settings, picked with `--preset NAME` on a runner or from its
panel. With no preset a runner uses its plain defaults; `--preset none` and `--preset default` are no-ops.

- **Precedence**: an explicit flag beats a preset, and a preset beats the values `--quality` derives.
- **Per engine**: each engine (`metashape`, `realityscan`, `gaussian_splat`, `sugar`) has its own presets, since a
  Metashape setting means nothing to RealityScan. To use one template on two engines, put a copy in each, with the
  keys each engine reaches.
- **Two tiers** (a `pythontk.PresetStore`): the shipped presets in `extapps/photogrammetry/presets/<engine>/`, read
  only, under a user tier at `<user config>/uitk/extapps/photogrammetry_presets/<engine>/`, where a preset of the
  same name wins. A preset saved from a panel lands in the user tier, under its engine.
- **Keys**: an engine ignores keys it does not read; an unknown preset name is refused with the engine's list.

```powershell
python -m extapps.photogrammetry.metashape_workflow.run_combined   --name job --preset specular_metal
python -m extapps.photogrammetry.realityscan_workflow.run_combined --name job --preset specular_metal
```

A new preset is a JSON file in the engine's folder; no runner code changes:

```json
{
  "_comment": "What this capture is, and why these values.",
  "depth_filter": "moderate",
  "depth_downscale": 2
}
```

**Shipped**:

| Engine | Preset | Sets |
|:--|:--|:--|
| Metashape | `preview` | a quick coverage and alignment check before a full bake (pair it with **Align only**): `quality` draft, align and depth downscale 4, `face_count` low, `texture_size` 2048 |
| Metashape | `high` | well-textured matte subjects; slow and memory-heavy: `quality` max, downscale 1, `face_count` high, `texture_size` auto, `keypoint_limit` 60000, `tiepoint_limit` 20000 |
| Metashape | `specular_metal` | reflective or low-texture surfaces; [below](#specular_metal) |
| RealityScan | `preview`, `high` | `quality` draft, max |
| RealityScan | `specular_metal` | `mask_background` only: its other levers are GUI-only ([below](#realityscan-set-the-dials-in-the-gui)) |
| Gaussian splat | `preview`, `high` | `total_steps` 7000 at `max_resolution` 1920; `total_steps` 50000 at `sh_degree` 3 |

## Diagnosing noise

| Symptom | Cause |
|:--|:--|
| Speckle: small clusters floating in mid-air | spurious depth from specular highlights, low or repeating texture, and background with no consistent match across views |
| Ghosted, melted or doubled geometry | view-dependent appearance (reflections differ per camera) breaks the photo-consistency multi-view stereo relies on |
| Holes, or thin or missing surfaces on bright metal | blown highlights and featureless areas give no usable depth |

**Denoise the depth, not the mesh.** On a shiny or low-texture subject, raise depth filtering, mask, and tighten
the region; a higher face count on noisy depth only makes a finer mess.

## The levers

The strongest noise controls are not all on the command line: RealityScan's are set in its GUI
([below](#realityscan-set-the-dials-in-the-gui)).

| Lever | Effect | Metashape | RealityScan |
|:--|:--|:--|:--|
| **Cut the specularity at capture** (cross-polarized flash, a polarizer, matte spray, diffuse light) | removes the cause: the only true fix for shiny metal | capture | capture |
| **Mask the subject** | removes background floaters, sharpens silhouettes; the masks gate feature matching too | `--use-masks`: the `_mask` files the prep stage writes (rembg), else Metashape's own AI masking (run Generate Masks (AI) once in its GUI to download the model) | masks in the GUI |
| **A tight reconstruction region** | removes every floater outside it | GUI | GUI (the Reconstruction Region box) |
| **Depth filtering** | smooths per-pixel depth before meshing | `--depth-filter moderate` | GUI: Filtering strength High |
| **Image and depth downscale** | higher is smoother and less detailed; on specular metal downscale 1 over-fits the noise and warps the geometry, 2 is the sweet spot | `--align-downscale`, `--depth-downscale` | GUI: Image downscale factor |
| **Alignment matching** | generic preselection pairs images without camera coordinates; a raised tie point limit builds a denser, sturdier sparse cloud; together they align featureless subjects | `--generic-preselection` (on by default), `--keypoint-limit` (60000), `--tiepoint-limit` | GUI only |
| **Triage** | disables cameras below Metashape's image quality score before matching; the score follows texture, so it also drops good frames of low-texture subjects | `--triage-quality` (0, off; 0.5 when wanted) | part of alignment |
| **Minimum component size** | strips small islands; never fixes depth noise, and a high value deletes real detail: a last touch | `--clean-min-component` | `--clean-min-component` (see below) |
| **Mesh smoothing** | one light pass denoises specular geometry; high values melt detail | `--smooth-strength` | not on the CLI |
| **Exposure equalization** | reduces ghosting from exposure drift between captures | the `equalize` prep stage, on | the same stage |
| **Quality and mesh density** | higher resolves more, noise included | `--quality`, `--face-count` | `--quality` |

## specular_metal

`presets/metashape/specular_metal.json`, every key read by the Metashape runner. The values were measured on one
specular-metal set of 812 frames.

| Key | Value | Why |
|:--|:--|:--|
| `align_downscale` | 2 | aligned 90.4% of cameras against 73.8% at 1, about 12 times faster |
| `depth_downscale` | 2 | full-resolution depth over-fits the specular noise and warps the geometry |
| `depth_filter` | `moderate` | `mild`, the default, carries per-pixel depth noise into the mesh |
| `face_count` | `high` | detail is worth keeping once the depth is denoised |
| `mask_background` | `true` | the background cannot seed floaters |
| `generic_preselection` | `true` | featureless metal gives reference preselection no coordinates to pair on |
| `keypoint_limit` | 60000 | keeps more of the few features a low-texture surface yields |
| `tiepoint_limit` | 20000 | with generic preselection, reached the full 812-camera solution and a dense tie cloud |
| `smooth_strength` | 1 | one light pass for the residual depth noise |

`min_component_size` is left unset on purpose: it strips real detail and leaves the warping alone. On that set,
alignment also varied from run to run (613 to 812 cameras): re-run when it fragments badly. Curating it from 812 to
793 frames cost about 10 points of alignment, which is why the curation defaults keep every frame.

## Input pre-processing

The culling and exposure settings run before structure from motion, in both engines' runners and the panels; a
preset can set any of them. Taking frames out of a video is the panels' and the Metashape runner's (`--video`): the
RealityScan runner takes frames only.

| Key | Flag | Effect |
|:--|:--|:--|
| `curate_hash_threshold` | `--curate-hash-threshold` | near-duplicate clustering distance (dHash). 0, the default, keeps every frame, right for continuous video; raising it strips the small-baseline overlap alignment needs (keep it at 5 or less on hard captures) |
| `curate_sharpness_percentile` | `--curate-sharpness-percentile` | drops frames below this percentile of the set's sharpness. 0, off: a percentile always removes its share, sharp or not |
| `curate_min_sharpness_frac` | `--curate-min-sharpness-frac` | drops frames below this fraction of the survivors' median sharpness, which catches badly defocused frames. 0.15; 0 turns it off |
| `keep_per_cluster` | `--keep-per-cluster` | the sharpest frames kept per near-duplicate cluster |
| `equalize_strength` | `--equalize-strength` | exposure match across captures, 0 to 1, with two or more captures; one transform per capture, so lighting within a capture survives |
| `equalize_reference` | `--equalize-reference` | the target: `first`, `median` or `global` |
| `video_window_sec` | `--video-window-sec` (Metashape runner) | the window the sharpest frame is taken from in a video: 1.0 for a slow orbit, 0.25 to 0.5 for fast handheld moves. A new extraction clears the clip's earlier frames first |

**With no preset, input reaches the engine nearly as shot**: only the sharpness guard runs, plus gentle equalization
across several captures. Deduplication, the percentile cut, triage, camera pose deduplication and Metashape's
`calibrateColors` are opt-in, since each deletes or changes input.

**Metashape's prep runs in two processes.** The Python bundled with `metashape.exe` has no cv2 or PIL, so the panel
first runs `run_combined --prep-only` in its own Python (curation, equalization, and the rembg masks when masking is
on), then `metashape.exe -r` on the prepared frames with `--skip-curate --skip-equalize`. The prep's QC lands in
`<name>_prep_qc.json`. Run headless, do the same by hand: `--prep-only` in a virtual environment, then the Metashape
run on the folder it prints. A script that drives `MetashapeConnection` directly runs inside `metashape.exe` and
skips the prep (its QC says `fallback: cv2_missing`). RealityScan runs in the panel's Python, so its prep runs in
process. Both image panels offer **Prep preview** (`--curate-preview`): the survivors per deduplication
threshold and the sharpness distribution, with no engine run and no frame copied; its figures are
kept in `<name>_prep_qc.json`.

## RealityScan: set the dials in the GUI

RealityScan has no Python API, and its command line ignores the alignment and reconstruction settings. Set these
once in its GUI (they persist per project), then run the pipeline through the runner or RSNode:

1. **Reconstruction Region**: a tight box around the subject, the biggest single win against floaters.
2. **Reconstruction Settings ▸ Filtering strength**: High, or Ultra if detail allows. Medium leaves specular speckle.
3. **Image downscale factor**: 2 for depth on noisy specular subjects, before trying 1.
4. **Masks**: per-image masks, the background excluded. RealityScan reads a mask beside its image, by the
   image's full file name (`DSC_0001.jpg.mask.png`); the runner's mask import does not copy them.

`--clean-min-component N` passes `-setMinComponentSize` a triangle floor, but RealityCapture's command-line docs
describe that command as a camera count per alignment component: compare both on a live run before relying on it.
The runner records the texture size asked for and notes the GUI-only settings in the QC sidecar; it does not apply
them.

**The QC report template.** `realityscan_workflow/qc_report_template.html` is the include-free template
RealityScan's `-exportReport` renders (the stock templates fail headless). It emits a compact `<qc>` XML that the
runner parses for the aligned-camera share, component count, and mesh part and triangle counts the acceptance gates
read. A replacement template needs the parser in `_realityscan_workflow.py` checked against it.

## Links

- [Metashape Workflow](../tools/metashape_workflow.md), the panel.
- [The shipped presets](../../extapps/photogrammetry/presets/), one folder per engine.
