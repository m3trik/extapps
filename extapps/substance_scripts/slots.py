# !/usr/bin/python
# coding=utf-8
"""Slots for the standalone Substance Scripts panel.

A DCC-agnostic sibling of the host Substance Bridge panel: both subclass uitk's
:class:`ParamPanelSlots` (script combo, parameter rows, presets, log routing),
but this one runs a script on a picked **mesh file** or a **project** instead
of a scene selection -- a standalone panel (``launcher.py``), so it runs
outside any DCC too. The engine is :class:`SubstanceScripts` (this package's
vendored Painter engine).

The scripts are the engine's: the bundled New Project, Update Mesh, Bake
Lighting to Diffuse, Bake Mesh Maps and Export Textures, and a person's own
(``ptk.ScriptTemplate.user_dir("substance")``, the folder every host's
Substance Bridge reads too), where one named like a bundled script runs in its
place. The rows only a host fills (:data:`HOST_ROWS`: its Scope, its textures,
its bake source) are not shown here.
"""

from __future__ import annotations

import os
import traceback
from pathlib import Path
from typing import List, Optional, Tuple

import pythontk as ptk
from uitk import ParamPanelSlots

from extapps import DOCS_BASE_URL
from extapps._model_file_row import ModelFileRow

from . import parameters as _params
from ._substance_scripts import SubstanceScripts

#: The rows only a host's bridge fills, because they name its scene: hidden
#: here (a script that reads one still runs, on the mesh file).
HOST_ROWS = ("SCOPE", "CARRIER", "BAKE_SOURCE_SET", "PAINTER_INCLUDE_TEXTURES", "PAINTER_TEXTURE_AFFIX")


