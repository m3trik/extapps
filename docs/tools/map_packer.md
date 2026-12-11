# Map Packer

![The Map Packer: a preset, the map each of the four channels holds, and the output's format and name](../images/map_packer.png)

<!-- help:packer -->
<!-- Generated from the panel's HELP_SPEC by m3trik/scripts/sync_tool_help.py: change the panel, never this block. -->

Pack grayscale maps into one texture's channels, or split a packed texture back into its maps.

1. Set **Mode**, then pick a **Preset** or choose the map each channel holds.
2. Click **Pack** (or **Unpack**) and select the textures; several sets can go in one run.

> **Missing Maps** decides what a set with a map missing does: it is skipped, or packed anyway.
<!-- /help:packer -->

Part of [extapps](../../README.md): `extapps packer`, or tentacle's Materials menu in Maya and Blender.

## What sets it apart

- **Many sets in one run.** Select every texture at once: they are grouped into sets by file name, and each set is
  packed on its own.
- **A missing map is made where it can be.** A layout that asks for Smoothness takes it from a Roughness map, and
  so on for each pair one converts to the other.
- **One layout both ways.** The preset that packed a texture also unpacks it, each channel saved under its map's
  name.

## How it behaves

- **An incomplete set is skipped** unless **Missing Maps** says otherwise, and the console names what it lacked. Packed
  anyway, a channel with no map stores the value that changes nothing: unoccluded, matte, non-metal, opaque.
- **The result lands beside its sources**, and one is never written over.
- **No alpha map, no alpha channel.** With **A** set to None the texture is saved as RGB, which game engines
  compress smaller.
- **The shipped presets**: ORM (Unreal, glTF, Godot), MRAO, MSAO (Unity HDRP), Metallic Smoothness (Unity URP), and
  glTF's clearcoat, iridescence and transmission pairs. Save your own beside them.

## Scripting

```python
import pythontk as ptk

ptk.ImgUtils.pack_channels(
    {"R": "C:/maps/rock_AO.png", "G": "C:/maps/rock_Roughness.png", "B": "C:/maps/rock_Metallic.png"},
    output_path="C:/maps/rock_ORM.png",
)
```

## Links

- [Map Converter](map_converter.md), for a map that needs converting first.
- [Map Compositor](map_compositor.md), which merges whole texture sets.
