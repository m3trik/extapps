# WebXR Preview

![The room pushed from Maya to the live page, orbited, then pushed again with its door open](../images/webxr_preview.gif)

<!-- help:webxr_preview -->
<!-- Generated from the panel's HELP_SPEC by m3trik/scripts/sync_tool_help.py: change the panel, never this block. -->

Publish a model to a live browser page and keep pushing: an open tab, a PC-tethered headset's too, swaps to each new version with no reload. On its own it previews **FBX**, **GLB** and **USD** files; opened from Maya or Blender it pushes the scene too.

1. Choose the **Source Files**, or from Maya or Blender a **Source**: Selected, Entire Scene or Visible Only.
2. Click **Push to Preview**: a tab opens the first time; after that, push and look up.

**Sharing**

- **Sharing** publishes a view-only HTTPS link anyone can open, a standalone headset too (Tailscale's tailnet-only option aside); **Off** takes it down.
- A guest can save the GLB: stop sharing when the review is over.

> A scene push is lookdev, not an export: to check an export, push the GLB it wrote.

> Closed the tab? **Open Preview Page** in the header menu brings it back.
<!-- /help:webxr_preview -->

Part of [extapps](../../README.md): `extapps webxr_preview`, or tentacle's Rendering menu (**WebXR Preview**) in Maya and
Blender, where it can push the scene.

## What sets it apart

- **Push, and the page keeps up.** An open tab polls the server and swaps each new version in with no reload,
  keeping its view, so a change is checked where it will be seen: the push in the clip, export to page, took 12 s.
- **What the page shows is what ships.** The GLB is built by the same chain as the Scene Exporter's GLB (pythontk's
  `GlbPipeline`): its materials as the scene states them, its textures as the export writes them, and the baked
  lightmaps bound to their objects (the clip: "all 31 baked objects bound").
- **A link for anyone, a headset included.** **Sharing** publishes a view-only HTTPS link through a tunnel, which a
  standalone headset's browser opens with no app installed (Tailscale's tailnet-only option instead reaches only the
  tailnet's devices); it stays up across pushes until switched off.
- **The page reads the scene.** It opens through a camera named `user_pos`, and the scripts the model asks for come
  with it: an articulated rig gets its grab and its sliders, a clip its playblast, a part per file its own switch.

## How it behaves

- **A file is previewed as it is.** An FBX or a USD runs the full GLB build (conversion, lightmaps, texture pass); a
  GLB is published exactly as authored. Several files are the parts of one scene, shown together at their authored
  places, each a switch under **View**. The **+** beside Source Files adds another scene, with its own page, server
  and link.
- **The texture rows are the Scene Exporter's own**, resolved the same way, so two panels set alike give alike
  textures. Texture File Type alone starts apart: **WebP** here, small on the wire; **Original** there.
- **Include Animation is off by default**: baking samples every frame of the scene range. A scene that declares shots
  ships its takes either way. Unchecking **Include Textures** shrinks the push but hardly speeds it: the conversion's
  cost is the animation it bakes over every node.
- **Locomotion applies at once**, without a push: a headset already in a session, a guest's included, follows within
  a second. Off, a session stays where it starts.
- **Viewer Scripts is what the page runs**: unticking a box turns it off on the next push. A GLB carrying shadow
  planes, an articulated rig or clips turns on its own script whatever the boxes say.
- **Sharing starts Off each session** (a link is a door to this machine) unless **Remember Sharing** keeps it; then
  the link opens with the first push, never with the panel. No preset carries it. Picking a provider brings the link
  up, copies it, and checks it opens from outside the way a guest's browser reaches it; a link no one else can open
  is said in red.
- **Private Link** gives every share a fresh random path, so the last link opens nothing once you share again.
  Changing it while sharing re-shares at once.
- **A still or a playblast lands beside the source file**, numbered; a scene push has no file, so the page downloads
  it.

## Scripting

```python
import mayatk as mtk

preview = mtk.WebXrPreview()   # btk.WebXrPreview in Blender
preview.push(scope="visible")  # the first push opens a tab; later ones swap the model in it
preview.url                    # the localhost URL
preview.share()                # {"url": the link to send, ...}
preview.stop()                 # release the port, and end any share
```

Without a DCC, `ptk.FilePreviewBridge().push(objects=["room.glb", "props.fbx"])` publishes files as one scene.

## Links

- [Live WebXR preview](https://github.com/m3trik/pythontk/blob/main/docs/reference/webxr_preview.md): the page, its
  headset controls, sharing, scripts, and what the GLB carries.
- [Scene Exporter](https://github.com/m3trik/tentacle/blob/main/docs/tools/scene_exporter.md), whose GLB build the
  preview shares.
