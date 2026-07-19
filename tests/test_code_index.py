import tempfile
import unittest
from pathlib import Path

from code_index import build, query, safe_source


class CodeIndexTests(unittest.TestCase):
    def test_build_and_query(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / "source"
            root.mkdir()
            (root / "motor.py").write_text("def pid_control(error):\n    return error * 2\n", encoding="utf-8")
            index = Path(folder) / "code.json"
            result = build(root, index)
            self.assertEqual(result["files"], 1)
            self.assertEqual(query(index, "pid control", 1)[0]["symbol"], "pid_control")

    def test_secret_filenames_are_excluded(self):
        self.assertFalse(safe_source(Path("project/.env")))
        self.assertFalse(safe_source(Path("project/node_modules/app.js")))


if __name__ == "__main__":
    unittest.main()
