# Substance Scripts

![Substance Scripts: the script, its rows, the Painter it runs in and the log](../images/substance_scripts.png)

<!-- help:substance_scripts -->
<!-- Generated from the panel's HELP_SPEC by m3trik/scripts/sync_tool_help.py: change the panel, never this block. -->

Run a Substance 3D Painter script, a built-in one or your own: each is a Python file Painter runs as written. No DCC required.

1. Pick a script (its description is logged) and set its rows: a **Mesh File** for **New Project** or **Update Mesh**; a project script runs on **Project**, else the open one.
2. **Painter** picks where it runs (Auto: the Painter holding the project, else a new one); click **Run in Painter**.

> The list's menu copies a script to **My Scripts** to edit; your copy runs in its place, and the Maya and Blender bridges list it too.

> **Your Painter**: *Install in Painter* (Utilities) adds the *substance\_rpc* plugin; a Painter you open then runs a script only when you click Run, each step an undo entry there.

> Unlike the Substance Bridge, no scene is exported: the mesh file is used as it is.
<!-- /help:substance_scripts -->

Part of [extapps](../../README.md): `extapps substance_scripts`. The Maya and Blender **Substance Bridge** run the same
scripts on the scene, through the same engine (`SubstanceEngine`, vendored byte-identical from mayatk with its
Painter plugin, `substance_rpc`).

## What sets it apart

- **A script is a Python file Painter runs as written.** Its header, read without running it, gives its description
  and its rows; `args` hands it their values and its progress, cancel and report. Copy a built-in to edit it and yours
  runs in its place, here and in both bridges.
- **Any number of Painters, each found by its record.** Every Painter running the plugin records its port, a token
  and the project it holds (pythontk's `RpcInstances`), never a fixed port. Auto runs a script where it belongs, and a
  run refuses a project that changed under it.
- **Your Painter only by your hand.** *Install in Painter* adds the plugin, switched off from Painter's **Python**
  menu, with **Pause scripts** in its own menu. A Painter you opened runs a script only on your Run and only when it
  is not busy; its edits are in Painter's undo history, one entry per step, named for the script.
- **Safe where Painter is not.** New Project with Save When Done never saves over a file (Painter's own save replaces
  one without asking), and no save is made inside an undo entry, where it would hang Painter's next mesh reload.

## How it behaves

**The built-in scripts:**

| Script | Runs on | Does |
|---|---|---|
| New Project | a new project from the mesh | `project.create` with its mesh maps; never saves over an existing file |
| Update Mesh | the project made from the mesh | reloads it, paint kept where UVs match |
| Bake Lighting to Diffuse | a project | bakes AO (and curvature) and lays it over Base Color as layers, the AO read as data (a half darkens by a half); a re-run replaces its own layers |
| Bake Mesh Maps | a project | the ticked mesh maps, every texture set |
| Export Textures | a project | every texture set through an export preset to its Export Dir; fails when Painter writes nothing, and names its presets when the one asked for is missing (16f and 32f are float: exr, tif) |

**Which Painter Auto picks:**

- **New Project:** a Painter with no project open, else a new one.
- **Update Mesh:** the Painter whose project was made from the mesh.
- **A project script:** the Painter holding the Project row's `.spp`, else one with none open (which opens it), else a
  new one; with no Project named, the one Painter holding a project (several: you pick; none: nothing runs).

A Painter the panel launches loads the plugin from a launch root (`SUBSTANCE_PAINTER_PLUGINS_PATH`) and touches nothing
of yours; a send never installs the plugin. The plugin's server takes only local, token-bearing requests and refuses
any a web page could send.

## Scripting

```python
"""Bake Lighting to Diffuse: AO baked and laid over Base Color."""
WORKS_ON = "project"   # "new" | "mesh" | "project"
# Rows: __PAINTER_PROJECT__ __PAINTER_SAVE__ __PAINTER__
# Row: __AO_RAYS__ int 64 "AO Rays" min=1 max=256
```

The first docstring line is the description the panel logs. A `# Rows:` line shows panel rows (`__KEY__` tokens). A
`# Row:` line declares a row of the script's own: a key, a kind (`bool`, `int`, `float`, `str`, `choice`, `path`,
`file`), a default, a label and `option=value` pairs (`min`, `max`, `step`, `decimals`, `choices=a|b`, `tooltip`,
`section`, `placeholder`). In the script, `args` holds the values (`args["MESH"]`, `args.get("AO_RAYS", 64)`) and
offers `args.report(line)`, `args.progress(f, text)`, `args.check_cancel()` and `args.when_idle(fn)`: a step run once
Painter is idle again, `undo=False` for one that reads the computed stack or saves (an export, a save after a bake).
Your scripts live in `ptk.ScriptTemplate.user_dir("substance")`; a failing one logs its own traceback.

From code:

```python
from extapps import SubstanceScripts

engine = SubstanceScripts()
result = engine.send(mesh="C:/meshes/crate.fbx", template="new_project",
                     params={"PAINTER_PROJECT": "C:/projects/crate.spp", "PAINTER_SAVE": True})
status = engine.wait(result)   # {"state": "done", "report": [...], ...}
```

## Links

- [Scene Exporter](https://github.com/m3trik/tentacle/blob/main/docs/tools/scene_exporter.md), whose export the
  Maya and Blender Substance Bridge send to Painter.