class SubstanceScriptsSlots(ParamPanelSlots):
    """The Substance Scripts panel.

    Runs the chosen script in Painter through :class:`SubstanceScripts`, on the
    Mesh File (a script on a mesh) or a project, and follows its job there off
    the UI thread.
    """

    UI_NAME = "substance_scripts"
    UI_WIDTH = 340
    RUN_LABEL = "Run in Painter"
    RUN_TOOLTIP = "Run the chosen script in Substance Painter: on the mesh file, or on a project."
    TEMPLATE_TOOLTIP = (
        "Pick a script: New Project (from a mesh file), Update Mesh, a bake or an export on a project, or "
        "one of your own."
    )
    LOG_TOOLTIP = "Script log. Click linked paths to open them in the file explorer."
    LOG_MIN_HEIGHT = 110
    #: Saved data: the panel's presets, per script.
    PRESETS_ROOT = Path("extapps/substance_scripts")
    LOG_TAG = "substance_scripts"
    JOB_APP = "Painter"
    TRANSIENT_OUTPUT_MODES = (ptk.SEND_TO, ptk.ROUND_TRIP)
    OUTPUT_DIR_TOOLTIP = (
        "Directory a script's own files fall back to (its ``OUTPUT_DIR``).\n\n"
        "Leave blank and they go to a temp folder per run. The project itself\n"
        "is saved where Project names it, and Export Textures writes to its\n"
        "own Export Dir."
    )
    DOCS_URL = DOCS_BASE_URL + "docs/tools/substance_scripts.md"
    DOCS_LABEL = "The Substance Scripts guide"

    # Install in Painter / Uninstall from Painter: uitk's, from the engine's RPC_PLUGIN.
    HEADER_MENU_ITEMS = ParamPanelSlots.HEADER_MENU_ITEMS + (
        (
            "Cancel Script",
            "btn_cancel_script",
            "Ask Painter to stop the running script: a queued one never starts, a bake "
            "under way stops.",
            "cancel_script",
        ),
    )

    HELP_SPEC = {
        "title": "Substance Scripts",
        "body": "Run a Substance 3D Painter script, a built-in one or your own: "
        "each is a Python file Painter runs as written. No DCC required.",
        "steps": [
            "Pick a script (its description is logged) and set its rows: a <b>Mesh File</b> for <b>New "
            "Project</b> or <b>Update Mesh</b>; a project script runs on <b>Project</b>, else the open one.",
            "<b>Painter</b> picks where it runs (Auto: the Painter holding the project, else a new one); click "
            "<b>Run in Painter</b>.",
        ],
        "notes": [
            "The list's menu copies a script to <b>My Scripts</b> to edit; your copy runs in its place, and the "
            "Maya and Blender bridges list it too.",
            "<b>Your Painter</b>: <i>Install in Painter</i> (Utilities) adds the <i>substance_rpc</i> plugin; a "
            "Painter you open then runs a script only when you click Run, each step an undo entry there.",
            "Unlike the Substance Bridge, no scene is exported: the mesh file is used as it is.",
        ],
    }

    def __init__(self, switchboard, **kwargs):
        super().__init__(switchboard)
        #: What a script on a mesh runs on: this panel's analog of a DCC selection.
        self._mesh = ModelFileRow(
            self,
            label="Mesh File:",
            placeholder="(the mesh for New Project / Update Mesh)",
            tooltip="The mesh a script on a mesh runs on (FBX, OBJ, Alembic, glTF, PLY, "
            "USD): New Project makes a project from it, Update Mesh reloads it "
            "in the Painter whose project was made from it.",
            title="Select a mesh file for the script:",
            file_types=SubstanceScripts.mesh_types(),
            path=kwargs.get("mesh_path", "") or "",
        )
        self.refresh_painters()

    # ------------------------------------------------------------------
    # Required base-class hooks
    # ------------------------------------------------------------------

    @property
    def params_module(self):
        return _params.Parameters

    @property
    def template_dir(self) -> Path:
        return SubstanceScripts.TEMPLATE_DIR

    @property
    def template_dirs(self) -> Tuple[Path, ...]:
        """The engine's own folders (the person's scripts, then the bundled
        ones), so the panel reads the very file the engine runs."""
        return SubstanceScripts.template_dirs()

    #: The engine class: its ``RPC_PLUGIN`` gives the panel *Install in Painter*.
    bridge_class = SubstanceScripts

    def make_bridge(self) -> SubstanceScripts:
        return SubstanceScripts()

    def list_template_modes(self) -> List[Tuple[str, str]]:
        return SubstanceScripts.list_template_modes()

    def select_initial_template_index(self, pairs: List[Tuple[str, str]]) -> int:
        """Prefer 'new_project (send_to)', else the first entry."""
        pref = ("new_project", ptk.SEND_TO)
        return pairs.index(pref) if pref in pairs else 0

    def _relevant_param_keys(self) -> Optional[set]:
        """The script's rows but for the ones only a host fills (:data:`HOST_ROWS`)."""
        keys = super()._relevant_param_keys()
        return None if keys is None else set(keys) - set(HOST_ROWS)

    def _on_template_changed(self) -> None:
        super()._on_template_changed()
        self.refresh_painters()

    def _on_job_ended(self) -> None:
        self.refresh_painters()

    # ------------------------------------------------------------------
    # The Mesh File row
    # ------------------------------------------------------------------

    def resolved_mesh_path(self) -> str:
        return self._mesh.path

    def set_mesh_path(self, path: str) -> None:
        """Pre-fill the Mesh File field (a host hands it a file it exported)."""
        self._mesh.set_path(path)

    # ------------------------------------------------------------------
    # Painters
    # ------------------------------------------------------------------

    def refresh_painters(self) -> None:
        """The Painter row's entries: Auto, New Painter, and every running
        Painter serving the plugin, by the project it holds."""
        widget = self._param_widgets.get("PAINTER")
        if widget is not None:
            # By the Painter's id, never its row: the list is the Painters
            # running now, so a saved row would land on another one.
            widget.restore_by = "data"
            self._set_param_choices("PAINTER", SubstanceScripts.painter_choices())

    # ------------------------------------------------------------------
    # b000 -- the run
    # ------------------------------------------------------------------

    def b000(self):
        """Run the chosen script in Painter, then follow its job off the UI thread."""
        pair = self._selected_template_mode()
        if not pair:
            self.bridge.logger.warning("No script chosen. Pick one from the dropdown above.")
            return None
        template, mode = pair
        if self._job_in_flight():
            return None
        meta = SubstanceScripts.parse_template(SubstanceScripts.template_path(template))
        mesh = None
        if meta["WORKS_ON"] in ("new", "mesh"):
            mesh = self.resolved_mesh_path()
            if not mesh:
                self.bridge.logger.warning("Pick a Mesh File first (the '...' button next to it).")
                return None
            if not os.path.isfile(mesh):
                self.bridge.logger.error(f"Mesh file not found: {mesh}")
                return None

        output_dir = self.require_output_dir(mode)
        if output_dir is None:
            return None
        params = self.collect_param_values()
        label = SubstanceScripts.label(template)
        on = os.path.basename(mesh) if mesh else (params.get("PAINTER_PROJECT") or "the open project")
        self.bridge.logger.info(f"--- {label} on {on} ---")
        try:
            with self.sb.progress(text=f"Working: {label}"):
                result = self.bridge.send(
                    mesh=mesh,
                    template=template,
                    mode=ptk.SEND_TO,  # queued here; the wait below is off the UI thread
                    target=params.get("PAINTER") or "auto",
                    params=params,
                    background=self._in_background,
                    on_queued=lambda queued: self._queued(queued, label),
                    output_dir=output_dir or None,
                )
        except Exception:
            self.bridge.logger.error("Engine raised:\n" + traceback.format_exc())
            return None
        return self._queued(result, label)
