# !/usr/bin/python
# coding=utf-8
"""Mesh Converter: batch-convert FBX, CAD (STEP, IGES), USD and GLB files to
GLB or FBX.

A standalone panel (``launcher.py``) over pythontk's :class:`MeshConvert`,
whose tables are the one statement of what converts to what
(``MeshConvert.FORMATS``, ``STEPS``): the From combobox lists what it reads,
the To combobox what From's files can become, and Convert runs the engine's
route between them (``MeshConvert.convert``). A host that opens it (Scene >
Tools) hands it a start folder, the FBX files behind the selected references
and its own way to install a package, and converts a CAD file it imports
through :meth:`MeshConvertSlots.cad_to_glb`.

Only From's settings show, with its own presets: a CAD file's detail is stated
as the mesh is measured (the deviation from the exact surfaces, in mm, and the
angle between facets), and Hero, Standard and Realtime are its named pairs.
"""

import html
import os
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple

import pythontk as ptk

from extapps import DOCS_BASE_URL


class MeshConvertSlots(ptk.LoggingMixin):
    """Switchboard slots for the Mesh Converter UI.

    HOLDS the conversion engine (:class:`pythontk.MeshConvert`) as
    ``self.engine`` rather than inheriting it: the panel is wiring, and the
    engine's surface (its steps, ``convert``, ``resolve_binary``, the GLB
    passes) is not the panel's. Reports what it converts through its logger,
    at INFO.
    """

    HELP_SPEC = {
        "title": "Mesh Converter",
        "body": "Convert mesh files, one or many.",
        "sections": [
            (
                "From and To",
                [
                    # Literal, as a guide reads it; test_the_card_names_every_route
                    # holds it to the engine's routes (MeshConvert.targets).
                    "<b>From</b> is what the files are, <b>To</b> what each becomes: "
                    "<b>FBX</b> to GLB; <b>CAD</b> and <b>USD</b> to GLB or FBX; <b>GLB</b> to FBX.",
                    "Only From's settings show, with its own <b>Presets</b>.",
                ],
            ),
            ("FBX", ["Each <b>.glb</b> lands beside its FBX; the first run offers FBX2glTF."]),
            (
                "CAD",
                [
                    # Literal, as a guide reads it; test_the_card_tells_each_source
                    # holds it to the engine's table (CadImport.formats_label).
                    "Reads STEP (.step, .stp) and IGES (.iges, .igs).",
                    "<b>Deviation</b>: mm from the exact surfaces; several (<b>0.005, 0.1</b>) are LODs.",
                    "<b>Angle</b>: the largest turn between facets: one, or one per deviation.",
                    "<b>Refine to Deviation</b> remeshes a part past it, finer.",
                    "Each converts into a <b>_cad</b> folder beside it, with an assembly record.",
                    "<b>Presets</b>: Hero, Standard, Realtime and your own.",
                    "The first run offers OpenCascade.",
                ],
            ),
            ("USD and GLB", ["Each converts beside it; USD's first run offers usd-core."]),
        ],
        "notes": [
            "In Maya or Blender, the header menu's <b>From FBX references</b> converts the selected references' files.",
        ],
    }
    #: The named profile a blank Deviation or Angle takes: the engine's default.
    CAD_DEFAULT_PROFILE = "standard"
    #: Each source format's settings (a ``MeshConvert.FORMATS`` name): the
    #: fields its page, ``page_<format>``, shows and a preset of it holds. A
    #: format with none (USD, GLB) shows no page and no presets.
    PRESET_FIELDS = {
        "fbx": ("chk_draco", "chk_overwrite", "chk_check_materials"),
        "cad": ("txt_cad_deviation", "txt_cad_angle", "cmb_cad_up", "chk_cad_verify"),
    }
    #: The CAD page's typed fields: the keys their pinned values are kept under.
    PINS = {
        "txt_cad_deviation": "mesh_convert_cad_deviation",
        "txt_cad_angle": "mesh_convert_cad_angle",
    }
    #: Saved data: the folder the panel's own presets are kept in, a folder
    #: per source format inside it (``<PRESET_DIR>/cad``).
    PRESET_DIR = "extapps/mesh_convert"
    #: The presets the panel ships, read-only, a folder per source format: the
    #: CAD folder's are ``CadImport.PROFILES`` as the fields hold them
    #: (``test_mesh_convert_panel`` holds them equal).
    BUILTIN_PRESET_DIR = os.path.join(os.path.dirname(__file__), "presets")
    #: Marks the panel's preset folder whose presets saved before they were
    #: kept per source (all CAD's) were carried into its CAD folder: a
    #: dotfile, which ``carry_presets`` never copies.
    CARRIED_MARKER = ".carried_by_source"
    DOCS_URL = DOCS_BASE_URL + "docs/tools/mesh_converter.md"
    #: Where a person gets FBX2glTF themselves, if the download fails.
    FBX2GLTF_PAGE = "https://github.com/godotengine/FBX2glTF/releases"

    def __init__(self, switchboard, **kwargs):
        self.sb = switchboard
        self.logger.setLevel("INFO")
        #: The conversion engine this panel drives (held, not inherited).
        self.engine = ptk.MeshConvert()
        self.ui = self.sb.loaded_ui.mesh_convert
        #: Which source's settings show (uitk ``FieldVisibility``, bound to
        #: From once the panel is built: :meth:`_initialize_ui`).
        self._fields = None
        #: The source format whose presets the preset combo lists.
        self._preset_source: Optional[str] = None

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
        self.ui.run_when_ready(self._initialize_ui)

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
        """The header menu: the help card and the From-FBX-references toggle."""
        widget.set_help_text(self.HELP_SPEC, url=self.DOCS_URL)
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

    # ------------------------------------------------------------ From and To
    def _label(self, name: str) -> str:
        return self.engine.FORMATS[name].label

    def _extensions(self, name: str) -> str:
        return ", ".join(self.engine.FORMATS[name].extensions)

    def _list_formats(self, widget, names: Sequence[str], prefix: str) -> None:
        """Fill *widget* with *names*, each by its label, its name the data a
        saved pick is restored by."""
        if not widget.is_initialized:
            for name in names:
                widget.addItem(self._label(name), name)
        widget.restore_by = "data"
        widget.current_text_prefix = prefix

    def cmb_from_init(self, widget) -> None:
        """From: the formats the engine converts from (``MeshConvert.sources``)."""
        from qtpy import QtCore

        sources = self.engine.sources()
        self._list_formats(widget, sources, "From:  ")
        for name in sources:
            widget.setItemData(widget.findData(name), self._extensions(name), QtCore.Qt.ToolTipRole)
        widget.setToolTip(
            ptk.TooltipFormat.fmt(
                title="From",
                body="What the files are: its settings and presets show below.",
                rows=[(self._label(name), self._extensions(name)) for name in sources],
            )
        )

    def cmb_to_init(self, widget) -> None:
        """To: the formats the engine converts to (``MeshConvert.targets``);
        those From's files cannot become are disabled (:meth:`_source_changed`)."""
        targets = self.engine.targets()
        self._list_formats(widget, targets, "To:  ")
        widget.setToolTip(
            ptk.TooltipFormat.fmt(
                title="To",
                body="What each file becomes.",
                rows=[
                    (
                        self._label(name),
                        "from " + ", ".join(
                            self._label(source)
                            for source in self.engine.sources()
                            if name in self.engine.targets(source)
                        ),
                    )
                    for name in targets
                ],
            )
        )

    def cmb_preset_init(self, widget) -> None:
        """The preset combo: its pick persists through the preset folder's
        ``.active`` pointer, per source, not as a combo index."""
        widget.restore_state = False

    def _initialize_ui(self) -> None:
        """Cross-widget wiring, once every widget is built and restored: the
        presets, From's settings and the routes From allows."""
        presets = self.ui.presets
        presets.scope = "explicit"
        self._carry_presets_by_source(presets)
        self._preset_context(self.source)
        row = presets.wire_combo(self.ui.cmb_preset, placeholder="Preset…") or self.ui.cmb_preset
        self._fields = self.sb.FieldVisibility()
        for source in self.engine.sources():
            shown = [getattr(self.ui, f"page_{source}"), row] if source in self.PRESET_FIELDS else []
            self._fields.define(source, shown)
        self._fields.bind(self.ui.cmb_from)
        self.ui.cmb_from.currentIndexChanged.connect(self._source_changed)
        self.ui.cmb_to.currentIndexChanged.connect(self._describe_convert)
        self._source_changed()

    @property
    def source(self) -> str:
        """The format From names."""
        return self.ui.cmb_from.currentData()

    @property
    def target(self) -> str:
        """The format To names."""
        return self.ui.cmb_to.currentData()

    def _source_changed(self, *_) -> None:
        """Let To offer what From's files can become (its first, where it
        named another), and the presets be From's."""
        source, to = self.source, self.ui.cmb_to
        reached = self.engine.targets(source)
        model = to.model()
        for index in range(to.count()):
            item = model.item(index) if hasattr(model, "item") else None
            if item is not None:
                item.setEnabled(to.itemData(index) in reached)
        if reached and to.currentData() not in reached:
            to.setCurrentIndex(to.findData(reached[0]))
        self._preset_context(source)
        self._describe_convert()

    def _describe_convert(self, *_) -> None:
        """Convert's tooltip: the route it runs, where each file goes, and
        what a first run offers to install."""
        if self.target not in self.engine.targets(self.source):
            return
        route = self.engine.route(self.source, self.target)
        where = (
            "into a folder beside it, its name plus _cad, with a mesh per part and a record of the assembly"
            if route[0].folder
            else "beside it"
        )
        offers = []
        for step in route:
            if step.method == "fbx_to_glb":
                offers.append("FBX2glTF")
            if step.requires:
                offers.append(getattr(ptk, step.requires).DISTRIBUTION)
        self.ui.b000.setToolTip(
            ptk.TooltipFormat.fmt(
                title="Convert",
                body=f"Select {self._label(self.source)} files: each becomes {self._label(self.target)}, {where}.",
                notes=[f"A first run offers to install {name}." for name in offers],
            )
        )

    def show_page(self, name: str) -> None:
        """Show a source format's settings: From set to it.

        Parameters:
            name: A format the engine converts from (``MeshConvert.sources``):
                ``"fbx"``, ``"cad"``, ``"usd"`` or ``"glb"``.

        Raises:
            ValueError: *name* is no format the engine converts from.
        """
        index = self.ui.cmb_from.findData(name)
        if index < 0:
            sources = ", ".join(self.engine.sources())
            raise ValueError(f"No conversion from '{name}': {sources}.")
        self.ui.cmb_from.setCurrentIndex(index)

    # ------------------------------------------------------------ presets
    def _carry_presets_by_source(self, presets) -> None:
        """Carry the presets saved before they were kept per source (CAD's,
        the only settings that had any) into the CAD folder, once: one already
        there wins, and the marker written after keeps a preset the person
        deletes later deleted."""
        try:
            root = presets.get_presets_root() / self.PRESET_DIR
            marker = root / self.CARRIED_MARKER
            if marker.exists():
                return
            presets.carry_presets(
                self.PRESET_DIR,
                f"{self.PRESET_DIR}/cad",
                {name: None for name in self.engine.FORMATS},
            )
            root.mkdir(parents=True, exist_ok=True)
            marker.write_text("", encoding="utf-8")
        except OSError as error:  # a preset left behind never blocks the panel
            self.logger.debug(f"Mesh Converter presets not carried: {error}")

    def _preset_context(self, source: str) -> None:
        """Point the presets at *source*'s: its folder, its built-ins, its
        fields. A source with no settings leaves them be (its page and the
        preset row are hidden)."""
        fields = self.PRESET_FIELDS.get(source)
        if not fields or source == self._preset_source:
            return
        presets = self.ui.presets
        builtin = os.path.join(self.BUILTIN_PRESET_DIR, source)
        presets.preset_dir = f"{self.PRESET_DIR}/{source}"
        presets.builtin_dir = builtin if os.path.isdir(builtin) else None
        presets.setup(widgets=[getattr(self.ui, name) for name in fields])
        presets.connect_value_widgets()
        presets.refresh_combo()
        presets.refresh_modified_state()
        self._preset_source = source

    # ------------------------------------------------------------ Convert
    def _selection_enabled(self) -> bool:
        try:
            return self.ui.header.menu.chk_use_selection.isChecked()
        except (AttributeError, RuntimeError):
            return False

    def _source_paths(self, source: str, title: str) -> List[str]:
        """The files to convert: the host's FBX references where From is FBX
        and the toggle is on, else the ones picked in the file dialog; each an
        existing file of From's format."""
        use_selected = source == "fbx" and self._selection_enabled()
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
                file_types=[f"*{ext}" for ext in self.engine.FORMATS[source].extensions],
                title=title,
                start_dir=self.source_dir,
                allow_multiple=True,
            )
            paths = list(paths or [])

        valid = [p for p in paths if p and os.path.isfile(p) and self.engine.format_of(p) == source]
        label = self._label(source)
        for missing in (p for p in paths if p not in valid):
            self.logger.warning(f"Skipping (not an existing {label} file): {missing}")
        return valid

    def _ensure_binary_or_offer_download(self) -> Optional[str]:
        """Find FBX2glTF; if missing, offer it and install on confirm."""
        return self.sb.tool_offer("FBX2glTF", page=self.FBX2GLTF_PAGE).settle(
            self.engine.resolve_binary
        )

    def ensure_package(self, backend: Any, feature: str) -> bool:
        """True when the Python package *backend* reads its files with imports
        in this session; missing, it is offered for install
        (:attr:`install_package`).

        Explicit clicks only: the offer is a dialog.

        Parameters:
            backend: A pythontk class with ``MODULE`` and ``requirement()``
                (a step's ``requires``: ``ptk.CadImport``, ``ptk.UsdLayers``).
            feature: What needs it, as the offer names it (``"CAD to FBX"``).
        """
        from uitk import OptionalPackageManager

        manager = OptionalPackageManager(
            prompt=self.sb.message_box,
            logger=self.logger,
            installer=self.install_package,
        )
        return manager.ensure(backend.requirement(), backend.MODULE, feature=feature)

    def ensure_opencascade(self) -> bool:
        """True when OpenCascade, which reads the CAD files, imports in this
        session; missing, it is offered for install (:meth:`ensure_package`)."""
        return self.ensure_package(ptk.CadImport, "CAD to GLB")

    def _route_ready(self, route: Sequence[Any], feature: str) -> bool:
        """Whether every step of *route* can run: FBX2glTF and each step's
        Python package present, or installed on the person's word."""
        for step in route:
            if step.method == "fbx_to_glb" and not self._ensure_binary_or_offer_download():
                return False
            if step.requires and not self.ensure_package(getattr(ptk, step.requires), feature):
                return False
        return True

    def step_options(self, route: Sequence[Any]) -> Dict[str, Dict[str, Any]]:
        """The panel's settings for each step of *route*, as
        ``MeshConvert.convert`` takes them: the FBX page's switches for
        FBX2glTF, the CAD page's levels (:meth:`cad_options`). A file a step
        writes again is replaced, as a CAD file's folder is; the FBX page's
        Overwrite Existing alone keeps an older GLB.

        Raises:
            ValueError: A CAD field holds what it does not take.
        """
        methods = {step.method for step in route}
        options: Dict[str, Dict[str, Any]] = {}
        if "fbx_to_glb" in methods:
            options["fbx_to_glb"] = {
                "overwrite": self.ui.chk_overwrite.isChecked(),
                "auto_install": False,
                "extra_args": ["--draco"] if self.ui.chk_draco.isChecked() else None,
                # The panel converts a file, not a delivery: the source's
                # lights are kept in the GLB.
                "strip_lights": False,
            }
        if "cad_to_glb" in methods:
            options["cad_to_glb"] = self.cad_options()
        if "gltf_to_fbx" in methods:
            options["gltf_to_fbx"] = {"overwrite": True}
        return options

    def b000(self, widget) -> None:
        """Convert: the selected files of From's format to To's, by the
        engine's route, with From's settings."""
        source, target = self.source, self.target
        route_name = f"{self._label(source)} to {self._label(target)}"
        route = self.engine.route(source, target)
        paths = self._source_paths(source, f"Select {self._label(source)} file(s) to convert to {self._label(target)}:")
        if not paths:
            return
        try:
            options = self.step_options(route)
        except ValueError as error:
            self.logger.warning(f"{route_name}: {error}")
            return
        if not self._route_ready(route, route_name):
            return
        check = source == "fbx" and target == "glb" and self.ui.chk_check_materials.isChecked()
        all_findings: List[Tuple[str, List[Dict[str, str]]]] = []

        def convert(path: str) -> None:
            out_path = self.engine.convert(path, target, **options)
            self.logger.result(out_path)
            if check:
                self._check_materials(out_path, all_findings)

        # Conversion of a half-GB FBX takes ~75 s.
        self._convert_each(widget, paths, convert)
        if all_findings:
            self._show_material_findings_dialog(all_findings)

    def _check_materials(
        self, glb: str, all_findings: List[Tuple[str, List[Dict[str, str]]]]
    ) -> None:
        """Name each material of *glb* flagged transparent whose base color is
        fully opaque, adding them to *all_findings*."""
        try:
            findings = self.engine.check_glb_materials(glb)
        except (RuntimeError, ValueError, OSError) as exc:
            self.logger.error(f"Material check failed for {glb}: {exc}")
            return
        if not findings:
            self.logger.info(f"Material check OK: {os.path.basename(glb)}")
            return
        all_findings.append((glb, findings))
        for f in findings:
            self.logger.warning(
                f"  {f['material']} "
                f"(alphaMode={f['alpha_mode']}, "
                f"image={f['image']}): {f['reason']}"
            )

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

    # ------------------------------------------------------------ CAD settings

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
                    ("0.005, 0.1", "one file of LOD levels, finest first"),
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
        """Convert one STEP or IGES file to GLB with the CAD page's settings.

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
        glb = self.engine.convert(path, "glb", cad_to_glb=self.cad_options())
        self.logger.result(glb)
        return glb

    def _show_material_findings_dialog(
        self, all_findings: List[Tuple[str, List[Dict[str, str]]]]
    ) -> None:
        """Show the material issues found across files: what they are and how to
        fix them, then each one under its file, in a window that scrolls."""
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
        )
        details = "".join(
            f"<p><b>{html.escape(os.path.basename(glb_path))}</b></p><ul>"
            + "".join(
                "<li>"
                + html.escape(f"{f['material']}: alphaMode {f['alpha_mode']}, image {f['image']}")
                + "</li>"
                for f in findings
            )
            + "</ul>"
            for glb_path, findings in all_findings
        )
        self.sb.text_view_dialog(
            summary + details, "Ok", title="Material check: opaque-with-alpha"
        )
