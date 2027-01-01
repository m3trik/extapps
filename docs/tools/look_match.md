# Look Match

![Look Match: the reference beside the mix, and a slider for each light](../images/look_match.png)

<!-- help:look_match -->
<!-- Generated from the panel's HELP_SPEC by m3trik/scripts/sync_tool_help.py: change the panel, never this block. -->

Match a scene's lighting to a reference image, by eye and region by region, from light layers baked once.

1. Open a session (the **Session** combo's option box).
2. Change the mix: type a weight, drag it with the middle button, or roll the wheel over it (Shift: finer).
3. Pick a region to see which lights own it; **Solve** or **Fit** propose weights you accept or discard.
4. **Render in WebXR** shows the real viewer, highlights included; **Save to Rig Library** hands the mix to Maya.
<!-- /help:look_match -->

Part of [extapps](../../README.md): `extapps look_match`.

## What sets it apart

- **A mix in milliseconds, not a bake.** Each light of a rig is baked once as a layer; light adds, so any mix of the
  layers, each weighted and tinted, is their sum, predicted while a weight is dragged and held up against the
  reference. Against the WebXR viewer on a production scene the preview is within about 1% on matte surfaces, and the
  line under the picture says where it cannot be.
- **Each region read as a person reads it.** A region is within tolerance or not, brighter or darker *on screen*
  (display values after the tone map: +40% reads 40% brighter), and its color off by a word, so a score names what to
  change.
- **A proposal, never a silent change.** **Solve** and **Fit** show their weights as markers beside the current ones
  and change nothing until **Accept**, one undo step; Fit stays close to where the weights are and stops at good
  enough.
- **The real viewer is the judge.** **Render in WebXR** renders the mix in the viewer the scene ships to, highlights
  included.

## How it behaves

- **Weights are drawn on a log scale**: a narrow spot may need 50 where a wide area light needs 0.1. A drag or a roll
  is one undo step. **S** solos and **M** mutes a layer in the picture without changing the mix; **F** marks what
  Fit may change.
- **Solve** proposes the weight of one layer, the region's owner, that matches the region's brightness. **Fit**
  proposes weights for the layers ticked F, scored on the selected region or all of them. Fitting color temperature
  works one light at a time: several at once trade one color for another. Any edit discards a proposal.
- **The preview is a sum; the viewer is not.** A baked reflection is normalized per texel by its lightmap, so metal
  reads 10-15% darker in the preview, and a layer's specular scale shows only in a WebXR render. The line under the
  picture also says when a WebXR frame is from an earlier mix, a layer from an older save of the scene, or the
  template GLB older than the scene.
- **Difference** shows A held against B: gray where they are the same picture, from red to yellow where A is lighter or
  of another color, from blue to cyan where it is darker. The line above it says how much differs, or the one reason for
  all of it (*all of it is 1.2 times as bright*), and its tooltip where. Magenta marks pixels that are no number.
  A reference of another shape, or with a region drawn at another place than on the render, cannot be compared pixel by
  pixel: the line says so, and red and blue then only tell which areas are brighter and darker. Nothing else gives away
  a photo or another camera: of such a reference, go by the regions.
- **A region that could not be measured** shows a dash, and its tooltip why (nothing of it is left to measure, or
  the render or the reference holds a pixel in it that is no number). **Solve** and **Fit** refuse it, and name it.
- **Render in WebXR** starts a capture service of this panel's own. The first render takes minutes while the template
  loads; the service ends with the panel.
- **Update layers (N)** appears when the session names a bake worker and N layers were baked from an older save of
  the scene. It bakes them again in a Maya it starts minimized, which closes a few minutes after the last layer; the
  mix and the undo history stay.
- **Regions are edited in place**: draw a rectangle, an ellipse, a polygon or a line on the picture, or **Paint...**
  the reference's regions as a marker layer for any image editor and **Reload** it. Every edit is saved to the
  session's target at once and scored.
- **Save to Rig Library** writes the mix as a light rig into the library every host shares.

## Scripting

```python
import pythontk as ptk

match = ptk.LookMatch.open("session.json")
print(match.score().rows())       # what is off, region by region
match.fit(["key", "fill"])         # weights fitted to the reference
match.sheet("sheet.png")           # a comparison sheet to judge by eye
rig = match.to_rig()               # for mtk.LightRig().apply(rig)
```

The same calls run from the command line: `python -m pythontk.core_utils.engines.lighting.look_match --help`.

## Links

- [Look match](https://github.com/m3trik/pythontk/blob/main/docs/reference/look_match.md): the session file, the
  layers and how they are baked, rigs and fixtures.
- [Light Rigs](https://github.com/m3trik/tentacle/blob/main/docs/tools/light_rig.md), which applies, builds and bakes a
  saved mix in Maya.
