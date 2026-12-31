import csv
import importlib.util
import tempfile
import unittest
from pathlib import Path


SPEC = importlib.util.spec_from_file_location("measure", Path(__file__).with_name("measure.py"))
measure = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(measure)


class MeasureTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name) / "helpdesk"
        self.root.mkdir()

    def module(self, relative, content):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    def test_nested_imports_classes_and_isolation(self):
        self.module("__init__.py", "import helpdesk.config\n")
        self.module("config.py", "VALUE = 1\n")
        self.module("solo.py", "VALUE = 1\n")
        self.module("nested/__init__.py", "from .. import config\n")
        self.module("nested/client.py", "from .. import config\nfrom helpdesk import config\nimport helpdesk.config\nfrom .contracts import Interface\nimport json\n")
        self.module("nested/contracts.py", "from typing import Protocol as P\nfrom abc import ABC\nclass Interface(P): pass\nclass Base(ABC): pass\nclass Concrete: pass\n")
        rows = {row[0]: row[1:] for row in measure.measure(self.root)}
        self.assertEqual(set(rows), {"helpdesk.config", "helpdesk.solo", "helpdesk.nested.client", "helpdesk.nested.contracts"})
        self.assertEqual(rows["helpdesk.config"], (1, 0, 0, 0, 1))
        self.assertEqual(rows["helpdesk.solo"], (0, 0, 0, 0, 1))
        self.assertEqual(rows["helpdesk.nested.client"], (0, 2, 1, 0, 0))
        self.assertEqual(rows["helpdesk.nested.contracts"][:3], (1, 0, 0))
        self.assertAlmostEqual(rows["helpdesk.nested.contracts"][3], 2 / 3)
        self.assertAlmostEqual(rows["helpdesk.nested.contracts"][4], 1 / 3)

    def test_relative_subpackage_absolute_aliases_and_self_import(self):
        self.module("target.py", "from . import target\n")
        self.module("nested/deeper/client.py", "from ...target import item\nfrom helpdesk.target import other\nfrom helpdesk import target\nimport helpdesk.target as alias\n")
        self.module("nested/abstracts.py", "import typing as t\nimport abc as a\nclass First(t.Protocol[int]): pass\nclass Second(a.ABC): pass\n")
        rows = {row[0]: row[1:] for row in measure.measure(self.root)}
        self.assertEqual(rows["helpdesk.target"], (1, 0, 0, 0, 1))
        self.assertEqual(rows["helpdesk.nested.deeper.client"], (0, 1, 1, 0, 0))
        self.assertEqual(rows["helpdesk.nested.abstracts"], (0, 0, 0, 1, 0))

    def test_csv_rounding_and_stable_output(self):
        self.module("abstracts.py", "from abc import ABC\nclass A(ABC): pass\nclass B: pass\nclass C: pass\n")
        rows = measure.measure(self.root)
        output = Path(self.temporary.name) / "out.csv"
        measure.write_csv(output, rows)
        first = output.read_bytes()
        measure.write_csv(output, rows)
        self.assertEqual(first, output.read_bytes())
        with output.open(encoding="utf-8", newline="") as stream:
            self.assertEqual(list(csv.reader(stream)), [["component", "ca", "ce", "i", "a", "d"], ["helpdesk.abstracts", "0", "0", "0.00", "0.33", "0.67"]])

    def test_empty_source_fails(self):
        self.module("__init__.py", "")
        with self.assertRaises(ValueError):
            measure.measure(self.root)


if __name__ == "__main__":
    unittest.main()
