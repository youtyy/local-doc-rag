import tempfile
import unittest
from pathlib import Path

from knowledge_base import HybridKnowledgeBase


class KnowledgeBaseTests(unittest.TestCase):
    def test_build_query_and_deduplication(self):
        with tempfile.TemporaryDirectory() as folder:
            kb = HybridKnowledgeBase(Path(folder) / "index")
            power = "<!-- Page 3 -->\nGDDR6 power supply filtering uses ferrite guidance."
            pcie = "<!-- Page 8 -->\nPCIe lanes use AC coupling capacitors."
            self.assertEqual(kb.add_markdown(power, "power.md"), 1)
            self.assertEqual(kb.add_markdown(pcie, "pcie.md"), 1)
            self.assertEqual(kb.add_markdown(power, "power.md"), 0)
            result = kb.query("GDDR6 power supply", top_k=1)
            self.assertEqual(result[0]["source"], "power.md")
            self.assertEqual(result[0]["page"], "3")

    def test_empty_query_is_safe(self):
        with tempfile.TemporaryDirectory() as folder:
            kb = HybridKnowledgeBase(Path(folder) / "index")
            kb.add_markdown("content", "one.md")
            self.assertEqual(len(kb.query("", top_k=2)), 1)


if __name__ == "__main__":
    unittest.main()
