# !/usr/bin/python
# coding=utf-8
"""UI slot bindings for the Color Swap: a base color map recolored by color pairs, its texture kept.

A standalone panel (``launcher.py``). The raster work is :meth:`pythontk.ImgUtils.swap_colors`: each pair moves the
pixels whose hue is near its From color so that their average lands on its To color, each pixel's own shading
(wear, grain, a scratch) kept; grays under the floor (metal, a label's white, black print) are left as they are.

A host opens it by name (its external-app handler) and hands it its context: where its textures live
(:attr:`source_dir`), the selections a map can come from (:meth:`register_source`: the panel keeps the color maps
among a selection's textures) and how the scene takes the result (:meth:`register_repoint`).
"""
import json
import os
from typing import Callable, Dict, Iterable, List, Optional, Tuple

import numpy as np
import pythontk as ptk
from pythontk import TooltipFormat
from qtpy import QtCore, QtGui, QtWidgets

from extapps import DOCS_BASE_URL


class _ColorSwapSlotsInternal:
    """Tooltip copy for :class:`ColorSwapSlots`, built once with the ecosystem's formatter."""

    @staticmethod
    def _tips() -> Dict[str, str]:
        hl = TooltipFormat.hl
        return {
            "source": TooltipFormat.fmt(
                title="Base color map",
                body="The map to recolor.",
                bullets=[
                    f"{hl('Option box')}: recent maps, {hl('Choose map…')}, the host's selections, "
                    f"{hl('Open this location')}.",
                    "Or type a path and press Enter.",
                ],
            ),
            "view": TooltipFormat.fmt(
                title="Original | swapped",
                body="Left of the line, the map as opened; right of it, the swaps.",
                bullets=[
                    "Drop a map here to open it.",
                    "Drag the line to compare.",
                    "Wheel: zoom. Middle button: pan. Double-click: fit.",
                    f"Click: the color there becomes the {hl('Pick')}ing swap's From.",
                ],
            ),
            "add": TooltipFormat.fmt(
                title="Add Swap",
                body="A color on the map, the color it becomes, and the band of hues that moves with it.",
                notes=["The new swap picks: click the map on the color to move."],
            ),
            "pick": TooltipFormat.fmt(title="Pick", body="On: a click on the map takes its color into From."),
            "from": TooltipFormat.fmt(
                title="From", body="The color on the map that moves.", notes=["Pick it on the map, or double-click."]
            ),
            "to": TooltipFormat.fmt(
                title="To",
                body="What the From pixels average out to, each keeping its own shading.",
                notes=["Double-click to choose."],
            ),
            "band": TooltipFormat.fmt(
                title="Band",
                body="Degrees of hue either side of From that move with it.",
                bullets=["1 to 180; 25 by default."],
            ),
            "remove": TooltipFormat.fmt(title="Remove", body="Take this swap out."),
            "output": TooltipFormat.fmt(
                title="Output map",
                body="Where Save writes the full-size result.",
                bullets=[
                    f"Fills with {hl('&lt;name&gt;_swapped')} beside the source.",
                    f"{hl('Option box')}: {hl('Choose…')}, {hl('Open this location')}.",
                ],
                notes=["Never the source itself."],
            ),
            "use": TooltipFormat.fmt(
                title="Use the result in the scene",
                body="After Save, the scene's textures that read the source read the result.",
                notes=["One undo step in the host."],
            ),
            "floor": TooltipFormat.fmt(
                title="Keep grays below",
                body="Pixels less saturated than this stay as they are: metal, white, black print.",
                bullets=["0 to 1; 0.15 by default.", "Lower it to take worn, nearly gray paint along."],
            ),
            "preview": TooltipFormat.fmt(
                title="Preview size",
                body="The longest side the preview redraws at.",
                bullets=["Larger: sharper, slower to redraw.", "Save always writes the full map."],
            ),
            "save": TooltipFormat.fmt(title="Save", body="Write the output map at the source's full size."),
        }


