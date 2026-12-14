# Color Swap

![The key tag's green picked on the tools' map and moved to orange, every scratch and shade kept](../images/color_swap.gif)

<!-- help:color_swap -->
<!-- Generated from the panel's HELP_SPEC by m3trik/scripts/sync_tool_help.py: change the panel, never this block. -->

Recolor a base color map by color pairs, its texture kept.

1. Open a map: drop it on the map view, or type its path and press Enter.
2. **Add Swap**, then click the map on the color to move: it becomes the row's From.
3. Set the row's **To**, and drag the line on the map to compare.
4. **Save** writes the full map beside the source, which stays as it is.

> Grays stay as they are: a pixel below **Keep grays below** (the header) keeps its color.

> Opened from Maya or Blender, **Limit to Selection** keeps the swaps to the selected mesh or faces.

> To write over the source instead, disable the output field (the button beside it).
<!-- /help:color_swap -->

Part of [extapps](../../README.md): `extapps color_swap`, or tentacle's Materials menu
in Maya and Blender.

## What sets it apart

- **Each pixel keeps its light and dark.** A worn green handle turns orange with every scratch, groove and speck of
  grime where it was: the swap moves hue, never paints over.
- **The average lands on your color.** The picked pixels are measured on average, and each is scaled by what takes
  that average to the color you chose, so a dark, half-saturated green asked to be orange comes out the orange you
  picked, not a dull brown.
- **Swaps never chain.** Every swap reads the original map, so red to green beside green to orange moves the red to
  green and the green to orange, never the red on to orange.
- **A swap can stop at one mesh.** Opened from Maya or Blender, **Limit to Selection** keeps the swaps to the part
  of the map the selected mesh, or its selected faces, read: of two handles painted the same green, one turns
  orange. The part takes the padding around its UV shells with it, and its own pixels are what is measured, so its
  average still lands on your color. Faces whose UVs lie over the selection's read the same pixels: the panel says
  so, since they change too. A map placed with a repeat or an offset, or a tiled (UDIM) set, is not limited: the
  panel says why.
- **From a DCC, the scene takes the result.** Opened from Maya or Blender, the source field offers the selection's
  color maps, and **Use the Result in the Scene** points every texture that read the source at the saved result, in
  one undo step.
- **The source stays, unless you say so.** Save writes `<name>_swapped` beside the source: the output field fills with
  that name, and a field left blank writes it too. Disable the output field (the button beside it) and Save writes
  over the source instead, whole or not at all: a write that fails leaves the map as it was. The field's name is held
  until you enable it again, and the choice is kept between sessions. A scene that reads the map reads it again, with
  nothing to undo there.

## Scripting

```python
import pythontk as ptk

image, bands = ptk.ImgUtils.swap_colors(
    "tools_BaseColor.png", [{"from": "#2E7D32", "to": "#F57C00"}]  # or (r, g, b) in 0-255
)
image.save("tools_BaseColor_orange.png")
```

A pair's `width` is its hue band's half-width in degrees (30 by default). The app measures with
`ImgUtils.swap_bands` on its preview and applies with `ImgUtils.swap_hues` on the full map, so the preview and
Save share one measure. Each takes a `mask` that limits the swap to part of the map (`ImgUtils.uv_region_mask`
makes one from a mesh's UV triangles), and `ImgUtils.swap_weights` gives the pixels a swap picks as its own
result; `api.describe` gives every call.
