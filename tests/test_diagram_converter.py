import tempfile
import unittest
from pathlib import Path

from diagram_converter import convert, to_mermaid, to_plantuml


DESCRIPTION = "User: User\nAgent: Agent\nUser --> Agent: query"


class DiagramConverterTests(unittest.TestCase):
    def test_text_formats(self):
        self.assertIn('User["User"]', to_mermaid(DESCRIPTION))
        self.assertIn("User --> Agent : query", to_plantuml(DESCRIPTION))

    def test_convert_creates_assets(self):
        with tempfile.TemporaryDirectory() as folder:
            paths = convert(DESCRIPTION, Path(folder), "flow")
            self.assertTrue(Path(paths["mermaid"]).exists())
            self.assertTrue(Path(paths["plantuml"]).exists())
            self.assertTrue(Path(paths["png"]).exists())


if __name__ == "__main__":
    unittest.main()
