"""Text, JSON and Markdown reports (SPEC §4.1, §4.4, §4.5). Pure: data in, strings out.

Wording rule: never say "equivalent", "proven" or "verified". Say "no difference
found in N examples".
"""

from __future__ import annotations

from typing import Any

from pytest_lockstep.canon import describe, render
from pytest_lockstep.engine import Difference, Report, Result

ORDER = {"changed": 0, "order-only": 1, "same": 2, "skipped": 3}
LABEL = {"changed": "CHANGED", "order-only": "ORDER", "same": "SAME", "skipped": "SKIPPED"}
COLOUR = {"changed": "31", "order-only": "35", "same": "32", "skipped": "33"}
MARKER = "<!-- lockstep-report -->"
FOOTER = "No difference found is evidence, not proof."


def ordered(results: list[Result]) -> list[Result]:
    return sorted(results, key=lambda r: (ORDER[r.status], r.entry.key))


def render_arguments(mutated: Any) -> str:
    """The (args, kwargs) tree of a call as ``a, b, name=value``."""
    try:
        args_tree, kwargs_tree = mutated[1]
        parts = [render(a) for a in args_tree[1]]
        parts += [f"{k}={render(v)}" for k, v in kwargs_tree[1]]
    except (TypeError, ValueError, IndexError):
        return render(mutated)
    return ", ".join(parts)


def _mutation(mutated: Any) -> str:
    return "" if mutated is None else f"; arguments became {render_arguments(mutated)}"


def outcome_lines(diff: Difference) -> tuple[str, str]:
    before = describe(diff.base) + _mutation(diff.base_mutated)
    now = describe(diff.head) + _mutation(diff.head_mutated)
    if diff.base_mutated is not None or diff.head_mutated is not None:
        if diff.base_mutated is None:
            before += "; arguments unchanged"
        if diff.head_mutated is None:
            now += "; arguments unchanged"
    return before, now


def _short(sha: str) -> str:
    return sha[:7]


def header(report: Report) -> str:
    head = _short(report.head_sha) + (" + working tree" if report.head_worktree else "")
    n = len(report.results)
    noun = "function" if n == 1 else "functions"
    base = _short(report.base_sha)
    return f"Lockstep {report.version}: base {base}, head {head} ({n} {noun} checked)"


def summary(report: Report) -> str:
    c = report.counts
    parts = [f"{c['changed']} changed"]
    if c["order-only"]:
        parts.append(f"{c['order-only']} order-only")
    parts += [f"{c['same']} same", f"{c['skipped']} skipped", f"{report.seconds:.1f} s"]
    return " · ".join(parts)


def text(report: Report, color: bool = False) -> str:
    def paint(status: str, label: str) -> str:
        return f"\033[{COLOUR[status]}m{label}\033[0m" if color else label

    lines = [header(report), ""]
    for r in ordered(report.results):
        e = r.entry
        label = paint(r.status, f"{LABEL[r.status]:<8}")
        where = f"{e.file}:{e.line}"
        if r.status == "same":
            lines.append(f"{label} {e.key}  no difference found in {r.examples} examples")
        elif r.status == "skipped":
            detail = f": {r.detail}" if r.detail else ""
            lines.append(f"{label} {e.key}  {where}  {r.reason}{detail}")
        else:
            note = "  dict key order differs" if r.status == "order-only" else ""
            lines.append(f"{label} {e.key}  {where}{note}")
            if r.difference is not None:
                before, now = outcome_lines(r.difference)
                lines += [
                    f"  {r.difference.call}",
                    f"    before: {before}",
                    f"    now:    {now}",
                ]
            if r.emitted_test:
                lines.append(f"  test written to {r.emitted_test}")
            elif r.no_test_reason:
                lines.append(f"  no test emitted: {r.no_test_reason}")
    if not report.results:
        lines.append("No changed functions.")
    lines.append("")
    for warning in report.warnings:
        lines.append(f"warning: {warning}")
    lines.append(summary(report))
    return "\n".join(lines) + "\n"
