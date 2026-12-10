# WebXR Preview

![The room pushed from Maya to the live page, orbited, then pushed again with its door open](images/webxr_preview.gif)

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

Part of [extapps](../README.md): `extapps webxr_preview`, or tentacle's Rendering menu (**WebXR Preview**) in Maya and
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

## Reference

```python
import mayatk as mtk

preview = mtk.WebXrPreview()
preview.push(scope="visible")  # the first push opens a tab; later ones swap the model in it
preview.url                    # the localhost URL
preview.stop()                 # release the port
```

- The engine and how the page is built, channel by channel: pythontk's
  [WebXR preview reference](https://github.com/m3trik/pythontk/blob/main/docs/webxr_preview.md) (`btk.WebXrPreview`
  is the Blender twin).
