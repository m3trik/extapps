# Mesh Converter

![The Mesh Converter set From FBX To GLB: its three switches, Presets and Convert](../images/mesh_converter.png)

<!-- help:mesh_convert -->
<!-- Generated from the panel's HELP_SPEC by m3trik/scripts/sync_tool_help.py: change the panel, never this block. -->

Convert mesh files, one or many.

**From and To**

- **From** is what the files are, **To** what each becomes: **FBX** to GLB; **CAD** and **USD** to GLB or FBX; **GLB** to FBX.
- Only From's settings show, with its own **Presets**.

**FBX**

- Each **.glb** lands beside its FBX; the first run offers FBX2glTF.

**CAD**

- Reads STEP (.step, .stp) and IGES (.iges, .igs).
- **Deviation**: mm from the exact surfaces; several (**0.005, 0.1**) are LODs.
- **Angle**: the largest turn between facets: one, or one per deviation.
- **Refine to Deviation** remeshes a part past it, finer.
- Each converts into a **\_cad** folder beside it, with an assembly record.
- **Presets**: Hero, Standard, Realtime and your own.
- The first run offers OpenCascade.

**USD and GLB**

- Each converts beside it; USD's first run offers usd-core.

> In Maya or Blender, the header menu's **From FBX references** converts the selected references' files.
<!-- /help:mesh_convert -->

Part of [extapps](../../README.md): `extapps mesh_convert`, or tentacle's Scene menu in Maya and Blender.

## What sets it apart

- **A CAD or USD file becomes an FBX in one step.** From and To list the routes the engine declares
  (`ptk.MeshConvert.route`): CAD and USD reach FBX through GLB, the GLB between them never left beside your files.
- **It repairs what FBX2glTF gets wrong.** Grayscale textures keep their roughness and metallic values, and the
  file's lights arrive with the intensity glTF means.
- **It checks the result.** **Check materials** warns of a material flagged transparent whose texture is fully
  opaque, which renderers draw in the wrong order.
- **A CAD file's detail is a deviation you type.** **Deviation** is how far a mesh may stand from the exact
  surfaces, in mm; **Angle** is the largest turn between facets on a curve. Hero, Standard and Realtime are presets
  of the two, above Convert beside your own.
- **Several deviations are its LOD levels.** `0.005, 0.1` meshes each level from the exact surfaces, not from a
  finer mesh, into one file of LOD groups, `<part>_LOD<n>`: `MSFT_lod` in a GLB, an LodGroup in an FBX.
- **It measures what it meshes.** **Refine to Deviation** measures each mesh against its part's exact surfaces and
  meshes a part past its deviation again, finer.

## How it behaves

- **From and To, at the top, pick the conversion.** From lists what the engine reads, To what From's files can
  become (`ptk.MeshConvert.sources()`, `targets()`), so a route the engine adds shows here. Only From's settings
  show, and the window stands at them; Convert's tooltip names where each file goes and what a first run installs.
- **Presets are From's own**, in the row above Convert: CAD's built-ins are Hero, Standard and Realtime, and a preset
  you save holds only From's settings.
- **An FBX's older `.glb` is replaced** unless **Overwrite Existing** is off; every other route replaces its file.
- **A blank Deviation or Angle takes the Standard value**, which the field shows; a pin on either keeps a value
  you use again.
- **Angle takes one value for every level, or one per deviation**, in the order the deviations are typed.
- **A CAD file converts into `<name>_cad` beside it**: the GLB (named by its deviation, `<name>_0-02mm.glb`, or
  `<name>_lods.glb` for several), a mesh per part, and `<name>.cad.json`, the record of the assembly (each part's
  placements, size, part number and properties). To FBX adds `<name>_0-02mm.fbx` beside the GLB.
- **A USD or GLB file converts beside it**, as `<name>.glb` or `<name>.fbx`.
- **The GLB is in meters, +Y up; the FBX in centimeters, Y up.** STEP and IGES state no up axis, so **Up Axis**
  names the file's.
- **In Maya or Blender, Scene > Tools > Convert > Mesh Converter** opens this panel, and **Scene > Import > Import
  CAD** converts the file you pick with its CAD settings and imports the GLB.

## Scripting

```python
import pythontk as ptk

ptk.MeshConvert.fbx_to_glb("C:/models/crate.fbx", overwrite=True)
ptk.MeshConvert.cad_to_glb("C:/models/pump.step", profiles=ptk.CadImport.levels([0.005, 0.1]))  # needs pythontk[cad]
ptk.MeshConvert.cad_to_glb("C:/models/pump.step", profiles=("hero", "realtime"))  # the named profiles
ptk.MeshConvert.convert("C:/models/pump.step", "fbx", cad_to_glb={"profiles": ("hero",)})  # any route, by its steps
```

## Links

- [WebXR Preview](webxr_preview.md), which shows the GLB in a browser or a headset.
- [Scene Exporter](https://github.com/m3trik/tentacle/blob/main/docs/tools/scene_exporter.md), which checks a whole scene and exports it as GLB, FBX or USD.
