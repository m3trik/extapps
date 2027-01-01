# !/usr/bin/python
# coding=utf-8
"""File Converter: batch-convert FBX, CAD (STEP, IGES), USD and GLB files to
GLB or FBX, and whatever installed packages add.

A standalone panel (``launcher.py``) over one planner
(``MeshConvert.conversions``): pythontk's own conversions and each table a
package declares by an entry point (``ptk.FileConversions.GROUP``). The From
combobox lists what it reads, the To combobox what From's files can become, and
Convert runs the route between them. A package's conversion states its settings
as data, drawn here as a page of rows, so adding one changes nothing in this
panel, and no code here names one. A host that opens it (Scene > Tools) hands
it a start folder, the FBX files behind the selected references and its own way
to install a package, and converts a CAD file it imports through
:meth:`MeshConvertSlots.cad_to_glb`.

Only From's settings show, with its own presets: a CAD file's detail is stated
as the mesh is measured (the deviation from the exact surfaces, in mm, and the
angle between facets), and Hero, Standard and Realtime are its named pairs.
"""

import html
import os
from typing import Any, Callable, Dict, Iterable, List, Mapping, Optional, Sequence, Set, Tuple

import pythontk as ptk

from extapps import DOCS_BASE_URL


class MeshConvertSlots(ptk.LoggingMixin):
    """Switchboard slots for the File Converter UI.

    HOLDS the conversion engine (:class:`pythontk.MeshConvert`) as
    ``self.engine`` rather than inheriting it: the panel is wiring, and the
    engine's surface (its steps, ``convert``, ``resolve_binary``, the GLB
    passes) is not the panel's. Reports what it converts through its logger,
    at INFO.
    """

    HELP_SPEC = {
        "title": "File Converter",
        "body": "Convert files to another format, one or many.",
        "sections": [
            (
                "From and To",
                [
                    # Literal, as a guide reads it; test_the_card_names_every_route
                    # holds it to the engine's routes (MeshConvert.targets).
                    "<b>From</b> is what the files are, <b>To</b> what each becomes: "
                    "<b>FBX</b> to GLB; <b>CAD</b> and <b>USD</b> to GLB or FBX; <b>GLB</b> to FBX.",
                    "Only From's settings show, with its own <b>Presets</b>.",
                    "Each lands beside its file; CAD in a <b>_cad</b> folder, with an assembly record.",
                    "A first run offers what it needs.",
                ],
            ),
            (
                "CAD",
                [
                    # Literal, as a guide reads it; test_the_card_tells_each_source
                    # holds it to the engine's table (CadImport.formats_label).
                    "Reads STEP (.step, .stp) and IGES (.iges, .igs).",
                    "<b>Deviation</b>: mm from the exact surfaces; several (<b>0.005, 0.1</b>) are LODs.",
                    "<b>Angle</b>: the largest turn between facets.",
                    "<b>Refine to Deviation</b> remeshes a part past it, finer.",
                    "<b>Presets</b>: Hero, Standard and Realtime.",
                ],
            ),
            (
                ".blend and .ma",
                [
                    "Each to the other, where its toolkit is installed.",
                    "<b>If Rigged</b>: what becomes of constraints, IK and drivers.",
                    "An existing file is kept unless <b>Overwrite Existing</b> is on.",
                ],
            ),
        ],
        "notes": [
            "In Maya or Blender, <b>From FBX references</b> (header menu) converts the selected references.",
        ],
    }
    #: The named profile a blank Deviation or Angle takes: the engine's default.
    CAD_DEFAULT_PROFILE = "standard"
    #: The settings of each engine step that has some, by the format it reads (a
    #: ``MeshConvert.FORMATS`` name): the fields on its page of the .ui,
    #: ``page_<format>``. A step a package adds brings its own
    #: (:meth:`_build_setting_rows`); one with none (USD, GLB) shows no page.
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
        #: What converts to what: the engine's own and what installed packages add.
        self.conversions = self.engine.conversions()
        #: The rows drawn for a step's settings: ``{step method: {key: widget}}``.
        self._setting_rows: Dict[str, Dict[str, Any]] = {}
        #: Each step's page of settings and the fields on it: ``{step method: (page, names)}``.
        self._pages: Dict[str, Tuple[Any, Tuple[str, ...]]] = {}
        #: What each step's tooltip says it would download, once asked
        #: (:meth:`_lacks`): cleared when a download changes it.
        self._offers: Dict[str, List[str]] = {}
        #: The parts whose update failed, their older copies in use: not tried again.
        self._kept: Set[str] = set()
        self.ui = self.sb.loaded_ui.mesh_convert
        #: Which steps' settings show (uitk ``FieldVisibility``), a mode per
        #: conversion: :meth:`_initialize_ui`, :meth:`_route_changed`.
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
        return self.conversions.formats[name].label

    def _extensions(self, name: str) -> str:
        return ", ".join(self.conversions.formats[name].extensions)

    def _list_formats(self, widget, names: Sequence[str], prefix: str) -> None:
        """Fill *widget* with *names*, each by its label, its name the data a
        saved pick is restored by."""
        if not widget.is_initialized:
            for name in names:
                widget.addItem(self._label(name), name)
        widget.restore_by = "data"
        widget.current_text_prefix = prefix

    def cmb_from_init(self, widget) -> None:
        """From: the formats converted from (``FileConversions.sources``)."""
        from qtpy import QtCore

        sources = self.conversions.sources()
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
        """To: the formats converted to (``FileConversions.targets``);
        those From's files cannot become are disabled (:meth:`_source_changed`)."""
        targets = self.conversions.targets()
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
                            for source in self.conversions.sources()
                            if name in self.conversions.targets(source)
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
        self._build_setting_rows()
        presets = self.ui.presets
        presets.scope = "explicit"
        self._carry_presets_by_source(presets)
        self._preset_context(self.source)
        presets.wire_combo(self.ui.cmb_preset, placeholder="Preset…")
        self._fields = self.sb.FieldVisibility()
        for source in self.conversions.sources():
            for target in self.conversions.targets(source):
                steps = [step.method for step in self.conversions.route(source, target)]
                pages = [self._pages[step][0] for step in steps if step in self._pages]
                self._fields.define(f"{source}>{target}", [*pages, self.ui.page_preset] if pages else [])
        self.ui.cmb_from.currentIndexChanged.connect(self._source_changed)
        self.ui.cmb_to.currentIndexChanged.connect(self._route_changed)
        self._source_changed()

    def _build_setting_rows(self) -> None:
        """Note the page each engine step has in the .ui, and draw one for each step
        that states what a person chooses (``ConversionStep.settings``), its rows
        above the presets."""
        from qtpy import QtWidgets

        like = self.ui.page_cad
        column = self._layout_holding(like)
        place = column.indexOf(like)
        for step in self.conversions.steps:
            if step.run is None and step.source in self.PRESET_FIELDS:
                self._pages[step.method] = (getattr(self.ui, f"page_{step.source}"), self.PRESET_FIELDS[step.source])
            if not step.settings:
                continue
            page = QtWidgets.QWidget(like.parentWidget())
            page.setObjectName(f"page_{step.method}")
            inside = QtWidgets.QVBoxLayout(page)
            inside.setSpacing(like.layout().spacing())
            inside.setContentsMargins(like.layout().contentsMargins())
            place += 1
            column.insertWidget(place, page)
            self.ui.register_widget(page)
            rows = self._setting_rows[step.method] = {}
            for setting in step.settings:
                row = rows[setting["key"]] = self._setting_row(setting, page)
                # Saved data: the name its value and its presets are kept under.
                row.setObjectName(f"{step.method}_{setting['key']}")
                row.setFixedHeight(self.ui.cmb_from.minimumHeight())
                row.setToolTip(ptk.TooltipFormat.fmt(title=setting["label"], body=setting.get("tooltip", "")))
                inside.addWidget(row)
                self.ui.register_widget(row)
            self._pages[step.method] = (page, tuple(row.objectName() for row in rows.values()))

    def _fields_from(self, source: str) -> Tuple[str, ...]:
        """The settings of every step a file of *source* may go through: what a
        preset of it holds."""
        steps = {
            step.method for target in self.conversions.targets(source) for step in self.conversions.route(source, target)
        }
        return tuple(name for step, (_page, names) in self._pages.items() if step in steps for name in names)

    @staticmethod
    def _layout_holding(widget) -> Any:
        """The layout *widget* sits in directly."""
        layouts = [widget.parentWidget().layout()]
        while layouts:
            layout = layouts.pop()
            if layout.indexOf(widget) >= 0:
                return layout
            layouts += filter(None, (layout.itemAt(i).layout() for i in range(layout.count())))
        raise LookupError(f"{widget.objectName()} is in no layout")

    @staticmethod
    def _setting_row(setting: Mapping[str, Any], parent) -> Any:
        """The widget of one setting, named on itself as the panel's other rows are:
        a checkbox for a ``"bool"``, a combobox for a ``"choice"``."""
        from qtpy import QtCore, QtWidgets
        from uitk import ComboBox

        if setting["kind"] == "bool":
            row = QtWidgets.QCheckBox(setting["label"], parent)
            row.setChecked(bool(setting["default"]))
            return row
        if setting["kind"] != "choice":
            raise ValueError(f"Setting {setting['key']}: no row for a {setting['kind']!r}.")
        row = ComboBox(parent)
        for index, (label, value, tooltip) in enumerate(setting["choices"]):
            row.addItem(label, value)
            row.setItemData(index, tooltip, QtCore.Qt.ToolTipRole)
        row.setCurrentIndex(row.findData(setting["default"]))
        row.restore_by = "data"
        row.current_text_prefix = f"{setting['label']}:  "
        return row

    @staticmethod
    def _row_value(row) -> Any:
        """What a row drawn by :meth:`_setting_row` holds."""
        return row.isChecked() if hasattr(row, "isChecked") else row.currentData()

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
        reached = self.conversions.targets(source)
        model = to.model()
        for index in range(to.count()):
            item = model.item(index) if hasattr(model, "item") else None
            if item is not None:
                item.setEnabled(to.itemData(index) in reached)
        if reached and to.currentData() not in reached:
            to.setCurrentIndex(to.findData(reached[0]))
        self._preset_context(source)
        self._route_changed()

    def _route_changed(self, *_) -> None:
        """Show the settings of the steps From and To take, all of them and no
        other's, and say what Convert does: its route, where each file goes and
        what a first run offers to install."""
        if self.target not in self.conversions.targets(self.source):
            return  # From moved, and To follows (:meth:`_source_changed`)
        self._fields.mode = f"{self.source}>{self.target}"
        route = self.conversions.route(self.source, self.target)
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
            if step.method not in self._offers:
                self._offers[step.method] = [part.package for part in self._lacks(step)]
            offers += self._offers[step.method]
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
            name: A format converted from (``FileConversions.sources``):
                ``"fbx"``, ``"cad"``, ``"usd"``, ``"glb"`` or one a package adds.

        Raises:
            ValueError: *name* is no format converted from.
        """
        index = self.ui.cmb_from.findData(name)
        if index < 0:
            sources = ", ".join(self.conversions.sources())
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
            self.logger.debug(f"File Converter presets not carried: {error}")

    def _preset_context(self, source: str) -> None:
        """Point the presets at *source*'s: its folder, its built-ins, its
        fields. A source with no settings leaves them be (its page and the
        preset row are hidden)."""
        fields = self._fields_from(source)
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
                file_types=[f"*{ext}" for ext in self.conversions.formats[source].extensions],
                title=title,
                start_dir=self.source_dir,
                allow_multiple=True,
            )
            paths = list(paths or [])

        valid = [p for p in paths if p and os.path.isfile(p) and self.conversions.format_of(p) == source]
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

    def _lacks(self, step: Any) -> List[Any]:
        """What *step* could download to run here (``ConversionStep.lacks``). One
        that cannot say lacks nothing: its own run says what stops it."""
        if step.lacks is None:
            return []
        try:
            return list(step.lacks())
        except Exception as error:  # another package's code: whatever it raises
            self.logger.warning(f"What {step.method} lacks is not known: {type(error).__name__}: {error}")
            return []

    def ensure_part(self, part: Any, feature: str) -> bool:
        """True when *part*, something a conversion lacks (``ConversionStep.lacks``),
        is on this computer: downloaded on the person's word, which one given for
        an earlier release of it still is. That release's copy serves where its
        successor does not download.

        Parameters:
            part: What could be downloaded, as ``ptk.ChildPackages`` is.
            feature: What needs it, as the offer names it (``"USD to FBX"``).
        """
        if part.package in self._kept or not part.fetchable:
            return True
        self._offers.clear()
        if part.agreed:
            try:
                with self.sb.progress(text=f"Updating {part.package}"):
                    part.fetch()
            except (RuntimeError, OSError) as error:
                self.logger.warning(f"{part.package} was not updated, so the copy here is used: {error}")
                self._kept.add(part.package)
            return True

        def resolve(required=False, auto_install=False, prompt=None):
            if not required:
                return None
            if not prompt(
                f"{feature} needs {part.package}, which is not on this computer.\n"
                f"Download it once, {part.SIZE}? It goes in a folder of its own and is installed in no application."
            ):
                raise FileNotFoundError(f"{feature} needs {part.package}.")
            part.fetch()
            return True

        return bool(self.sb.tool_offer(part.package).settle(resolve))

    def _route_ready(self, route: Sequence[Any], feature: str) -> bool:
        """Whether every step of *route* can run: FBX2glTF, each step's Python
        package and what else it lacks present, or fetched on the person's word."""
        for step in route:
            if step.method == "fbx_to_glb" and not self._ensure_binary_or_offer_download():
                return False
            if step.requires and not self.ensure_package(getattr(ptk, step.requires), feature):
                return False
            if not all(self.ensure_part(part, feature) for part in self._lacks(step)):
                return False
        return True

    def step_options(self, route: Sequence[Any]) -> Dict[str, Dict[str, Any]]:
        """The panel's settings for each step of *route*, as
        ``FileConversions.convert`` takes them: the FBX page's switches for
        FBX2glTF, the CAD page's levels (:meth:`cad_options`), and what the rows
        drawn for a step hold (:meth:`_build_setting_rows`). A file a step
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
        for method in methods & set(self._setting_rows):
            rows = self._setting_rows[method]
            options.setdefault(method, {}).update({key: self._row_value(row) for key, row in rows.items()})
        return options

    def b000(self, widget) -> None:
        """Convert: the selected files of From's format to To's, by the
        route between them, with From's settings."""
        source, target = self.source, self.target
        route_name = f"{self._label(source)} to {self._label(target)}"
        route = self.conversions.route(source, target)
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

        def convert(path: str, progress: Callable[..., bool]) -> None:
            out_path = self.conversions.convert(path, target, progress=progress, **options)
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
        self, widget, paths: Sequence[str], convert: Callable[[str, Callable[..., bool]], Any]
    ) -> int:
        """Run ``convert(path, progress)`` over *paths* behind the footer's
        progress bar, *progress* moving it within the file's own share.

        *widget* (the tool's button) is disabled meanwhile, so a second click
        cannot start a second batch. A file that fails is named in the log and
        the rest go on; holding Esc stops the batch. The next file dialog starts
        where the first file is.

        Returns:
            How many converted.
        """
        widget.setEnabled(False)
        total, ok_count = len(paths), 0
        try:
            with self.sb.progress(total=total * 100, text=f"Converting 0/{total}") as update:
                for i, path in enumerate(paths):
                    self.logger.info(f"Converting: {path} ..")

                    def within(done=None, of=None, said=None, i=i) -> bool:
                        # A tick with no numbers or no words leaves the bar or the text as it is.
                        at = int((i + min(done / of, 1)) * 100) if done is not None and of else None
                        return update(at, f"{i + 1}/{total}: {said}" if said else None)

                    try:
                        convert(path, within)
                        ok_count += 1
                    except ptk.OperationCancelled:
                        self.logger.warning(f"Stopped at {path}.")
                        break
                    except FileExistsError as exc:
                        self.logger.warning(f"Skipped (exists, Overwrite Existing is off): {exc}")
                    except Exception as exc:  # a step may be another package's: whatever it raises
                        self.logger.error(f"Error converting {path}: {type(exc).__name__}: {exc}")
                    if not update((i + 1) * 100, f"Converted {i + 1}/{total}: {os.path.basename(path)}") and i + 1 < total:
                        self.logger.warning(f"Stopped after {path}.")
                        break
            self.logger.info(f"File Converter: {ok_count}/{total} succeeded.")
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
