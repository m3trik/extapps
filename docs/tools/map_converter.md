# Map Converter

![The Map Converter: the conversions, Optimize and Flip Channels, and the color and alpha packs](../images/map_converter.png)

<!-- help:converter -->
<!-- Generated from the panel's HELP_SPEC by m3trik/scripts/sync_tool_help.py: change the panel, never this block. -->

Convert and optimize texture maps in batches: DirectX and OpenGL normals, smoothness and roughness, spec/gloss to metal/rough, bump to normal.

1. Click a tool and select the maps. In Maya or Blender, the header menu's **Scope** takes them from what is selected instead.
2. Each converted map is saved beside its source.

> **Optimize** sizes maps for an engine; its options' **Dry run** reports the result and writes nothing.
<!-- /help:converter -->

Part of [extapps](../../README.md): `extapps converter`, or tentacle's Materials menu in Maya and Blender, where
**Scope** also offers the textures of what you have selected.

## What sets it apart

- **Optimize works to a delivery target.** Pick glTF, Unity, Unreal or Godot and each map gets that engine's
  container, bit depth and size ceiling; a packed map meant for another engine is left out. Less critical maps
  (roughness, AO, masks) can drop to a fraction of the size.
- **A dry run shows the real size.** Each map is encoded, and its size before and after reported to the console, with
  nothing written.
- **It reads each map's type from its file name**, the selected files read together as sets, so a mixed selection
  converts only what the button is for.

## How it behaves

- **Conversions are written beside the source.** Optimize can write to a folder: a bare name makes one beside each
  texture, a full path collects the whole run in one place.
- **Originals are kept**: Optimize moves each to an `old` folder, which its options can rename or turn off.
- **Nothing is lost to a name clash.** Where two maps would land on one file, the run stops before it starts and
  names them.
- **KTX2** needs Khronos's `toktx`, which the panel offers to install the first time.

## Scripting

```python
import pythontk as ptk

ptk.MapFactory.convert_normal_map_format("C:/maps/rock_Normal_DirectX.png", target_format="opengl")
ptk.MapFactory.convert_smoothness_to_roughness("C:/maps/rock_Smoothness.png")
ptk.MapOptimizer.optimize_map("C:/maps/rock_BaseColor.png", max_size=2048, output_type="png")
```

## Links

- [Map Packer](map_packer.md), which packs the converted maps into one texture.
- [Material Updater](https://github.com/m3trik/tentacle/blob/main/docs/tools/mat_updater.md), which does the same to a scene's materials and rewires them.
