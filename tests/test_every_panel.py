#!/usr/bin/python
# coding=utf-8
"""Every app's panel opens unseen with nothing raised and nothing to complain of, for a
person who has opened none before (an empty home folder).

``PANELS=packer,converter`` keeps the run to those, which is what the affected run sets
for a change to an app's own files.
"""

import importlib
import os
import tempfile
import unittest
from unittest import mock

from test_panel_launcher import entry_points
from uitk.testing import PanelSweep


class TestEveryPanel(unittest.TestCase):
    def test_each_opens_and_complains_of_nothing(self):
        def opens(module, launcher):
            return lambda: getattr(importlib.import_module(module), launcher)()

        panels = {
            name: opens(module, launcher)
            for name, (module, launcher, _extras) in entry_points().items()
        }
        with tempfile.TemporaryDirectory() as home:
            folders = dict.fromkeys(("USERPROFILE", "HOME", "APPDATA", "LOCALAPPDATA"), home)
            with mock.patch.dict(os.environ, folders):
                # An app says so in its own log where its program is not installed.
                report = PanelSweep(panels, expected=["not found. "]).run()
        self.assertTrue(report.ok, report)


if __name__ == "__main__":
    unittest.main()
