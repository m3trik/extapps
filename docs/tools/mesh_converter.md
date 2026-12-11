# Mesh Converter

![The Mesh Converter and its one tool, FBX to GLB](../images/mesh_converter.png)

<!-- help:mesh_convert -->
<!-- Generated from the panel's HELP_SPEC by m3trik/scripts/sync_tool_help.py: change the panel, never this block. -->

Convert FBX files to GLB (binary glTF), one or many at a time.

1. Click **FBX to GLB** and select the files. Each **.glb** is saved beside its FBX.

> The first run offers to download FBX2glTF.

> In Maya or Blender, the header menu's **From FBX references** converts the selected references' files.
<!-- /help:mesh_convert -->

Part of [extapps](../../README.md): `extapps mesh_convert`, or tentacle's Scene menu in Maya and Blender.

## What sets it apart

- **It repairs what FBX2glTF gets wrong.** Grayscale textures keep their roughness and metallic values, and the
  file's lights arrive with the intensity glTF means.
- **It checks the result.** **Check materials** warns of a material flagged transparent whose texture is fully
  opaque, which renderers draw in the wrong order.

## How it behaves

- **Each `.glb` is saved beside its FBX**, replacing an older one unless **Overwrite existing** is off.
- **Draco compression** (off by default) makes a smaller file that takes slightly longer to open.
- **FBX2glTF** is downloaded on the first run, after you agree to it.

## Scripting

```python
import pythontk as ptk

ptk.MeshConvert.fbx_to_glb("C:/models/crate.fbx", overwrite=True)
```

## Links

- [WebXR Preview](webxr_preview.md), which shows the GLB in a browser or a headset.
- [Scene Exporter](https://github.com/m3trik/tentacle/blob/main/docs/tools/scene_exporter.md), which checks a whole scene and exports it as GLB, FBX or USD.
