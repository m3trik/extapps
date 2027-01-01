# !/usr/bin/python
# coding=utf-8
"""The one Model File row the script panels share.

A standalone panel has no scene to send, so what its script runs on is a file
the person picks: Marmoset, Substance and Unity Scripts each open with this row.
A panel gives it only its words, the file types its app reads and, for one that
remembers its files, the name they are saved under.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import TYPE_CHECKING, Optional, Sequence

if TYPE_CHECKING:  # annotation only
    from uitk import ParamPanelSlots


class ModelFileRow(object):
    """A labeled path field with a browse button, at the top of ``grp_process``.

    Attributes:
        widget: The row (a panel shows and hides it).
        label: Its label.
        edit: Its field.
    """

    #: The model formats most importers read (Toolbag's and Unity's both).
    FILE_TYPES = (
        "*.fbx",
        "*.obj",
        "*.usd",
        "*.usdc",
        "*.usda",
        "*.abc",
        "*.gltf",
        "*.glb",
        "*.ply",
    )

    def __init__(
        self,
        panel: "ParamPanelSlots",
        placeholder: str,
        tooltip: str,
        title: str,
        path: str = "",
        label: str = "Model File:",
        file_types: Sequence[str] = FILE_TYPES,
        saved_as: str = "",
    ) -> None:
        """Build the row and insert it.

        Parameters:
            panel: The panel it is on.
            placeholder: What the empty field says.
            tooltip: What the field takes.
            title: The file browser's title.
            path: The file it starts on.
            label: The row's label.
            file_types: The browser's patterns.
            saved_as: The field's saved name: its value and its recent files are
                kept under it, and its buttons are the option box's (recent,
                browse). Without one it has a plain browse button.
        """
        self._panel = panel
        self._title = title
        self._file_types = list(file_types)
        self._saved = bool(saved_as)
        row = panel.label_row(label)
        self.widget, self.label = row.widget, row.label
        self.edit = row.add_line(placeholder, tooltip, path)
        if saved_as:
            self.edit.setObjectName(saved_as)
            # The field is in its row by now, so the option box that wraps it
            # fills the row (ParamPanelSlots._build_output_dir_row says why).
            self.edit.option_box.recent(
                settings_key=f"{saved_as}_recent",
                auto_record=True,
                display_format="auto",
            )
            self.edit.option_box.set_action(
                callback=self.browse,
                icon="folder",
                tooltip="Browse for a model file",
                settings_key=False,
            )
        else:
            row.add_button("...", lambda *_: self.browse())
        panel.ui.grp_process.layout().insertWidget(0, self.widget)

    @property
    def path(self) -> str:
        """The file in the field, ``""`` when it is blank."""
        return self.edit.text().strip()

    def set_path(self, path: Optional[str]) -> None:
        """Put *path* in the field, and in its recent files when it keeps them."""
        self.edit.setText(path or "")
        if self._saved:
            self._panel._record_recent(self.edit, path or "")

    def browse(self) -> None:
        """Ask for a file, from the current one's folder; none chosen keeps it."""
        current = self.path
        try:
            chosen = self._panel.sb.file_dialog(
                file_types=self._file_types,
                title=self._title,
                start_dir=os.path.dirname(current) if current else str(Path.home()),
                allow_multiple=False,
            )
        except Exception:  # noqa: BLE001 -- no dialog to show: the field can still be typed in
            chosen = None
        if chosen:
            self.set_path(chosen)
