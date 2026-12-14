# !/usr/bin/python
# coding=utf-8
"""Mesh Converter: batch-convert FBX files (FBX2glTF) and STEP or IGES CAD
files (OpenCascade) to binary glTF (GLB).

A standalone panel (``launcher.py``): the engine is pythontk's
:class:`MeshConvert`; a host that opens it (Scene > Tools) hands it a start
folder, the FBX files behind the selected references and its own way to
install a package, and converts a CAD file it imports through
:meth:`MeshConvertSlots.cad_to_glb`.

Each conversion is a page of the panel's toolbox, its settings in plain
sight over its Convert button. A CAD file's detail is stated as the mesh is
measured: the deviation from the exact surfaces, in mm, and the angle
between facets; the header menu's Presets hold the named pairs.
"""

import os
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple

import pythontk as ptk

from extapps import DOCS_BASE_URL


class MeshConvertSlots(ptk.LoggingMixin):
    """Switchboard slots for the Mesh Converter UI.

    HOLDS the conversion engine (:class:`pythontk.MeshConvert`) as
    ``self.engine`` rather than inheriting it: the panel is wiring, and the
    engine's surface (``fbx_to_glb``, ``cad_to_glb``, ``resolve_binary``, the
    GLB passes) is not the panel's. Reports what it converts through its
    logger, at INFO.
    """

    HELP_SPEC = {
        "title": "Mesh Converter",
        "body": "Convert FBX files and CAD files (STEP, IGES) to GLB (binary glTF), one or many at a time.",
        "sections": [
            (
                "FBX to GLB",
                [
                    "Click <b>Convert FBX Files</b> and select the files. Each <b>.glb</b> is saved beside its FBX.",
                    "The first run offers to download FBX2glTF.",
                ],
            ),
            (
                "CAD to GLB",
                [
                    "<b>Deviation</b>: how far a mesh may stand from the exact surfaces, in mm. "
                    "Several (<b>0.005, 0.1</b>) make one GLB of LOD levels.",
                    "<b>Angle</b>: the largest turn between facets on a curve: one, or one per deviation.",
                    "<b>Refine to Deviation</b> measures each mesh and meshes a part past it again, finer.",
                    "Click <b>Convert CAD Files</b> and select the files. Each converts into a <b>_cad</b> folder beside it.",
                    "The header menu's <b>Presets</b> hold Hero, Standard, Realtime and your own.",
                    "The first run offers to install OpenCascade.",
                ],
            ),
        ],
        "notes": [
            "In Maya or Blender, the header menu's <b>From FBX references</b> converts the selected references' files.",
        ],
    }
    #: The named profile a blank Deviation or Angle takes: the engine's default.
    CAD_DEFAULT_PROFILE = "standard"
    #: The toolbox's pages, by the name a host opens one with (:meth:`show_page`).
    PAGES = {"fbx": "page_fbx", "cad": "page_cad"}
    #: The CAD page's typed fields: the keys their pinned values are kept under.
    PINS = {
        "txt_cad_deviation": "mesh_convert_cad_deviation",
        "txt_cad_angle": "mesh_convert_cad_angle",
    }
    #: What a preset holds: the CAD page's settings.
    PRESET_FIELDS = ("txt_cad_deviation", "txt_cad_angle", "cmb_cad_up", "chk_cad_verify")
    #: Saved data: the folder the panel's own presets are kept in.
    PRESET_DIR = "extapps/mesh_convert"
    #: The detail presets the panel ships, read-only: ``CadImport.PROFILES``
    #: as the fields hold them (``test_mesh_convert_panel`` holds them equal).
    BUILTIN_PRESET_DIR = os.path.join(os.path.dirname(__file__), "presets")
    DOCS_URL = DOCS_BASE_URL + "docs/tools/mesh_converter.md"

    def __init__(self, switchboard, **kwargs):
        self.sb = switchboard
        self.logger.setLevel("INFO")
        #: The conversion engine this panel drives (held, not inherited).
        self.engine = ptk.MeshConvert()
        self.ui = self.sb.loaded_ui.mesh_convert

        self._source_dir: str = kwargs.get("source_dir", "")
        self._fbx_provider: Optional[Callable[[], Iterable[str]]] = kwargs.get(
            "fbx_provider", None
        )
        #: ``(requirement) -> None``: how the host that opened the panel installs
        #: a package where its session imports from. None (standalone): uitk's
        #: default, pip against this interpreter.
        self.install_package: Optional[Callable[[str], None]] = kwargs.get(
            "install_package", None
        )

    @property
    def source_dir(self) -> str:
        """Starting directory for the file dialogs."""
        return self._source_dir

    @source_dir.setter
    def source_dir(self, value: str) -> None:
        self._source_dir = value

    @property
    def fbx_provider(self) -> Optional[Callable[[], Iterable[str]]]:
        """Callable returning FBX paths from the host DCC selection.

        Set by the host integration to power the header "From FBX
        references" toggle. Returns None when running standalone, in
        which case every tool falls back to the file dialog.
        """
        return self._fbx_provider

    @fbx_provider.setter
    def fbx_provider(self, fn: Optional[Callable[[], Iterable[str]]]) -> None:
        self._fbx_provider = fn

    def header_init(self, widget) -> None:
        """The header menu: the help card, the From-FBX-references toggle, and
        Presets over the CAD page's settings (uitk's ``PresetManager``: the
        built-in detail presets, read-only, and the user's own)."""
        widget.set_help_text(self.HELP_SPEC, url=self.DOCS_URL)
        menu = widget.menu
        menu.add_presets = True
        menu.presets.preset_dir = self.PRESET_DIR
        menu.presets.builtin_dir = self.BUILTIN_PRESET_DIR
        # The fields themselves, not the window's registered set: a field
        # registers when it is first reached, and a preset holds them all.
        menu.presets.setup(widgets=[getattr(self.ui, name) for name in self.PRESET_FIELDS])
        menu.presets.scope = "explicit"
        widget.menu.add(
            "QCheckBox",
            setText="From FBX references",
            setObjectName="chk_use_selection",
            setChecked=False,
            setToolTip=(
                "When enabled, tools that take FBX input read their paths from "
                "the host DCC's currently selected reference nodes (provided by "
                "the host integration) instead of opening a file browser. Tools "
                "with other input types are unaffected. Imported geometry is "
                "ignored: only nodes whose reference filename ends in .fbx "
                "contribute."
            ),
        )

    def show_page(self, name: str) -> None:
        """Open the toolbox on a conversion's page.

        Parameters:
            name: ``"fbx"`` or ``"cad"`` (:attr:`PAGES`).
        """
        self.ui.toolbox.setCurrentWidget(getattr(self.ui, self.PAGES[name]))

    def _selection_enabled(self) -> bool:
        try:
            return self.ui.header.menu.chk_use_selection.isChecked()
        except (AttributeError, RuntimeError):
            return False

    def _get_fbx_paths(self, *, title: str, allow_multiple: bool = True) -> List[str]:
        """Resolve FBX paths via Use-Selection toggle, falling back to dialog."""
        use_selected = self._selection_enabled()

        if use_selected and self.fbx_provider:
            paths = list(self.fbx_provider() or [])
            if not paths:
                self.logger.warning("No FBX paths found on the selected objects.")
                return []
        else:
            if use_selected:
                self.logger.warning(
                    "'From FBX references' is enabled but no FBX provider "
                    "is wired up: falling back to file dialog."
                )
            paths = self.sb.file_dialog(
                file_types=["*.fbx"],
                title=title,
                start_dir=self.source_dir,
                allow_multiple=allow_multiple,
            )
            paths = list(paths or [])

        valid = [
            p
            for p in paths
            if p and os.path.isfile(p) and p.lower().endswith(".fbx")
        ]
        for missing in (p for p in paths if p not in valid):
            self.logger.warning(f"Skipping (not an existing .fbx file): {missing}")
        return valid

    def _ensure_binary_or_offer_download(self) -> Optional[str]:
        """Find FBX2glTF; if missing, prompt via Qt and install on confirm."""
        existing = self.engine.resolve_binary(required=False, auto_install=False)
        if existing:
            return existing

        from qtpy.QtWidgets import QMessageBox

        answer = QMessageBox.question(
            None,
            "FBX2glTF not installed",
            (
                f"FBX2glTF v{self.engine.FBX2GLTF_VERSION} is required to convert FBX to GLB.\n\n"
                "Download it now (a few MB) into ~/.pythontk/tools/?"
            ),
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.Yes,
        )
        if answer != QMessageBox.Yes:
            self.logger.info("Mesh Converter: user declined FBX2glTF installation.")
            return None

        try:
            return self.engine.resolve_binary(
                required=True, auto_install=True, prompt=False
            )
        except (RuntimeError, OSError, FileNotFoundError, LookupError) as exc:
            QMessageBox.critical(
                None,
                "FBX2glTF install failed",
                f"Could not install FBX2glTF:\n\n{exc}",
            )
            return None

    def b000(self, widget) -> None:
        """Convert FBX Files: the selected FBX file(s) to GLB beside their
        source, with the FBX page's switches."""
        fbx_paths = self._get_fbx_paths(title="Select FBX file(s) to convert to GLB:")
        if not fbx_paths:
            return

        if not self._ensure_binary_or_offer_download():
            return

        overwrite = self.ui.chk_overwrite.isChecked()
        check_materials = self.ui.chk_check_materials.isChecked()
        extra_args = ["--draco"] if self.ui.chk_draco.isChecked() else None
        all_findings: List[Tuple[str, List[Dict[str, str]]]] = []

        def convert(fbx_path: str) -> None:
            out_path = self.engine.fbx_to_glb(
                fbx_path,
                overwrite=overwrite,
                auto_install=False,
                extra_args=extra_args,
                # The panel converts a file, not a delivery: the
                # source's lights are kept in the GLB.
                strip_lights=False,
            )
            self.logger.result(out_path)
            if not check_materials:
                return
            try:
                findings = self.engine.check_glb_materials(out_path)
            except (RuntimeError, ValueError, OSError) as exc:
                self.logger.error(f"Material check failed for {out_path}: {exc}")
                return
            if not findings:
                self.logger.info(f"Material check OK: {os.path.basename(out_path)}")
                return
            all_findings.append((out_path, findings))
            for f in findings:
                self.logger.warning(
                    f"  {f['material']} "
                    f"(alphaMode={f['alpha_mode']}, "
                    f"image={f['image']}): {f['reason']}"
                )

        # Conversion of a half-GB FBX takes ~75 s.
        self._convert_each(widget, fbx_paths, convert)
        if all_findings:
            self._show_material_findings_dialog(all_findings)

    def _convert_each(
        self, widget, paths: Sequence[str], convert: Callable[[str], Any]
    ) -> int:
        """Run ``convert(path)`` over *paths* behind the footer's progress bar.

        *widget* (the tool's button) is disabled meanwhile, so a second click
        cannot start a second batch. A file that fails is named in the log and
        the rest go on; the next file dialog starts where the first file is.

        Returns:
            How many converted.
        """
        widget.setEnabled(False)
        total, ok_count = len(paths), 0
        try:
            with self.sb.progress(total=total, text=f"Converting 0/{total}") as update:
                for i, path in enumerate(paths):
                    self.logger.info(f"Converting: {path} ..")
                    try:
                        convert(path)
                        ok_count += 1
                    except FileExistsError as exc:
                        self.logger.warning(f"Skipped (exists, overwrite=False): {exc}")
                    except (RuntimeError, OSError, ValueError) as exc:
                        self.logger.error(f"Error converting {path}: {exc}")
                    update(i + 1, f"Converted {i + 1}/{total}: {os.path.basename(path)}")
            self.logger.info(f"Mesh Converter: {ok_count}/{total} succeeded.")
        finally:
            widget.setEnabled(True)
        self.source_dir = ptk.FileUtils.format_path(paths[0], "path")
        return ok_count

    # ------------------------------------------------------------ CAD to GLB
    def _pin(self, widget) -> None:
        """Give a typed field its pinned values (:attr:`PINS`)."""
        if not widget.is_initialized:
            widget.option_box.pin(settings_key=self.PINS[widget.objectName()])

    def _cad_default(self) -> Dict[str, float]:
        """The limits a blank field takes (:attr:`CAD_DEFAULT_PROFILE`)."""
        return ptk.CadImport.PROFILES[self.CAD_DEFAULT_PROFILE]

    def txt_cad_deviation_init(self, widget) -> None:
        """Deviation: its pinned values, and what it takes."""
        self._pin(widget)
        default = f"{self._cad_default()['chord']:g}"
        widget.setPlaceholderText(default)
        widget.setToolTip(
            ptk.TooltipFormat.fmt(
                title="Deviation",
                body="How far a mesh may stand from the part's exact surfaces, in mm.",
                rows=[
                    ("0.02", "every part meshed within 0.02 mm"),
                    ("0.005, 0.1", "one GLB of LOD levels, finest first"),
                    ("blank", default),
                ],
                notes=["Smaller is closer and heavier."],
            )
        )

    def txt_cad_angle_init(self, widget) -> None:
        """Angle: its pinned values, and what it takes."""
        self._pin(widget)
        default = f"{self._cad_default()['angle']:g}"
        widget.setPlaceholderText(default)
        widget.setToolTip(
            ptk.TooltipFormat.fmt(
                title="Angle",
                body="The largest turn between neighboring facets on a curve, in degrees: "
                "what rounds small fillets and holes.",
                rows=[
                    ("8", "every level at 8 degrees"),
                    ("3, 15", "one per deviation, in its order"),
                    ("blank", default),
                ],
            )
        )

    def cmb_cad_up_init(self, widget) -> None:
        """Up Axis: the engine's axes."""
        if not widget.is_initialized:
            widget.addItems([f"Up Axis: {axis.upper()}" for axis in ptk.CadImport.UP_AXES])
        widget.setToolTip(
            ptk.TooltipFormat.fmt(
                title="Up Axis",
                body="The file's up axis, which STEP and IGES do not state.",
                rows=[("Z", "CATIA, NX, most AP242 exports"), ("Y", "SolidWorks, Creo")],
            )
        )

    def b001(self, widget) -> None:
        """Convert CAD Files: the selected STEP / IGES file(s) to GLB, each
        into its ``_cad`` folder, with the CAD page's settings."""
        paths = self.sb.file_dialog(
            file_types=[f"*{ext}" for ext in ptk.CadImport.EXTENSIONS],
            title="Select CAD file(s) to convert to GLB:",
            start_dir=self.source_dir,
            allow_multiple=True,
        )
        paths = list(paths or [])
        if not paths:
            return
        try:
            self.cad_options()
        except ValueError as error:
            self.logger.warning(f"CAD to GLB: {error}")
            return
        if self.ensure_opencascade():
            self._convert_each(widget, paths, self.cad_to_glb)

    def cad_options(self) -> Dict[str, Any]:
        """The CAD page's settings, as ``MeshConvert.cad_to_glb``'s keywords:
        a detail level per deviation typed (``CadImport.levels``; a blank
        field takes the ``standard`` profile's value), the up axis and the
        refine switch.

        Raises:
            ValueError: Saying what the Deviation or the Angle field takes.
        """
        cad = ptk.CadImport
        default = self._cad_default()
        deviations = ptk.StrUtils.typed_numbers(self.ui.txt_cad_deviation.text(), units=("mm",))
        angles = ptk.StrUtils.typed_numbers(self.ui.txt_cad_angle.text(), units=("deg", "\N{DEGREE SIGN}"))
        return {
            "profiles": cad.levels(deviations or default["chord"], angles or default["angle"]),
            "up_axis": cad.UP_AXES[self.ui.cmb_cad_up.currentIndex()],
            "verify": self.ui.chk_cad_verify.isChecked(),
        }

    def cad_to_glb(self, path: str) -> str:
        """Convert one STEP or IGES file with the CAD page's settings.

        The door a host's import row converts through too (the panel need not
        be showing), so the file it imports is the one this tool writes. Needs
        OpenCascade: :meth:`ensure_opencascade` first.

        Returns:
            The GLB's path, in ``<name>_cad`` beside *path*.

        Raises:
            ValueError: A field holds what it does not take
                (:meth:`cad_options`), or *path* is no STEP or IGES file.
            RuntimeError: OpenCascade is missing, or could not read the file.
        """
        glb = self.engine.cad_to_glb(path, **self.cad_options())
        self.logger.result(glb)
        return glb

    def ensure_opencascade(self) -> bool:
        """True when OpenCascade, which reads the CAD files, imports in this
        session; missing, it is offered for install (:attr:`install_package`).

        Explicit clicks only: the offer is a dialog.
        """
        from uitk import OptionalPackageManager

        manager = OptionalPackageManager(
            prompt=self.sb.message_box,
            logger=self.logger,
            installer=self.install_package,
        )
        return manager.ensure(
            ptk.CadImport.requirement(), ptk.CadImport.MODULE, feature="CAD to GLB"
        )

    @staticmethod
    def _show_material_findings_dialog(
        all_findings: List[Tuple[str, List[Dict[str, str]]]],
    ) -> None:
        """Render a warning dialog summarizing material issues across files.

        Summary lives in the always-visible rich-text body; the per-finding
        list goes into ``detailedText`` so large batches stay readable
        (Qt provides a scrollable, expandable area).
        """
        from qtpy.QtCore import Qt
        from qtpy.QtWidgets import QApplication, QMessageBox

        total = sum(len(f) for _, f in all_findings)
        summary = (
            f"<p><b>{total} material issue(s)</b> found across "
            f"{len(all_findings)} GLB file(s).</p>"
            "<p>These materials are flagged <b>transparent</b> in the GLB but "
            "their base-color textures are fully opaque: renderers may "
            "disable depth-write (BLEND) or alpha-test as a no-op (MASK).</p>"
            "<p><b>Fix at source:</b> in Maya, ensure the color texture has "
            "no alpha channel (or convert palette PNGs to RGB), and verify "
            "the shader's opacity/transparency input is unconnected.</p>"
            "<p><i>Click &ldquo;Show Details&hellip;&rdquo; for the full list.</i></p>"
        )

        detail_lines: List[str] = []
        for glb_path, findings in all_findings:
            detail_lines.append(os.path.basename(glb_path))
            for f in findings:
                detail_lines.append(
                    f"  - {f['material']}  "
                    f"[alphaMode={f['alpha_mode']}]  "
                    f"image={f['image']}"
                )
            detail_lines.append("")  # blank line between files

        box = QMessageBox(QApplication.activeWindow())
        box.setIcon(QMessageBox.Warning)
        box.setWindowTitle("Material check: opaque-with-alpha")
        box.setTextFormat(Qt.RichText)
        box.setText(summary)
        box.setDetailedText("\n".join(detail_lines).rstrip())
        box.setStandardButtons(QMessageBox.Ok)
        box.exec_()
