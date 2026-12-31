# !/usr/bin/python
# coding=utf-8
"""Slots for the RealityScan Workflow panel.

A thin :class:`~extapps.photogrammetry._panel_slots.PhotogrammetryPanelSlots`
subclass sharing the photogrammetry-panel scaffolding with the Metashape panel
(Project-Name row, frames Source row via :class:`FramesSourceMixin`, run-mode
combo, semantic presets, header menu, async log-streaming ``b000``). It
**discovers the local RealityScan install and drives the
headless pipeline** (``run_combined.py``) through it
via :class:`RealityScanRunner`.

Presets are engine-scoped (``presets/realityscan/``) and shared with the CLI: a
preset saved here is a RealityScan preset, picked up by ``run_combined --preset``
and never shown in another engine's list.
"""
from __future__ import annotations

from pathlib import Path
from typing import List, Tuple

from extapps import DOCS_BASE_URL

from .._panel_slots import FramesSourceMixin, PhotogrammetryPanelSlots
from ..profile import Profile
from . import parameters as _params
from ._realityscan_runner import RealityScanRunner

# RealityScan has no --stop-after; besides the full pipeline it offers only
# the shared curation-preview dry-run (its runner executes in the panel's own
# Python, so --curate-preview just works — no Metashape-style venv chaining).
_RUN_MODES: List[Tuple[str, str]] = [
    ("Full pipeline", ""),
    ("Prep preview", PhotogrammetryPanelSlots.PREP_PREVIEW_MODE),
]


class RealityscanWorkflowSlots(FramesSourceMixin, PhotogrammetryPanelSlots):
    """The RealityScan Workflow panel.

    Note the class name casing — Switchboard resolves a UI's slots by
    title-casing each underscore part of the UI base name
    (``realityscan_workflow`` -> ``RealityscanWorkflow`` + ``Slots``), so the
    class must be ``Realityscan...`` (lowercase 's'), not ``RealityScan...``.
    """

    HELP_SPEC = {
        "title": "RealityScan Workflow",
        "body": (
            "Drive RealityScan photogrammetry headless from the local install: project setup, source frames, and "
            "tuning presets shared with the CLI."
        ),
        "steps": [
            "Set a <b>Project Name</b> and a <b>Source</b> (a frames folder, or video clips to extract); an "
            "<b>Output Root</b> is optional.",
            "Choose a tuning <b>preset</b> or tweak the parameters, then press <b>Run Workflow</b>.",
        ],
        "notes": [
            "The rows are RealityScan's command-line knobs (quality, component floor, simplify) and the shared "
            "pre-processing; its strongest noise levers are its own GUI settings (the tuning guide).",
            "Needs RealityScan (found, $REALITYSCAN_EXE or the profile's apps.realityscan_exe). Deliverables "
            "publish to the synced output root.",
            "Headless: start RealityScan, sign in and enable <b>Workflow ▸ Real-time Assistance</b> (its REST "
            "server); without it a run needs an interactive desktop session.",
        ],
    }

    UI_NAME = "realityscan_workflow"
    RUN_TOOLTIP = "Run the RealityScan pipeline headless in the local install."
    TEMPLATE_TOOLTIP = "Pipeline run mode."
    DOCS_URL = DOCS_BASE_URL + "docs/tools/realityscan_workflow.md"
    DOCS_LABEL = "The RealityScan Workflow guide"
    LOG_TAG = "realityscan_workflow"

    ENGINE_LABEL = "RealityScan"
    PRESET_ENGINE = "realityscan"
    MISSING_ENGINE_MESSAGE = (
        "RealityScan not found. Point the panel at an install "
        "by any of: set $REALITYSCAN_EXE, set 'apps.realityscan_exe' in the photogrammetry "
        "profile, or install it to the standard location."
    )
    NAME_PLACEHOLDER = "(basename for the .rsproj project + outputs)"
    NAME_TOOLTIP = "Project basename (--name). Outputs land in <output-root>/<name>/."
    MODE_DESC = {
        "": "Full pipeline: align → mesh → texture → export → publish.",
        PhotogrammetryPanelSlots.PREP_PREVIEW_MODE:
            "Prep preview: dry-run the input curation (survivor counts per "
            "dedup threshold + the sharpness distribution). No RealityScan "
            "launch, no files written; use it to tune the pre-processing "
            "knobs before a run.",
    }
    OUTPUT_FOLDER_TOOLTIP = (
        "Open <output-root>/<name>/: the exported mesh/texture, QC report, and "
        "sidecar land here."
    )

    REQUIRE_OUTPUT_DIR = True
    OUTPUT_DIR_LABEL = "Output Root:"
    OUTPUT_DIR_PLACEHOLDER = "(defaults to the profile's RealityScan scratch root)"
    OUTPUT_DIR_TOOLTIP = (
        "Local scratch root the project is written under as <output-root>/<name>/ "
        "(--output-root). RealityScan's live project I/O must NOT run in a "
        "cloud-sync folder; deliverables are published to the synced root "
        "afterward. Leave blank for the profile's realityscan_scratch_root."
    )

    # ------------------------------------------------------------------ hooks
    @property
    def params_module(self):
        return _params.Parameters

    @property
    def template_dir(self) -> Path:
        return Path(__file__).parent

    def make_bridge(self) -> RealityScanRunner:
        return RealityScanRunner()

    def _log_extra_availability(self) -> None:
        """State the RSNode requirement at panel open — the instructions, not a
        live probe.

        Unlike Metashape (driven headless via ``metashape.exe -r``), RealityScan's
        CLI launcher is window-station + sign-in gated and can't process in a
        non-interactive / SSH session — the reliable headless transport is RSNode,
        which needs RealityScan **launched, signed in, with Real-time Assistance
        enabled**. That's the common "it won't connect" case, so surface the fix
        up front. (No network probe here: a socket call in panel construction
        would stall opening the panel for up to the connect timeout; actual
        reachability is reported when a run dispatches via ``--rsnode auto``.)
        """
        self.bridge.logger.info(
            "Headless runs drive RealityScan through its RSNode REST bridge. If a "
            "run can't connect, launch RealityScan, sign in, and enable Workflow ▸ "
            "Real-time Assistance: the CLI fallback works only in an interactive "
            "desktop session. A node on another host answers only on its own "
            "localhost: tunnel to it (ssh -L 8000:127.0.0.1:8000 <host>) and set "
            "$REALITYSCAN_RSNODE=1 + $REALITYSCAN_RSNODE_URL to the tunnel's local end."
        )

    def list_template_modes(self) -> List[Tuple[str, str]]:
        return list(_RUN_MODES)

    def default_output_dir(self) -> str:
        try:
            return Profile.get_profile()["realityscan_scratch_root"]
        except Exception:  # noqa: BLE001
            return ""
