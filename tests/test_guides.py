#!/usr/bin/python
# coding=utf-8
"""Gate: every app guide's code example binds to the live API.

pythontk's ``DocAudit`` checks each fenced Python block of every page under ``docs/`` against the live objects: every attribute
chain rooted in a known name resolves, every keyword binds where the call is rooted so, every ``from extapps...
import`` exposes its names. A call on a local (``engine = SubstanceScripts(); engine.send(...)``) is not followed, nor
is a block rooted in a host (``mtk``: extapps never imports one), nor a C# or shell block.
"""
import unittest
from pathlib import Path

GUIDES = sorted((Path(__file__).resolve().parents[1] / "docs").rglob("*.md"))


class TestGuideExamples(unittest.TestCase):
    def test_the_guides_are_found(self):
        self.assertGreater(len(GUIDES), 1, "no guides found: the gate would pass on nothing")

    def test_every_guide_example_binds_to_the_live_api(self):
        import pythontk
        from pythontk import DocAudit

        import extapps

        roots = {"extapps": extapps, "ptk": pythontk, "pythontk": pythontk}
        for path in GUIDES:
            with self.subTest(guide=path.name):
                problems = DocAudit.audit_markdown(path.read_text(encoding="utf-8"), roots)
                self.assertEqual(problems, [], f"{path.name}: stale examples:\n" + "\n".join(problems))


if __name__ == "__main__":
    unittest.main()
