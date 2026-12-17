"""Create conservative, reviewable clone-refactor ZIP packages.

Clone detection describes similarity; it does not prove a safe rewrite. This
module therefore only makes AST-constrained Python changes:

* remove an earlier, superseded Type-1 duplicate definition; and
* replace compatible same-file Type-2 and Type-3 functions with small
  compatibility wrappers that delegate to the earlier canonical implementation;
  and
* apply the same constrained delegation for a Type-4 candidate only after the
  user explicitly approves it.

Nothing is executed and all unsupported languages or function shapes are
preserved byte-for-byte in the downloadable package.
"""

from __future__ import annotations

import ast
import hashlib
import io
import json
import zipfile
from dataclasses import dataclass, asdict
from pathlib import PurePosixPath
from typing import Iterable


@dataclass(frozen=True)
class RefactorChange:
    file: str
    removed_lines: list[int]
    kept_lines: list[int]
    reason: str
    clone_type: str
    action: str


def _safe_member_name(filename: str) -> str:
    """Return a relative archive member name, never a filesystem path."""
    value = filename.replace("\\", "/").lstrip("/")
    path = PurePosixPath(value)
    if not value or path.is_absolute() or ".." in path.parts:
        raise ValueError("Unsafe uploaded source path")
    return str(path)


def _gap_is_comments_or_blank(lines: list[str], first_end: int, second_start: int) -> bool:
    return all(not line.strip() or line.lstrip().startswith("#")
               for line in lines[first_end:second_start - 1])


def _top_level_function_at(module: ast.Module, start: int, end: int):
    for node in module.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.lineno == start and node.end_lineno == end:
            return node
    return None


def _same_python_function(left: ast.AST, right: ast.AST) -> bool:
    # AST comparison intentionally ignores comments/formatting but retains names,
    # defaults, decorators and every executable node.
    return ast.dump(left, annotate_fields=True, include_attributes=False) == ast.dump(
        right, annotate_fields=True, include_attributes=False
    )


def _function_args(node: ast.FunctionDef) -> list[ast.arg] | None:
    """Return plain positional arguments, or None for unsafe wrapper shapes."""
    args = node.args
    if args.vararg or args.kwarg or args.kwonlyargs:
        return None
    # Positional-only and ordinary positional parameters can be passed in order.
    return [*args.posonlyargs, *args.args]


def _can_delegate(source_lines: list[str], canonical: ast.AST, duplicate: ast.AST) -> tuple[bool, str]:
    if not isinstance(canonical, ast.FunctionDef) or not isinstance(duplicate, ast.FunctionDef):
        return False, "Only synchronous top-level Python functions can be delegated automatically"
    if canonical.name == duplicate.name:
        return False, "Functions with the same name cannot delegate without recursive rebinding"
    if canonical.decorator_list or duplicate.decorator_list:
        return False, "Decorated functions may change binding behavior"
    if ast.get_docstring(canonical) or ast.get_docstring(duplicate):
        return False, "Functions with docstrings are preserved to avoid changing public metadata"
    if any(isinstance(child, (ast.Yield, ast.YieldFrom, ast.Await)) for child in ast.walk(canonical)):
        return False, "Generator or async behavior requires a language-aware adapter"
    if any(isinstance(child, (ast.Yield, ast.YieldFrom, ast.Await)) for child in ast.walk(duplicate)):
        return False, "Generator or async behavior requires a language-aware adapter"
    canonical_args, duplicate_args = _function_args(canonical), _function_args(duplicate)
    if canonical_args is None or duplicate_args is None or len(canonical_args) != len(duplicate_args):
        return False, "Function signatures cannot be delegated positionally"
    # Keep the original header (annotations and defaults). Multi-line signatures
    # cannot be replaced without a CST formatter, so leave them for review.
    header = source_lines[duplicate.lineno - 1].rstrip("\r\n")
    if not header.rstrip().endswith(":"):
        return False, "Multi-line or inline function signature requires review"
    return True, ""


def _delegate_wrapper(source_lines: list[str], canonical: ast.FunctionDef, duplicate: ast.FunctionDef) -> str:
    """Create a tiny wrapper retaining the duplicate's external function name."""
    header = source_lines[duplicate.lineno - 1]
    args = _function_args(duplicate) or []
    first_body = source_lines[duplicate.body[0].lineno - 1]
    whitespace = first_body[:len(first_body) - len(first_body.lstrip(" \t"))]
    call = ", ".join(arg.arg for arg in args)
    newline = "\r\n" if header.endswith("\r\n") else "\n"
    return f"{header.rstrip()}\n{whitespace}return {canonical.name}({call}){newline}"


