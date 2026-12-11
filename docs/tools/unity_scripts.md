# Unity Scripts

![Unity Scripts: the project, the script and its rows, and the log](../images/unity_scripts.png)

<!-- help:unity_scripts -->
<!-- Generated from the panel's HELP_SPEC by m3trik/scripts/sync_tool_help.py: change the panel, never this block. -->

Run built-in and your own C# editor scripts in a Unity project, each script's settings as rows here. A script runs in the editor that has the project open, as one undo step, and what it and the Console report comes back to this log.

1. Set the **Unity Project** (the folder holding Assets/) and **Install / Update Connection** from the field's menu, once per project.
2. Pick a script (**Send to Unity**, **Make Prefab**, **Reimport Folder**, or yours) and its **Source**: a **Model File**, or *from Maya or Blender* the **Current Scene**.
3. Click **Run in Unity**.

> The script list's menu copies a script to **My Scripts** to edit; your copy runs in its place, and one that does not compile never enters the project, its errors logged here.

> With Unity closed, a Source is still copied in. **Tools ▸ M3trik Scripts ▸ Pause** stops the connection.
<!-- /help:unity_scripts -->

Part of [extapps](../../README.md): `extapps unity_scripts`, or tentacle's Scene menu in Maya and Blender, where a script
that takes an asset can be given the **Current Scene**: the Scope exported by that host's Scene Exporter, as a fresh
Scene Exporter panel would export it, and copied into the project.

## What sets it apart

- **A script runs in the editor you have open.** No batch Unity and no command line: the script runs in the editor
  that has the project open, as one undo step named after it, and what it and the Console report comes back to the
  panel's log.
- **A script that does not compile never enters your project.** Unity compiles a changed script on its own first,
  into `Library/`; only one that compiles is written into `Assets/M3trikScripts`, and its compiler errors land in the
  panel's log. Should Unity close in between, it puts the project back as it was on its next open.
- **Your editor by your hand.** The connection is a small embedded package (`com.m3trik.unity-scripts`, in the
  project's `Packages/`): it works offline, needs no git and travels with the project. **Tools ▸ M3trik Scripts ▸
  Pause** stops it for that project, and an editor in batch mode serves only when started with
  `-m3trikScriptsServe`, so a build or a CI run never takes a script by accident.
- **A script compiles once per project.** It reads its rows' values by key at run time; nothing is substituted into
  its source.

## How it behaves

**Setting up a project**, once:

1. Set the **Unity Project** field to the folder holding `Assets/` and `ProjectSettings/`.
2. From the field's menu, choose **Install / Update Connection**; **Remove Connection** there takes it out again,
   with the script copies it wrote.
3. Switch to Unity: the Console says the connection is serving the project.

With Unity closed, a Source is still copied into the project and imported when it next opens; the script itself runs
only while Unity is open.

**The built-in scripts:**

| Script | Takes | What it does |
|---|---|---|
| **Send to Unity** | a model file or the scene | Imports it into `Assets/<subfolder>`, adds an instance to the open scene when it holds none (a model sent again updates its instances in place), then selects and frames it. |
| **Make Prefab** | a model file or the scene | Imports it and saves a prefab variant in `Assets/<Prefab Folder>`, which follows the model; one already there is kept, with your overrides. |
| **Reimport Folder** | nothing | Reimports everything under `Assets/<subfolder>`. |

**When something goes wrong:**

- **"Unity did not compile the script in time"**: another script in the project does not compile (Unity compiles
  nothing while one fails), or the editor's **Auto Refresh** is off (Preferences ▸ Asset Pipeline).
- **"open the project in Unity"**: no editor is serving the project; open it, or resume a paused connection.
- **A Scene Exporter check fails** while sending the scene: the panel asks the Scene Exporter's own question
  (Override All, Override, or Cancel).

## Scripting

**Copy to My Scripts** (the script list's menu) copies the selected script into `<your config folder>/scripts/unity`
to edit; yours then runs in its place, and a new `.cs` file there shows after **Refresh Templates**. A script is one C#
file whose class is named as the file, with a `[UnityScript]` static method taking `ScriptArgs` (or nothing):

```csharp
// Tag Selection: add a tag to everything selected in the open scene.
// SOURCES = ()
// Rows: __ASSETS_SUBDIR__
using M3trik.UnityScripts;
using UnityEditor;
using UnityEngine;

public static class TagSelection
{
    [UnityScript]
    public static void Run(ScriptArgs args)
    {
        foreach (GameObject go in Selection.gameObjects)
        {
            Undo.RecordObject(go, "Tag");
            go.tag = "Respawn";
        }
        args.Report($"Tagged {Selection.gameObjects.Length} object(s).");
    }
}
```

- **The header**, read without compiling: its first line is the description the log shows; `SOURCES` says what the
  script takes (`("scene", "file")` by default, one of them, or `()` for the project alone); each `__KEY__` token
  shows that row: `ASSETS_SUBDIR`, `ASSET_NAME`, `PLACE_IN_SCENE`, `FRAME_SELECTION`, `PREFAB_FOLDER`, and the host's
  `SCOPE`.
- **`ScriptArgs`**: `Asset` (the delivered file's project path, imported already, or null), `GetString`, `GetBool`,
  `GetInt`, `GetFloat`, `GetNumber` and `Has`, `Created(path)` (an asset the run made, linked in the panel),
  `Report(line)`, `CancelRequested` (check it between steps).
- **`ScriptHost`**, what the built-ins use: `LoadModel`, `Instances`, `Place` (one undo step), `Show`, `SaveVariant`,
  `EnsureFolder`, `AssetsFolder`. Record what you change (`Undo.RecordObject`, `Undo.RegisterCreatedObjectUndo`).

## Links

- [Scene Exporter](https://github.com/m3trik/tentacle/blob/main/docs/tools/scene_exporter.md), which exports the
  **Current Scene** a script is given.
