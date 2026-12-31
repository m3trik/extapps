# File Converter

![The File Converter set From FBX To GLB: its three switches, Presets and Convert](../images/mesh_converter.png)

<!-- help:mesh_convert -->
<!-- Generated from the panel's HELP_SPEC by m3trik/scripts/sync_tool_help.py: change the panel, never this block. -->

Convert files to another format, one or many.

**From and To**

- **From** is what the files are, **To** what each becomes: **FBX** to GLB; **CAD** and **USD** to GLB or FBX; **GLB** to FBX.
- Only From's settings show, with its own **Presets**.
- Each lands beside its file; CAD in a **\_cad** folder, with an assembly record.
- A first run offers what it needs.

**CAD**

- Reads STEP (.step, .stp) and IGES (.iges, .igs).
- **Deviation**: mm from the exact surfaces; several (**0.005, 0.1**) are LODs.
- **Angle**: the largest turn between facets.
- **Refine to Deviation** remeshes a part past it, finer.
- **Presets**: Hero, Standard and Realtime.

**.blend and .ma**

- Each to the other, where its toolkit is installed.
- **If Rigged**: what becomes of constraints, IK and drivers.
- An existing file is kept unless **Overwrite Existing** is on.

> In Maya or Blender, **From FBX references** (header menu) converts the selected references.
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
- **A package can add a conversion.** mayatk adds `.blend` to `.ma`, and blendertk `.ma` to `.blend`, each listed in
  From and To with its own settings ([how](#adding-a-conversion)).

## How it behaves

- **From and To, at the top, pick the conversion.** From lists what can be read, To what From's files can become.
  Only the settings that conversion uses show, and the window stands at them; Convert's tooltip names where each file
  goes and what a first run installs.
- **Presets are From's own**, in the row above Convert: CAD's built-ins are Hero, Standard and Realtime, and a preset
  you save holds only From's settings.
- **An FBX's older `.glb` is replaced** unless **Overwrite Existing** is off, and CAD, USD and GLB always replace
  theirs. **A `.ma` or `.blend` already there is kept** unless **Overwrite Existing** is on, since it may be the
  scene your file was made from.
- **A blank Deviation or Angle takes the Standard value**, which the field shows; a pin on either keeps a value
  you use again.
- **Angle takes one value for every level, or one per deviation**, in the order the deviations are typed.
- **A CAD file converts into `<name>_cad` beside it**: the GLB (named by its deviation, `<name>_0-02mm.glb`, or
  `<name>_lods.glb` for several), a mesh per part, and `<name>.cad.json`, the record of the assembly (each part's
  placements, size, part number and properties). To FBX adds `<name>_0-02mm.fbx` beside the GLB.
- **A USD or GLB file converts beside it**, as `<name>.glb` or `<name>.fbx`.
- **A `.blend` converts to a `.ma` beside it, and a `.ma` to a `.blend`**, its animation, lights, materials and rigs
  with it. **If Rigged** picks what becomes of a scene's rigs, where it has any: rebuilt as editable relationships,
  baked to keys (thinned or not), or kept as plain objects with their motion keyed. Maya writes the `.ma` and Blender
  the `.blend`, in the background, so the one that writes has to be installed, and a
  `.mb` needs Maya to read it; anything else is offered on the first run.
- **Holding Esc stops the batch.** Files already converted stay.
- **The GLB is in meters, +Y up; the FBX in centimeters, Y up.** STEP and IGES state no up axis, so **Up Axis**
  names the file's.
- **In Maya or Blender, Scene > Tools > Convert > File Converter** opens this panel, and **Scene > Import > Import
  CAD** converts the file you pick with its CAD settings and imports the GLB.

## Scripting

```python
import pythontk as ptk

ptk.MeshConvert.fbx_to_glb("C:/models/crate.fbx", overwrite=True)
ptk.MeshConvert.cad_to_glb("C:/models/pump.step", profiles=ptk.CadImport.levels([0.005, 0.1]))  # needs pythontk[cad]
ptk.MeshConvert.cad_to_glb("C:/models/pump.step", profiles=("hero", "realtime"))  # the named profiles
ptk.MeshConvert.convert("C:/models/pump.step", "fbx", cad_to_glb={"profiles": ("hero",)})  # any route, by its steps
ptk.MeshConvert.conversions().convert("C:/shots/crate.blend", "ma", blend_to_ma={"rig": "bake"})  # an added one too
```

### Adding a conversion

A package states its formats, its steps and their settings as a `ptk.ConversionTable`, and names the function that
returns it in its `pyproject.toml`. The File Converter then lists it, with nothing changed here:

```python
import pythontk as ptk


def write_stl(src, dst=None, *, progress=None, binary=True):
    ...  # write the file, and return its path


def file_conversions():
    return ptk.ConversionTable(
        {"obj": ptk.FileFormat("OBJ", (".obj",)), "stl": ptk.FileFormat("STL", (".stl",))},
        (
            ptk.ConversionStep("obj", "stl", "obj_to_stl", run=write_stl, settings=(
                {"key": "binary", "kind": "bool", "label": "Binary", "default": True, "tooltip": "Smaller files."},
            )),
        ),
    )
```

```toml
[project.entry-points."pythontk.file_conversions"]
my_package = "my_package:file_conversions"
```

## Links

- [WebXR Preview](webxr_preview.md), which shows the GLB in a browser or a headset.
- [Scene Exporter](https://github.com/m3trik/tentacle/blob/main/docs/tools/scene_exporter.md), which checks a whole scene and exports it as GLB, FBX or USD.