def _plan_for(pair: object) -> dict:
    if pair.clone_type == "Type-3":
        action = "Extract the common statements into a shared helper; model added/removed statements as parameters, callbacks, or a strategy."
    else:
        action = "Choose a canonical implementation only after test-backed equivalence checks, then migrate callers and remove the alternate implementation."
    return {
        "files": [pair.file_a, pair.file_b],
        "lines": [[pair.lines_a_start, pair.lines_a_end], [pair.lines_b_start, pair.lines_b_end]],
        "clone_type": pair.clone_type,
        "status": "review_required",
        "recommended_action": action,
    }


def _pair_key(pair: object) -> str:
    """Return the persisted pair ID, or a deterministic fallback for previews/tests."""
    identifier = getattr(pair, "id", None)
    if identifier is not None:
        return str(identifier)
    identity = "|".join(str(value) for value in (
        getattr(pair, "clone_type", ""),
        getattr(pair, "file_a", ""), getattr(pair, "lines_a_start", ""), getattr(pair, "lines_a_end", ""),
        getattr(pair, "file_b", ""), getattr(pair, "lines_b_start", ""), getattr(pair, "lines_b_end", ""),
    ))
    return "preview-" + hashlib.sha256(identity.encode("utf-8")).hexdigest()[:16]


def conservative_python_refactor(
    source: str,
    pairs: Iterable[object],
    filename: str,
    approved_type4_ids: set[str],
) -> tuple[str, list[RefactorChange], list[dict], set[str]]:
    """Apply AST-constrained Type-1 through approved-Type-4 Python rewrites."""
    source_lines = source.splitlines(keepends=True)
    try:
        module = ast.parse(source)
    except SyntaxError:
        return source, [], [{"file": filename, "status": "unchanged", "reason": "Python source could not be parsed"}], set()

    removals, replacements, changes, skipped, handled_pairs = set(), {}, [], [], set()
    for pair in pairs:
        if pair.file_a != filename or pair.file_b != filename:
            continue
        ranges = sorted(((pair.lines_a_start, pair.lines_a_end), (pair.lines_b_start, pair.lines_b_end)))
        (first_start, first_end), (second_start, second_end) = ranges
        first = _top_level_function_at(module, first_start, first_end)
        second = _top_level_function_at(module, second_start, second_end)
        pair_key = _pair_key(pair)
        automated_type = pair.clone_type in {"Type-1", "Type-2", "Type-3"}
        approved_type4 = pair.clone_type == "Type-4" and pair_key in approved_type4_ids
        if not automated_type and not approved_type4:
            continue
        if not first or not second:
            skipped.append({"file": filename, "lines": ranges, "status": "unchanged",
                            "reason": "Only top-level Python functions can be refactored automatically"})
            continue
        if pair.clone_type == "Type-1" and (first.name != second.name or first.decorator_list or second.decorator_list):
            skipped.append({"file": filename, "lines": ranges, "status": "unchanged",
                            "reason": "Functions differ in name or use decorators"})
            continue
        if pair.clone_type == "Type-1" and not _same_python_function(first, second):
            skipped.append({"file": filename, "lines": ranges, "status": "unchanged",
                            "reason": "Definitions are not identical Python ASTs"})
            continue
        if pair.clone_type == "Type-1" and not _gap_is_comments_or_blank(source_lines, first_end, second_start):
            skipped.append({"file": filename, "lines": ranges, "status": "unchanged",
                            "reason": "Executable code occurs between definitions"})
            continue
        if pair.clone_type == "Type-1":
            span = set(range(first_start, first_end + 1))
            if removals & span or second_start in replacements:
                continue
            removals.update(span)
            handled_pairs.add(pair_key)
            changes.append(RefactorChange(
                file=filename, removed_lines=[first_start, first_end], kept_lines=[second_start, second_end],
                clone_type="Type-1", action="removed_redundant_definition",
                reason="Removed an adjacent duplicate top-level definition already superseded by the later identical definition",
            ))
            continue

        valid, reason = _can_delegate(source_lines, first, second)
        duplicate_span = set(range(second_start, second_end + 1))
        if not valid or duplicate_span & removals or second_start in replacements:
            skipped.append({"file": filename, "lines": ranges, "status": "unchanged", "reason": reason or "Overlapping refactor candidate"})
            continue
        replacements[second_start] = (second_end, _delegate_wrapper(source_lines, first, second))
        handled_pairs.add(pair_key)
        action = {
            "Type-2": "replaced_with_compatibility_wrapper",
            "Type-3": "consolidated_near_miss_with_compatibility_wrapper",
            "Type-4": "consolidated_user_approved_semantic_candidate",
        }[pair.clone_type]
        reason_text = {
            "Type-2": f"Replaced duplicate implementation with a wrapper that delegates to earlier canonical function '{first.name}'",
            "Type-3": f"Consolidated Type-3 candidate into earlier canonical function '{first.name}'; run tests before accepting this automated refactor",
            "Type-4": f"Applied user-approved Type-4 consolidation into earlier canonical function '{first.name}'; run tests before accepting this refactor",
        }[pair.clone_type]
        changes.append(RefactorChange(
            file=filename, removed_lines=[second_start, second_end], kept_lines=[first_start, first_end],
            clone_type=pair.clone_type, action=action, reason=reason_text,
        ))

    if not removals and not replacements:
        return source, changes, skipped, handled_pairs
    output, number = [], 1
    while number <= len(source_lines):
        if number in replacements:
            end, replacement = replacements[number]
            output.append(replacement)
            number = end + 1
        elif number in removals:
            number += 1
        else:
            output.append(source_lines[number - 1])
            number += 1
    return "".join(output), changes, skipped, handled_pairs


