# Marmoset Scripts

![Marmoset Scripts: the model file, the script and its options, and the log](../images/marmoset_scripts.png)

<!-- help:marmoset_scripts -->
<!-- Generated from the panel's HELP_SPEC by m3trik/scripts/sync_tool_help.py: change the panel, never this block. -->

Run a Marmoset Toolbag script on a model file from disk: the bundled ones set the model up for look-dev, and your own run beside them. No DCC required -- each click starts a new Toolbag.

1. Pick a **Model File** (FBX, OBJ, USD, Alembic, glTF / GLB, or a mesh PLY).
2. Choose a script: **import**, **lookdev** (the default: a sky and framing too) or one of yours, and set the rows it shows.
3. Click **Run in Marmoset**.

> The list's menu copies a script to **My Scripts** to edit; your copy runs in its place. A script shows the rows its **\_\_KEY\_\_** tokens name; its **BRIDGE\_MODES** line says how it runs (send\_to: Toolbag stays open, save there; round\_trip: hidden, the files it wrote listed).

> Unlike the Marmoset Bridge, no textures are wired and nothing bakes (a bake reads a scene's Bake Source).
<!-- /help:marmoset_scripts -->

Part of [extapps](../../README.md): `extapps marmoset_scripts`. tentacle's
[Marmoset Bridge](https://github.com/m3trik/tentacle/blob/main/docs/tools/marmoset_bridge.md) runs the same scripts on a Maya or Blender scene.

## What sets it apart

- **Your scripts run beside the bundled ones.** One in **My Scripts** replaces the bundled script of its name, here
  and in the Maya and Blender bridges.
- **A script's rows come from the script.** Each `__KEY__` it names becomes a row in the panel, filled in when it
  runs.

## How it behaves

- **A run always starts a Toolbag of its own**; one you have open is left alone.
- **Files go to a temporary folder** unless **Output Dir** names one, which keeps them.

## Scripting

```python
from extapps import MarmosetScripts

MarmosetScripts().send("C:/models/crate.fbx", template="lookdev")
```

## Links

- [Marmoset Bridge](https://github.com/m3trik/tentacle/blob/main/docs/tools/marmoset_bridge.md), which also wires the scene's textures and bakes.
