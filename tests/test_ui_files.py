#!/usr/bin/python
# coding=utf-8
"""What every app's ``.ui`` file holds to."""

import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

PKG = Path(__file__).resolve().parent.parent / "extapps"


class TestGridItemsAreInReadingOrder(unittest.TestCase):
    """Tab goes through a panel's widgets as its ``.ui`` lists them, and Qt Designer
    lists a grid's in the order they were dropped."""

    def test_every_grid_lists_its_items_by_row_then_column(self):
        paths = sorted(PKG.rglob("*.ui"))
        self.assertTrue(paths, f"no .ui file under {PKG}")
        offenders = []
        for path in paths:
            for layout in ET.parse(path).iter("layout"):
                cells = [
                    (int(item.get("row", 0)), int(item.get("column", 0)))
                    for item in layout.findall("item")
                ]
                if cells != sorted(cells):
                    offenders.append(f"{path.name}:{layout.get('name')}")
        self.assertEqual(offenders, [], "list each grid's <item>s in reading order")


class TestLogsAreLogPanes(unittest.TestCase):
    """An app's folding log is uitk's ``LogPane``, one widget that brings its text area
    and keeps links from blanking it, not a group and a text view laid out by hand."""

    def test_no_group_holds_only_a_text_view(self):
        offenders = []
        for path in sorted(PKG.rglob("*.ui")):
            for group in ET.parse(path).iter("widget"):
                inside = [w.get("class", "") for w in group.iter("widget")][1:]
                if (
                    group.get("class") == "CollapsableGroup"
                    and len(inside) == 1
                    and inside[0] in ("QTextBrowser", "QTextEdit", "QPlainTextEdit")
                ):
                    offenders.append(f"{path.name}:{group.get('name')}")
        self.assertEqual(offenders, [], "make it uitk's LogPane")


class TestSizesAgree(unittest.TestCase):
    """A widget's minimum is never over its maximum: Qt takes the minimum, so the file
    says a height the panel does not have."""

    def test_no_minimum_is_over_its_maximum(self):
        offenders = []
        for path in sorted(PKG.rglob("*.ui")):
            for widget in ET.parse(path).iter("widget"):
                size = {
                    prop.get("name"): [int(side.text) for side in prop.find("size")]
                    for prop in widget.findall("property")
                    if prop.get("name") in ("minimumSize", "maximumSize")
                }
                if len(size) == 2 and any(
                    low > high
                    for low, high in zip(size["minimumSize"], size["maximumSize"])
                ):
                    offenders.append(f"{path.name}:{widget.get('name')}")
        self.assertEqual(offenders, [], "make the maximum the minimum")


if __name__ == "__main__":
    unittest.main()