def build_refactor_result(
    source_files: Iterable[object],
    clone_pairs: Iterable[object],
    approved_type4_ids: Iterable[str] = (),
) -> tuple[dict[str, str], dict]:
    """Build refactored source content and a report without writing a ZIP."""
    pairs = list(clone_pairs)
    approved_type4 = {str(identifier) for identifier in approved_type4_ids}
    changes: list[RefactorChange] = []
    unchanged: list[dict] = []
    review_plans: list[dict] = []
    handled_pairs: set[str | int] = set()
    rewritten_files: dict[str, str] = {}

    for source in source_files:
        filename = _safe_member_name(source.filename)
        relevant = [pair for pair in pairs if pair.file_a == filename or pair.file_b == filename]
        if source.language == "python":
            revised, file_changes, skipped, handled = conservative_python_refactor(
                source.content, relevant, filename, approved_type4
            )
            rewritten_files[filename] = revised
            changes.extend(file_changes)
            unchanged.extend(skipped)
            handled_pairs.update(handled)
        else:
            rewritten_files[filename] = source.content

    for pair in pairs:
        pair_key = _pair_key(pair)
        if pair_key in handled_pairs:
            continue
        if pair.clone_type in {"Type-3", "Type-4"}:
            review_plans.append(_plan_for(pair))
        else:
            unchanged.append({
                "files": [pair.file_a, pair.file_b],
                "lines": [[pair.lines_a_start, pair.lines_a_end], [pair.lines_b_start, pair.lines_b_end]],
                "clone_type": pair.clone_type,
                "status": "unchanged",
                "reason": "Requires a language-aware, developer-reviewed refactor; automatic removal could change behaviour or imports",
            })

    report = {
        "format": "clonescope-reviewable-refactor-v2",
        "automatic_changes": [asdict(change) for change in changes],
        "automatic_change_count": len(changes),
        "detected_clone_pairs": len(pairs),
        "unchanged_candidates": unchanged,
        "review_plans": review_plans,
        "approved_type4_ids": sorted(approved_type4),
        "type4_approval_candidates": [
            {
                "id": _pair_key(pair),
                "files": [pair.file_a, pair.file_b],
                "lines": [[pair.lines_a_start, pair.lines_a_end], [pair.lines_b_start, pair.lines_b_end]],
                "eligible": pair.file_a == pair.file_b,
                "status": "approved" if _pair_key(pair) in approved_type4 else "needs_approval",
                "note": "Only same-file, compatible top-level Python functions can be consolidated in this version.",
            }
            for pair in pairs if pair.clone_type == "Type-4"
        ],
        "safety_policy": "Type-1 definitions are removed when mechanically redundant. Compatible same-file Type-2/Type-3 functions delegate to a canonical implementation. Type-4 is applied only after explicit approval. Test every generated package before use.",
    }
    return rewritten_files, report


def create_refactor_package(
    source_files: Iterable[object],
    clone_pairs: Iterable[object],
    approved_type4_ids: Iterable[str] = (),
) -> tuple[bytes, dict]:
    """Build an in-memory ZIP with refactored sources and the review report."""
    rewritten_files, report = build_refactor_result(source_files, clone_pairs, approved_type4_ids)
    readme = """# CloneScope improved-code package

This package preserves every uploaded source path and applies AST-constrained
Type-1/Type-2/Type-3 Python refactors. Review the generated files, run your
project tests, and inspect `CLONESCOPE_REFACTOR_REPORT.json` before use.

Type-4 candidates are only applied after explicit approval. A clone score is not
proof of equivalence, so callers, imports and behaviour must be tested before
using any generated package.
"""
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as bundle:
        for filename, content in sorted(rewritten_files.items()):
            bundle.writestr(filename, content)
        bundle.writestr("CLONESCOPE_REFACTOR_REPORT.json", json.dumps(report, indent=2) + "\n")
        bundle.writestr("CLONESCOPE_REFACTOR_README.md", readme)
    return archive.getvalue(), report
