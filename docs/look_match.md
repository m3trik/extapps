# Look Match

<!-- help:look_match -->
<!-- Generated from the panel's HELP_SPEC by m3trik/scripts/sync_tool_help.py: change the panel, never this block. -->

Match a scene's lighting to a reference image, by eye and region by region, from light layers baked once.

1. Open a session (the **Session** combo's option box).
2. Change the mix: type a weight, drag it with the middle button, or roll the wheel over it (Shift: finer).
3. Pick a region to see which lights own it; **Solve** or **Fit** propose weights you accept or discard.
4. **Render in WebXR** shows the real viewer, highlights included; **Save to Rig Library** hands the mix to Maya.
<!-- /help:look_match -->

Part of [extapps](../README.md): `extapps look_match`. A mix saved to the rig library is applied, built and baked in
Maya's **Light Rigs** panel.

## What sets it apart

- **A mix in milliseconds, not a bake.** Each light of a rig is baked once as a layer; light adds, so any mix of the
  layers, each weighted and tinted, is their sum, predicted while a weight is dragged and held up against the
  reference. Against the WebXR viewer on a production scene the preview is within about 1% on matte surfaces; where
  it cannot be (metal reads 10-15% darker), the line under the picture says so.
- **Each region read as a person reads it.** A region is within tolerance or not, brighter or darker *on screen*
  (display values after the tone map: +40% reads 40% brighter), and its color off by a word, so a score names what to
  change.
- **A proposal, never a silent change.** **Solve** and **Fit** show their weights as markers beside the current ones
  and change nothing until **Accept**, one undo step; Fit stays close to where the weights are and stops at good
  enough.
- **The real viewer is the judge.** **Render in WebXR** renders the mix in the viewer the scene ships to, highlights
  included, through a capture service of the panel's own that ends with it.

## Reference

- The engine, the session file, rigs and fixtures, how layers are baked and the command line: pythontk's
  [Look match](https://github.com/m3trik/pythontk/blob/main/docs/look_match.md).
