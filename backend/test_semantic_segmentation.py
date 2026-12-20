"""Regression tests for GraphCodeBERT's non-truncating long-region handling."""
import unittest

from graphcodebert.engine import GraphCodeBERTEngine


class SemanticSegmentationTests(unittest.TestCase):
    def test_overlength_multiline_region_is_split_without_losing_source(self):
        engine = object.__new__(GraphCodeBERTEngine)

        def encode(code, language):
            if len(code) > 8:
                raise ValueError("Code region has 600 model tokens; the limit is 509.")
            return {"code": code, "language": language}

        engine._encode_fragment = encode
        source = "one\ntwo\nthree\nfour\n"
        parts = engine._encodings_for_fragment(source, "python")

        self.assertGreater(len(parts), 1)
        self.assertEqual("".join(value[0]["code"] for value in parts), source)
        self.assertTrue(all(weight > 0 for _, weight in parts))

    def test_overlength_single_line_is_explained_instead_of_truncated(self):
        engine = object.__new__(GraphCodeBERTEngine)
        engine._encode_fragment = lambda code, language: (_ for _ in ()).throw(
            ValueError("Code region has 600 model tokens; the limit is 509."))

        with self.assertRaisesRegex(ValueError, "single source line"):
            engine._encodings_for_fragment("x" * 100, "python")


if __name__ == "__main__":
    unittest.main()
