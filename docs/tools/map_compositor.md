# Map Compositor

![Two texture sets on one UV layout merged into one set, map type by map type](../images/map_compositor.gif)

<!-- help:compositor -->
<!-- Generated from the panel's HELP_SPEC by m3trik/scripts/sync_tool_help.py: change the panel, never this block. -->

Merge several texture sets that share one UV layout into one set, map type by map type.

1. Set the **source**: a directory of maps, or the image files.
2. Set the **destination** directory and, if you like, a **map name**.
3. Press **Combine Maps**.

> From Substance Painter: export with the **Document channels** template and **Dilation + transparent** padding (or Dilation + default background color).
<!-- /help:compositor -->

Part of [extapps](../../README.md): `extapps compositor`.

## What sets it apart

- **A map that shows no edges is still cut correctly.** A flat normal map or a mid-gray height map has the same
  color inside its islands as outside them. The compositor finds each set's islands from the maps that do show
  them, and cuts every map of that set with the same mask. Sources painted edge to edge, with no background
  anywhere, cannot be separated, and the log says so.
- **Normal maps in both conventions.** When a set has only a DirectX normal map or only an OpenGL one, the other
  is written from it.
- **No dark rims.** Before a layer is blended, its partly transparent edge pixels take the map's background color,
  so the dark outline many exporters leave around masked content does not reach the result. On a color map whose
  soft edges are meant (feathered foliage), blend those upstream: the edge color is flattened.

## Scripting

```python
import pythontk as ptk

maps = ptk.MapFactory.sort_images_by_type(ptk.get_images("D:/painter_export"))
result = ptk.MapCompositor().process_batch(maps, "D:/combined", "crate")  # crate_Base_Color.png, ...
```

The map types it sorts by are `ptk.MapFactory`'s, read from each file name's suffix; `api.describe` gives every
call.
