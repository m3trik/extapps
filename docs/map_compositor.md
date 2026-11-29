### Map Compositor

Part of [extapps](../README.md): `extapps compositor`. The engine is
`pythontk.MapCompositor`.

<!-- short_description_start -->
*Merges several texture sets into one, map type by map type.*
<!-- short_description_end -->

Give it the texture maps of several sets that share one UV layout, each set
painted only on its own islands, and it stacks the maps of each type (all the
Base Color maps into one Base Color, all the Roughness maps into one Roughness)
into a single set.

- **A map that shows no edges is still cut correctly.** A flat normal map or a
  mid-grey height map has the same colour inside its islands as outside them.
  The compositor finds each set's islands from the maps that do show them, and
  cuts every map of that set with the same mask. Sources painted edge to edge,
  with no background anywhere, cannot be separated, and the log says so.
- **Normal maps in both conventions.** When a set has only a DirectX normal map
  or only an OpenGL one, the other is written from it.
- **No dark rims.** Before a layer is blended, its partly transparent edge
  pixels take the map's background colour, so the dark outline many exporters
  leave around masked content does not reach the result. On a colour map whose
  soft edges are meant (feathered foliage), blend those upstream: the edge
  colour is flattened.

![Map Compositor Demo](map_compositor_demo.png)
