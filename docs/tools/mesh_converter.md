# Mesh Converter

![The Mesh Converter on its CAD to GLB page: a deviation, an angle, the up axis and Convert CAD Files](../images/mesh_converter.png)

<!-- help:mesh_convert -->
<!-- Generated from the panel's HELP_SPEC by m3trik/scripts/sync_tool_help.py: change the panel, never this block. -->

Convert FBX files and CAD files (STEP, IGES) to GLB (binary glTF), one or many at a time.

**FBX to GLB**

- Click **Convert FBX Files** and select the files. Each **.glb** is saved beside its FBX.
- The first run offers to download FBX2glTF.

**CAD to GLB**

- **Deviation**: how far a mesh may stand from the exact surfaces, in mm. Several (**0.005, 0.1**) make one GLB of LOD levels.
- **Angle**: the largest turn between facets on a curve: one, or one per deviation.
- **Refine to Deviation** measures each mesh and meshes a part past it again, finer.
- Click **Convert CAD Files** and select the files. Each converts into a **\_cad** folder beside it.
- The header menu's **Presets** hold Hero, Standard, Realtime and your own.
- The first run offers to install OpenCascade.

> In Maya or Blender, the header menu's **From FBX references** converts the selected references' files.
<!-- /help:mesh_convert -->

Part of [extapps](../../README.md): `extapps mesh_convert`, or tentacle's Scene menu in Maya and Blender.

## What sets it apart

- **It repairs what FBX2glTF gets wrong.** Grayscale textures keep their roughness and metallic values, and the
  file's lights arrive with the intensity glTF means.
- **It checks the result.** **Check materials** warns of a material flagged transparent whose texture is fully
  opaque, which renderers draw in the wrong order.
- **A CAD file's detail is a deviation you type.** **Deviation** is how far a mesh may stand from the exact
  surfaces, in mm; **Angle** is the largest turn between facets on a curve. Hero, Standard and Realtime are presets
  of the two, in the header menu beside your own.
- **Several deviations are its LOD levels.** `0.005, 0.1` meshes each level from the exact surfaces, not from a
  finer mesh, into one GLB of `MSFT_lod` groups, `<part>_LOD<n>`.
- **It measures what it meshes.** **Refine to Deviation** measures each mesh against its part's exact surfaces and
  meshes a part past its deviation again, finer.

## How it behaves

- **Each conversion is a page**: its settings stand over its Convert button, and the window follows the page.
- **An older `.glb` is replaced** unless **Overwrite Existing** is off.
- **A blank Deviation or Angle takes the Standard value**, which the field shows; a pin on either keeps a value
  you use again.
- **Angle takes one value for every level, or one per deviation**, in the order the deviations are typed.
- **A CAD file converts into `<name>_cad` beside it**: the GLB (named by its deviation, `<name>_0-02mm.glb`, or
  `<name>_lods.glb` for several), a mesh per part, and `<name>.cad.json`, the record of the assembly (each part's
  placements, size, part number and properties).
- **The GLB is in meters, +Y up.** STEP and IGES state no up axis, so **Up Axis** names the file's.
- **In Maya or Blender, Scene > Import > Import CAD** converts the file you pick with these settings and imports
  the GLB; its option box opens this page.

## Scripting

```python
import pythontk as ptk

ptk.MeshConvert.fbx_to_glb("C:/models/crate.fbx", overwrite=True)
ptk.MeshConvert.cad_to_glb("C:/models/pump.step", profiles=ptk.CadImport.levels([0.005, 0.1]))  # needs pythontk[cad]
ptk.MeshConvert.cad_to_glb("C:/models/pump.step", profiles=("hero", "realtime"))  # the named profiles
```

## Links

- [WebXR Preview](webxr_preview.md), which shows the GLB in a browser or a headset.
- [Scene Exporter](https://github.com/m3trik/tentacle/blob/main/docs/tools/scene_exporter.md), which checks a whole scene and exports it as GLB, FBX or USD.
