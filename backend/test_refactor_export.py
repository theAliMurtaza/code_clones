"""Regression tests for conservative, non-executing refactor package creation."""
import io
import json
import unittest
import zipfile
from types import SimpleNamespace

from refactor_export import create_refactor_package


def source(filename, content, language="python"):
    return SimpleNamespace(filename=filename, content=content, language=language)


def pair(file_a, range_a, file_b, range_b, clone_type="Type-1", identifier=None):
    return SimpleNamespace(id=identifier, file_a=file_a, file_b=file_b,
                           lines_a_start=range_a[0], lines_a_end=range_a[1],
                           lines_b_start=range_b[0], lines_b_end=range_b[1],
                           clone_type=clone_type)


class RefactorExportTests(unittest.TestCase):
    def unpack(self, package):
        with zipfile.ZipFile(io.BytesIO(package)) as archive:
            return {name: archive.read(name).decode("utf-8") for name in archive.namelist()}

    def test_removes_only_adjacent_identical_redefinition(self):
        code = "def value(x):\n    return x + 1\n\n# copied by mistake\ndef value(x):\n    return x + 1\n"
        package, report = create_refactor_package(
            [source("project/main.py", code)],
            [pair("project/main.py", (1, 2), "project/main.py", (5, 6))],
        )
        contents = self.unpack(package)
        self.assertEqual(contents["project/main.py"], "\n# copied by mistake\ndef value(x):\n    return x + 1\n")
        self.assertEqual(report["automatic_change_count"], 1)
        self.assertEqual(json.loads(contents["CLONESCOPE_REFACTOR_REPORT.json"])["automatic_change_count"], 1)

    def test_type2_same_file_delegates_to_earlier_canonical_function(self):
        code = "def value(x):\n    return x + 1\n\ndef other(x):\n    return x + 1\n"
        package, report = create_refactor_package(
            [source("a.py", code)],
            [pair("a.py", (1, 2), "a.py", (4, 5), "Type-2")],
        )
        contents = self.unpack(package)
        improved = "def value(x):\n    return x + 1\n\ndef other(x):\n    return value(x)\n"
        self.assertEqual(contents["a.py"], improved)
        self.assertEqual(report["automatic_change_count"], 1)
        self.assertEqual(report["automatic_changes"][0]["action"], "replaced_with_compatibility_wrapper")
        from detector import UploadedFile, run_detection
        class StructuralEngine: is_fine_tuned = False
        result = run_detection([UploadedFile("a.py", improved)], threshold=.8, engine=StructuralEngine())
        self.assertEqual(result.clone_pairs, [])

    def test_preserves_cross_file_copy(self):
        code = "def value(x):\n    return x + 1\n"
        package, report = create_refactor_package(
            [source("a.py", code), source("b.py", code)],
            [pair("a.py", (1, 2), "b.py", (1, 2), "Type-1")],
        )
        contents = self.unpack(package)
        self.assertEqual(contents["a.py"], code)
        self.assertEqual(contents["b.py"], code)
        self.assertEqual(report["automatic_change_count"], 0)
        self.assertTrue(report["unchanged_candidates"])

    def test_type3_compatible_same_file_function_is_consolidated(self):
        code = "def a(x):\n    return x + 1\n\ndef b(x):\n    return x + 2\n"
        package, report = create_refactor_package(
            [source("a.py", code)],
            [pair("a.py", (1, 2), "a.py", (4, 5), "Type-3")],
        )
        self.assertEqual(report["automatic_change_count"], 1)
        self.assertEqual(report["automatic_changes"][0]["clone_type"], "Type-3")
        self.assertEqual(self.unpack(package)["a.py"], "def a(x):\n    return x + 1\n\ndef b(x):\n    return a(x)\n")

    def test_type4_requires_explicit_approval(self):
        code = "def a(x):\n    return x + 1\n\ndef b(x):\n    return x + 2\n"
        candidate = pair("a.py", (1, 2), "a.py", (4, 5), "Type-4", "candidate-4")
        _, unapproved = create_refactor_package([source("a.py", code)], [candidate])
        self.assertEqual(unapproved["automatic_change_count"], 0)
        self.assertEqual(unapproved["type4_approval_candidates"][0]["status"], "needs_approval")
        package, approved = create_refactor_package([source("a.py", code)], [candidate], ["candidate-4"])
        self.assertEqual(approved["automatic_change_count"], 1)
        self.assertEqual(approved["automatic_changes"][0]["clone_type"], "Type-4")
        self.assertEqual(self.unpack(package)["a.py"], "def a(x):\n    return x + 1\n\ndef b(x):\n    return a(x)\n")

    def test_preview_fallback_type4_id_is_stable_across_rebuilt_pairs(self):
        code = "def a(x):\n    return x + 1\n\ndef b(x):\n    return x + 2\n"
        first_pair = pair("a.py", (1, 2), "a.py", (4, 5), "Type-4")
        _, preview = create_refactor_package([source("a.py", code)], [first_pair])
        candidate_id = preview["type4_approval_candidates"][0]["id"]
        rebuilt_pair = pair("a.py", (1, 2), "a.py", (4, 5), "Type-4")
        _, accepted = create_refactor_package([source("a.py", code)], [rebuilt_pair], [candidate_id])
        self.assertEqual(accepted["automatic_change_count"], 1)

    def test_never_allows_archive_path_escape(self):
        with self.assertRaisesRegex(ValueError, "Unsafe"):
            create_refactor_package([source("../escape.py", "x = 1\n")], [])


if __name__ == "__main__":
    unittest.main()
