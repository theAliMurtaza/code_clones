import json
import tempfile
import unittest
from pathlib import Path

from benchmark_reporting import load_benchmarks


class BenchmarkReportingTests(unittest.TestCase):
    def test_measured_splits_produce_macro_and_pooled_metrics(self):
        with tempfile.TemporaryDirectory() as tmp:
            artifact = Path(tmp) / "model.json"
            artifact.write_text(json.dumps({
                "encoder": "test-encoder", "scope": "Java held-out evaluation", "elapsed_seconds": 12.5,
                "validated_language_pairs": ["java:java"], "limitations": "held-out only",
                "validation": {"tp": 8, "fp": 2, "fn": 2, "tn": 8, "examples": 20,
                               "precision": .8, "recall": .8, "f1": .8},
                "test": {"tp": 6, "fp": 0, "fn": 4, "tn": 10, "examples": 20,
                         "precision": 1., "recall": .6, "f1": .75},
            }), encoding="utf-8")
            result = load_benchmarks(artifact)
        self.assertEqual(result["summary"]["evaluation_count"], 2)
        self.assertAlmostEqual(result["summary"]["macro"]["f1"], .775)
        self.assertEqual(result["summary"]["pooled"]["tp"], 14)
        self.assertAlmostEqual(result["summary"]["pooled"]["precision"], .875)

    def test_invalid_or_missing_artifact_has_no_invented_metrics(self):
        result = load_benchmarks(Path("does-not-exist.json"))
        self.assertEqual(result["runs"], [])
        self.assertIsNone(result["summary"]["macro"])


if __name__ == "__main__":
    unittest.main()
