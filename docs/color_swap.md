### Color Swap

Part of [extapps](../README.md): `extapps color_swap`, or **Materials > Tools >
Texture Maps (files) > Color Swap** in Maya and Blender. The engine is
`pythontk.ImgUtils.swap_colors`.

<!-- short_description_start -->
*Recolours a base colour map by colour pairs, its texture kept.*
<!-- short_description_end -->

Pick a colour on the map and the colour it should become. Every pixel near the
first in hue moves to the second, and each keeps its own light and dark: a
worn green handle turns orange with every scratch, groove and speck of grime
where it was.

- **The average lands on your colour.** The pixels of a painted part are not one
  colour. The swap measures what the picked pixels are on average and scales
  each one by what takes that average to the colour you chose. A dark,
  half-saturated green asked to be orange comes out the orange you picked, not
  a dull brown.
- **Greys stay.** Pixels less saturated than **Keep greys below** (default
  0.15) are left exactly as they are: metal, a label's white, black print.
- **Swaps never chain.** Every swap reads the original map, so red to green
  beside green to orange moves the red to green and the green to orange, never
  the red on to orange.
- **From a DCC, the scene takes the result.** Opened from Maya or Blender, the
  source field's option box offers the selection's colour maps (Selected
  Objects, Materials or File Nodes), and **Use the Result in the Scene** points
  every texture that read the source at the saved result, in one undo step.

#### Steps

1. Open a map: drop it on the panel, type its path in the source field and
   press Enter, or use the field's option box (recent maps, **Choose map…**,
   the host's selections, **Open this location**). The map shows with the original left of a line and the
   swaps right of it. Drag the line to compare; the wheel zooms, the middle
   button pans, a double-click fits.
2. **Add Swap**. The new row's **Pick** is on: click the map on the colour to
   move, and it becomes the row's **From**. Double-click a swatch to choose a
   colour instead.
3. Set the row's **To**, the colour the picked pixels' average becomes, and
   its band, the degrees of hue either side of From that move with it (default
   25). Add a row for each colour.
4. **Save** writes the output field's path at the source's full size. The
   field fills with `<name>_swapped` beside the source; its option box chooses
   another place. Nothing is ever written over the source.

The header menu holds **Keep greys below**, the preview size (1024 pixels by
default: larger is sharper and slower to redraw; Save always writes the full
map) and this guide. The swaps stay between sessions.