class ColorSwapSlots(_ColorSwapSlotsInternal, ptk.LoggingMixin):
    """Switchboard slots for ``color_swap.ui``: open a map, add swaps, save the result."""

    #: The header's help card, and its guide's shared block (``sync_tool_help.py``).
    HELP_SPEC = {
        "title": "Color Swap",
        "body": "Recolor a base color map by color pairs, its texture kept.",
        "steps": [
            "Open a map: drop it on the map view, or type its path and press Enter.",
            "<b>Add Swap</b>, then click the map on the color to move: it becomes the row's From.",
            "Set the row's <b>To</b>, and drag the line on the map to compare.",
            "<b>Save</b> writes the full map beside the source; the source is never written over.",
        ],
        "notes": ["Grays stay as they are: a pixel below <b>Keep grays below</b> (the header) keeps its color."],
    }
    DOCS_URL = DOCS_BASE_URL + "docs/tools/color_swap.md"

    tips = _ColorSwapSlotsInternal._tips()

    #: The preview sizes the header offers (the longest side, in pixels); the default is the first.
    PREVIEW_SIZES = (1024, 512, 2048)
    #: A new swap's band: degrees of hue either side of its From color that move with it.
    BAND = 25
    #: A new swap's To.
    TO = "#D9701E"
    #: How long after the last edit the preview redraws (ms), so a drag in the color editor stays smooth.
    DELAY = 120
    #: What the output map's name adds to the source's.
    SUFFIX = "_swapped"
    #: The map types a host selection's textures are kept by (``MapFactory.resolve_map_type``): the color maps.
    COLOR_MAPS = ("Base_Color", "Diffuse")
    #: Saved data: where the panel keeps its swaps between sessions (in its own settings).
    SWAPS_KEY = "swaps"

    def __init__(self, switchboard, **kwargs):
        self.sb = switchboard
        self.logger.setLevel("INFO")
        self.ui = self.sb.loaded_ui.color_swap
        self.path = ""
        self.image = None  # the map as opened (PIL)
        self._preview: Optional[np.ndarray] = None  # the map at the preview size, RGB
        self._rows: List[Dict] = []
        self._hover: Tuple[int, int] = (-1, -1)
        self._source_dir = kwargs.get("source_dir", "")
        self._sources: Dict[str, Callable[[], Iterable[str]]] = {}
        self._repoint: Optional[Callable[[str, str], int]] = None
        self._timer = QtCore.QTimer()
        self._timer.setSingleShot(True)
        self._timer.setInterval(self.DELAY)
        self._timer.timeout.connect(self.refresh)
        self.ui.run_when_ready(self._initialize_ui)

    # ---- what a host hands the panel --------------------------------------------------------------------------------
    @property
    def source_dir(self) -> str:
        """Where the map dialogs start: the host's texture folder, else the last map's."""
        return self._source_dir or os.path.dirname(self.path)

    @source_dir.setter
    def source_dir(self, value: str) -> None:
        self._source_dir = value or ""

    def register_source(self, label: str, provider: Callable[[], Iterable[str]]) -> None:
        """Offer *label* in the source field's option box: *provider* returns texture paths (read at the click, so a
        host's CURRENT selection); the panel keeps the color maps among them and opens one, asking which when there
        are several. Re-registering a label replaces its provider."""
        if not callable(provider):
            raise TypeError(f"Source {label!r} needs a callable provider, got {type(provider)}.")
        self._sources[label] = provider
        self._build_source_menu()

    def register_repoint(self, repoint: Optional[Callable[[str, str], int]]) -> None:
        """How the host's scene takes the result: ``repoint(source_path, output_path) -> count``, run after a Save
        while **Use the Result in the Scene** is on (shown once a host registers one); None takes it away."""
        self._repoint = repoint
        self._sync()

    # ---- setup ------------------------------------------------------------------------------------------------------
    def _initialize_ui(self):
        ui = self.ui
        ui.txt000.setToolTip(self.tips["source"])
        ui.txt001.setToolTip(self.tips["output"])
        ui.image_view.setToolTip(self.tips["view"])
        ui.b001.setToolTip(self.tips["add"])
        ui.chk_use.setToolTip(self.tips["use"])
        ui.chk_use.setChecked(True)
        self.sb.IconManager.set_icon(ui.b001, "add", size=(14, 14))
        ui.image_view.hovered.connect(self._on_hover)
        ui.image_view.overlay_clicked.connect(self._on_click)
        ui.image_view.set_file_drops(True)
        ui.image_view.files_dropped.connect(self._on_files_dropped)
        ui.footer.setDefaultStatusText("Open a base color map.")
        self.save_button = QtWidgets.QPushButton("Save")
        self.save_button.setToolTip(self.tips["save"])
        self.save_button.clicked.connect(self.save_output)
        ui.footer.add_widget(self.save_button, side="right", background=True, rounded=False)
        self._restore_swaps()
        self._sync()

    def header_init(self, widget):
        """The panel's own settings in the header menu: the gray floor, the preview size, the guide."""
        menu = widget.menu
        floor = menu.add(
            "QDoubleSpinBox",
            setObjectName="spn_floor",
            setPrefix="Keep grays below: ",
            set_limits=(0.0, 1.0, 0.01, 2),
            setValue=0.15,
            setToolTip=self.tips["floor"],
        )
        floor.valueChanged.connect(self._schedule)
        preview = menu.add("QComboBox", setObjectName="cmb_preview", setToolTip=self.tips["preview"])
        preview.add([(f"{size} px", size) for size in self.PREVIEW_SIZES], prefix="Preview:")
        preview.currentIndexChanged.connect(lambda *_: self._open_preview())
        widget.set_help_text(self.HELP_SPEC, url=self.DOCS_URL)  # the card, ending in its guide's link

    def txt000_init(self, widget):
        """The source field: recent maps, its actions, Enter opens a typed path."""
        self._recent_sources = self.sb.RecentValuesOption(
            wrapped_widget=widget, settings_key="color_swap_recent_sources", max_recent=10
        )
        widget.option_box.add_option(self._recent_sources)
        widget.option_box.enable_menu(add_apply_button=False, add_defaults_button=False, add_header=False)
        self._build_source_menu(widget)
        widget.editingFinished.connect(lambda: self._open_typed(widget.text()))

    def txt001_init(self, widget):
        """The output field: its actions. It fills again for each map opened: an output typed for one is not the next's."""
        widget.option_box.enable_menu(add_apply_button=False, add_defaults_button=False, add_header=False)
        menu = widget.option_box.menu
        choose = menu.add("QPushButton", setText="Choose…", setToolTip="Where the result is written.")
        choose.clicked.connect(self._choose_output)
        reveal = menu.add("QPushButton", setText="Open this location", setToolTip="Open its folder.")
        reveal.clicked.connect(lambda: self._reveal(self.ui.txt001.text()))
        widget.textEdited.connect(self._output_edited)

    def _build_source_menu(self, widget=None) -> None:
        """The source field's actions: Choose map…, one per host selection, Open this location."""
        widget = widget or getattr(self.ui, "txt000", None)
        menu = getattr(getattr(widget, "option_box", None), "menu", None) if widget is not None else None
        if menu is None:
            return  # built at txt000_init, with every source registered by then
        for item in list(getattr(self, "_source_items", [])):
            item.deleteLater()
        self._source_items = []
        choose = menu.add("QPushButton", setText="Choose map…", setToolTip="Browse for a base color map.")
        choose.clicked.connect(self._choose_source)
        self._source_items.append(choose)
        for label in self._sources:
            item = menu.add(
                "QPushButton",
                setText=f"{label}…",
                setToolTip=f"The color map the host's {label.lower()} read.",
            )
            item.clicked.connect(lambda checked=False, label=label: self.open_from(label))
            self._source_items.append(item)
        reveal = menu.add("QPushButton", setText="Open this location", setToolTip="Open its folder.")
        reveal.clicked.connect(lambda: self._reveal(self.path))
        self._source_items.append(reveal)

    # ---- the map ----------------------------------------------------------------------------------------------------
    def _choose_source(self) -> None:
        path = self.sb.file_dialog(
            file_types=[f"*.{ext}" for ext in ptk.ImgUtils.readable],
            title="Open a base color map",
            start_dir=self.source_dir or os.path.expanduser("~"),
            filter_description="Images",
            allow_multiple=False,
        )
        if path:
            self.open(path if isinstance(path, str) else path[0])

    def _on_files_dropped(self, paths: List[str]) -> None:
        """A map dropped on the view opens (the first image among the files)."""
        readable = tuple(f".{ext.lower()}" for ext in ptk.ImgUtils.readable)
        image = next((p for p in paths if os.path.isfile(p) and p.lower().endswith(readable)), None)
        if image:
            self.open(image)
        else:
            self._say("Drop an image file.")

    def _open_typed(self, text: str) -> None:
        text = (text or "").strip().strip('"')
        if text and os.path.normcase(text) != os.path.normcase(self.path) and os.path.isfile(text):
            self.open(text)

    def open_from(self, label: str) -> Optional[str]:
        """Open the color map the host's *label* selection reads; asks which when there are several."""
        provider = self._sources.get(label)
        if provider is None:
            return None
        found = []
        for path in provider() or []:
            if path and os.path.isfile(path) and ptk.MapFactory.resolve_map_type(path) in self.COLOR_MAPS:
                if path not in found:
                    found.append(path)
        if not found:
            self._say(f"No base color map in the {label.lower()}.")
            return None
        if len(found) > 1:
            names = self._named(found)
            picked = self.sb.list_input_dialog(
                list(names), title="Color Swap", label="Which map?", parent=self.ui, multi=False
            )
            if not picked:
                return None
            found = [names[picked[0]]]
        self.open(found[0])
        return found[0]

    @staticmethod
    def _named(paths: List[str]) -> Dict[str, str]:
        """``{what to call it: path}`` for a list of maps: its file name, with its folder where two share a name,
        and its whole path where two share that too. Every path keeps an entry of its own."""
        def shared(label, of) -> bool:
            return sum(of(q) == label for q in paths) > 1

        names: Dict[str, str] = {}
        for path in paths:
            name = os.path.basename(path)
            if shared(name, os.path.basename):
                name = os.path.join(os.path.basename(os.path.dirname(path)), name)
                if shared(name, lambda q: os.path.join(os.path.basename(os.path.dirname(q)), os.path.basename(q))):
                    name = path
            names[name] = path
        return names

    def open(self, path: str) -> bool:
        """Show the map at *path*, the panel's swaps applied; True once it is open."""
        try:
            image = ptk.ImgUtils.ensure_image(path)
        except Exception as error:  # noqa: BLE001 -- said, for the person to act on
            self._say(f"Can't open {os.path.basename(path)}: {error}")
            return False
        another = not self._is_source(path)
        self.path, self.image = path, image
        self.ui.txt000.setText(path)
        if getattr(self, "_recent_sources", None) is not None:
            self._recent_sources.add_recent_value(path)
        if another or not self.ui.txt001.text():  # an output typed for one map is never the next map's
            stem, ext = os.path.splitext(path)
            self.ui.txt001.setText(stem + self.SUFFIX + ext)
        self._open_preview()
        self.ui.image_view.fit()
        said = f"{os.path.basename(path)}: {image.width} x {image.height}"
        if len(image.getbands()) < 3 and image.mode != "P":
            said += " (a gray map: it has no color to swap)"
        self._say(said)
        return True

    def _is_source(self, path: str) -> bool:
        """Whether *path* is the map that is open, by whatever name it is reached (a junction, a link, another
        spelling of its folder): what Save must never write over."""
        if not self.path or not path:
            return False
        try:
            return os.path.samefile(path, self.path)
        except OSError:  # one of them is not on disk (an output not written yet)
            return os.path.normcase(os.path.abspath(path)) == os.path.normcase(os.path.abspath(self.path))

    def _open_preview(self) -> None:
        if self.image is None:
            return
        size = self._preview_size()
        preview = self.image.convert("RGB")
        preview.thumbnail((size, size))
        self._preview = np.asarray(preview)
        self.ui.image_view.set_image(self._preview)
        self.refresh()

    def _preview_size(self) -> int:
        try:
            return int(self.ui.header.menu.cmb_preview.currentData() or self.PREVIEW_SIZES[0])
        except (AttributeError, RuntimeError, TypeError, ValueError):
            return self.PREVIEW_SIZES[0]

    def _floor(self) -> float:
        try:
            return float(self.ui.header.menu.spn_floor.value())
        except (AttributeError, RuntimeError):
            return 0.15

    # ---- the swaps --------------------------------------------------------------------------------------------------
    def b001(self, widget=None):
        """Add a swap."""
        self.add_swap()

    def add_swap(self, source=None, target=None, band: Optional[int] = None) -> Dict:
        """A swap row (Pick, From, To, its band, remove), the one the next click on the map picks for.

        Parameters:
            source / target: The From / To colors (``"#RRGGBB"``, an ``(r, g, b)``, a ``QColor``); a row with no
                From moves nothing until one is picked or chosen.
            band: Degrees of hue either side of From that move (default :attr:`BAND`).
        """
        from uitk import ColorSwatch

        holder = self.ui.grp_swaps
        widget = QtWidgets.QWidget(holder)
        line = QtWidgets.QHBoxLayout(widget)
        line.setContentsMargins(0, 0, 0, 0)
        line.setSpacing(1)
        pick = QtWidgets.QPushButton("Pick", widget)
        pick.setCheckable(True)
        pick.setToolTip(self.tips["pick"])
        source_swatch = ColorSwatch(widget, color=source or "#808080")
        source_swatch.setToolTip(self.tips["from"])
        arrow = QtWidgets.QLabel(widget)
        arrow.setPixmap(self.sb.IconManager.get("arrow_right", size=(14, 14)).pixmap(14, 14))
        arrow.setAlignment(QtCore.Qt.AlignCenter)
        target_swatch = ColorSwatch(widget, color=target or self.TO)
        target_swatch.setToolTip(self.tips["to"])
        spin = QtWidgets.QSpinBox(widget)
        spin.setRange(1, 180)
        spin.setValue(int(band or self.BAND))
        spin.setSuffix("°")
        spin.setToolTip(self.tips["band"])
        remove = QtWidgets.QPushButton(widget)
        self.sb.IconManager.set_icon(remove, "close", size=(12, 12))
        remove.setToolTip(self.tips["remove"])
        for item in (pick, source_swatch, arrow, target_swatch, spin, remove):
            item.setFixedHeight(19)
            line.addWidget(item)
        pick.setFixedWidth(40)
        arrow.setFixedWidth(16)
        spin.setFixedWidth(52)
        remove.setFixedWidth(19)
        line.setStretch(1, 1)
        line.setStretch(3, 1)
        row = {"widget": widget, "pick": pick, "source": source_swatch, "target": target_swatch, "band": spin,
               "set": source is not None, "initial": source_swatch.color.name()}
        source_swatch.colorChanged.connect(lambda *_: self._mark_set(row))
        target_swatch.colorChanged.connect(self._schedule)
        spin.valueChanged.connect(self._schedule)
        pick.toggled.connect(lambda on: self._picking(row, on))
        remove.clicked.connect(lambda: self.remove_swap(row))
        layout = holder.layout()
        layout.insertWidget(layout.count() - 1, widget)  # above Add Swap
        self._rows.append(row)
        pick.setChecked(True)
        self._schedule()
        return row

    def remove_swap(self, row: Dict) -> None:
        """Take *row* out; the newest left picks next."""
        self._rows.remove(row)
        row["widget"].deleteLater()
        if row["pick"].isChecked() and self._rows:
            self._rows[-1]["pick"].setChecked(True)
        self._schedule()

    def swaps(self) -> List[Dict]:
        """The rows with a From, as :meth:`pythontk.ImgUtils.swap_colors` takes them."""
        return [
            {"from": row["source"].color.name(), "to": row["target"].color.name(), "width": row["band"].value()}
            for row in self._rows
            if row["set"]
        ]

    def _mark_set(self, row: Dict) -> None:
        """A From picked or chosen: the row moves pixels from now (a swatch settling on its own color does not)."""
        if row["source"].color.name() != row["initial"]:
            row["set"] = True
        self._schedule()

    def _picking(self, row: Dict, on: bool) -> None:
        if on:  # one row picks at a time
            for other in self._rows:
                if other is not row and other["pick"].isChecked():
                    other["pick"].setChecked(False)

    def _on_hover(self, x: int, y: int) -> None:
        self._hover = (x, y)

    def _on_click(self, key) -> None:
        """A click on the map (not an overlay) takes the color under it into the picking row's From."""
        row = next((r for r in self._rows if r["pick"].isChecked()), None)
        x, y = self._hover
        if key is not None or row is None or self._preview is None:
            return
        height, width = self._preview.shape[:2]
        if not (0 <= x < width and 0 <= y < height):
            return
        r, g, b = (int(c) for c in self._preview[y, x][:3])
        if ptk.Color(r, g, b).hsv[1] < self._floor():
            self._say(f"#{r:02X}{g:02X}{b:02X} is a gray: it has no hue to move. Pick a color, or lower Keep grays below.")
            return
        row["source"].color = QtGui.QColor(r, g, b)  # colorChanged marks the row set and redraws
        self._say(f"From #{r:02X}{g:02X}{b:02X}")

    def _restore_swaps(self) -> None:
        """The swaps the panel held last time, back as rows."""
        try:
            saved = json.loads(self.ui.settings.value(self.SWAPS_KEY, "[]") or "[]")
        except (TypeError, ValueError, AttributeError):
            saved = []
        for swap in saved if isinstance(saved, list) else []:
            if isinstance(swap, dict) and swap.get("from"):
                self.add_swap(swap["from"], swap.get("to"), swap.get("width"))
        for row in self._rows[:-1]:
            row["pick"].setChecked(False)

    def _store_swaps(self) -> None:
        try:
            self.ui.settings.setValue(self.SWAPS_KEY, json.dumps(self.swaps()))
        except AttributeError:
            pass

    # ---- the result -------------------------------------------------------------------------------------------------
    def _schedule(self, *_args) -> None:
        self._timer.start()
        self._store_swaps()
        self._sync()

    def bands(self) -> List[Optional[Dict[str, float]]]:
        """The swaps as hue bands (:meth:`pythontk.ImgUtils.swap_bands`), measured on the map as previewed. The
        same bands draw the preview and write the full map, so what is saved is what the view showed."""
        if self._preview is None:
            return []
        from PIL import Image

        return ptk.ImgUtils.swap_bands(Image.fromarray(self._preview), self.swaps(), min_saturation=self._floor())

    def swapped(self, image=None, progress=None):
        """*image* (default: the map as opened) with the swaps applied (:meth:`bands`), at its own size and mode."""
        source = self.image if image is None else image
        return ptk.ImgUtils.swap_hues(source, self.bands(), min_saturation=self._floor(), progress=progress)

    def refresh(self) -> None:
        """Redraw the preview: the original left of the wipe line, the swaps right of it."""
        view = self.ui.image_view
        if self._preview is None:
            return
        if not self.swaps():
            view.set_wipe(None)
            return
        from PIL import Image

        position = view.wipe_position()
        view.set_wipe(np.asarray(self.swapped(Image.fromarray(self._preview))), 0.5 if position is None else position)

    def _output_edited(self, *_args) -> None:
        self._sync()

    def _choose_output(self) -> None:
        start = self.ui.txt001.text() or self.path or self.source_dir
        path = self.sb.save_file_dialog(
            file_types=[f"*.{ext}" for ext in ("png", "tga", "jpg", "tif", "bmp")],
            title="Save the swapped map",
            start_dir=start,
            filter_description="Images",
        )
        if path:
            self.ui.txt001.setText(path)
            self._output_edited()

    def save_output(self) -> Optional[str]:
        """Save the result to the output field's path; then, with **Use the Result in the Scene** on, the host's
        scene reads it where it read the source."""
        written = self.save(self.ui.txt001.text().strip())
        if written and self._repoint is not None and self.ui.chk_use.isChecked():
            try:
                count = int(self._repoint(self.path, written) or 0)
            except Exception as error:  # noqa: BLE001 -- the host's refusal, said
                self._say(f"Saved {os.path.basename(written)}; the scene kept the source: {error}")
                return written
            self._say(f"Saved {os.path.basename(written)}; {count} texture(s) in the scene now read it.")
        return written

    def save(self, path: str) -> Optional[str]:
        """Write the full map with the swaps to *path*; never over the map it was opened from. Returns the path."""
        if self.image is None or not self.swaps():
            self._say("Nothing to save: open a map and add a swap.")
            return None
        if not path:
            self._say("Name the output map.")
            return None
        if self._is_source(path):
            self._say("Not over the source: name another output map.")
            return None
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
        try:
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
            # A large map is swapped a stripe of rows at a time: the bar follows it, and Esc stops it.
            with self.ui.footer.progress(total=100, text=f"Saving {os.path.basename(path)}") as update:
                result = self.swapped(progress=lambda done, rows: update(int(100 * done / max(1, rows))))
            result.save(path)
        except ptk.OperationCancelled:
            self._say("Save canceled: nothing was written.")
            return None
        except Exception as error:  # noqa: BLE001 -- said, for the person to act on
            self._say(f"Couldn't save {os.path.basename(path)}: {error}")
            return None
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        self._say(f"Saved {os.path.basename(path)}")
        return path

    # ---- state ------------------------------------------------------------------------------------------------------
    def _sync(self) -> None:
        ready = self.image is not None and bool(self.swaps())
        button = getattr(self, "save_button", None)
        if button is not None:
            button.setEnabled(ready)
        use = getattr(self.ui, "chk_use", None)
        if use is not None:
            use.setVisible(self._repoint is not None)

    def _reveal(self, path: str) -> None:
        folder = path if os.path.isdir(path) else os.path.dirname(path)
        if folder and os.path.isdir(folder):
            ptk.FileUtils.open_explorer(folder)

    def _say(self, text: str) -> None:
        self.logger.info(text)
        footer = getattr(self.ui, "footer", None)
        if footer is not None and hasattr(footer, "setText"):
            footer.setText(text)
