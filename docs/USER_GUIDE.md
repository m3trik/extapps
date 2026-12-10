# extapps user guide

Installing and launching the apps, desktop shortcuts, opening an app from code, and what to check when nothing opens; what each app does is on the [front page](https://github.com/m3trik/extapps#readme).

## Quick start

```bash
pip install extapps
extapps                             # a browser listing every app
extapps compositor                  # one app (python -m extapps compositor works too)
extapps --shortcut desktop          # a desktop shortcut (start_menu: the Start menu)
```

## Opening an app

The browser lists every app: search, filter by tag, and double-click to open one. The command opens no console window, and quits once its last window is closed or hidden.

## Updating and removing

`pip install --upgrade extapps` updates it, and `pip uninstall extapps` removes it. A shortcut runs the Python it was made with: after moving or upgrading that Python, make the shortcut again to refresh it.

## Shortcuts

Three ways to get a desktop or Start-menu shortcut:

- **From the browser:** its menu, *Launch from the desktop:* section, *Create desktop shortcut* / *Add to Start menu*.
- **From inside Maya or Blender (tentacle):** open the UI Browser, right-click a panel's row, *Create desktop shortcut* / *Add to Start menu*. The shortcut runs the host's own Python (`mayapy`, Blender's `python`) without opening the host.
- **From a terminal:** `extapps --shortcut desktop` (`--shortcut start_menu`: the Start menu, or the Linux applications menu). `extapps compositor --shortcut desktop` makes one that opens a single app, named "extapps Compositor".

Before writing anything, the shortcut is tried: extapps has to import in that Python as the desktop starts it, without the host's startup scripts. A shortcut into a host's Python (which has no console-free twin, unlike a python.org or venv Python's `pythonw`) opens a console window for a moment; the program closes it as it starts.

## Customizing

Each app is a self-contained subpackage (its engine, panel and Slots class) on pythontk and uitk alone, registered as a uitk external app under the `uitk.external_apps.in_process` entry points. A host opens one by name: the host imports nothing of extapps, and extapps imports no host.

- **From a uitk host:** hosts that load uitk's `ExternalAppHandler` discover the apps automatically, and `sb.handlers.external_app.launch("compositor")` opens one.
- **From Python:**

```powershell
python -c "from extapps.texture_maps.compositor import CompositorUI; CompositorUI().show(pos='screen', app_exec=True)"
```

## When something goes wrong

- **Nothing seems to happen:** a program started from the desktop has no console, so its output goes to a log: `%LOCALAPPDATA%\uitk\extapps\extapps.log` on Windows (the previous run's is `extapps.log.1`); on Linux the desktop session's journal. An uncaught error also shows in a message box.
- **No shortcut is written:** extapps does not import in that Python as the desktop starts it (it reaches the host only through `userSetup.py` or `Maya.env`), and the message says why. Install extapps into that Python with pip, or put the extapps folder on a `PYTHONPATH` saved in your user environment.
- **An app needs its application:** the Metashape workflow needs the Agisoft Metashape Python module to be importable (installed alongside Metashape itself). Substance Scripts needs an Adobe Substance 3D Painter install (auto-detected) to launch one, or your own Painter with its plugin installed (*Install in Painter*).

## Links

- **[extapps](https://github.com/m3trik/extapps#readme)**: every app and what it does.
- **[Photogrammetry tuning](https://github.com/m3trik/extapps/blob/main/docs/reference/photogrammetry_tuning.md)**: the per-engine presets the photogrammetry workflows run.
- **[Contributing](https://github.com/m3trik/extapps/blob/main/AGENTS.md)**: setup, tests and conventions.
