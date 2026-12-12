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


def outcome_json(outcome: tuple[Any, ...], mutated: Any) -> dict[str, Any]:
    kind = outcome[0]
    obj: dict[str, Any] = {"kind": kind}
    if kind == "return":
        obj["repr"] = render(outcome[1])
    elif kind == "raise":
        obj["type"] = outcome[1]
        obj["message"] = outcome[2]
    elif kind == "timeout":
        obj["seconds"] = outcome[1]
    elif kind == "blocked":
        obj["event"] = outcome[1]
    elif kind == "crash":
        obj["returncode"] = outcome[1]
    elif kind == "too-large":
        obj["bytes"] = outcome[1]
    if mutated is not None:
        obj["mutated"] = render_arguments(mutated)
    return obj


def function_json(r: Result) -> dict[str, Any]:
    e = r.entry
    counterexample = None
    if r.difference is not None:
        d = r.difference
        counterexample = {
            "call": d.call,
            "base": outcome_json(d.base, d.base_mutated),
            "head": outcome_json(d.head, d.head_mutated),
        }
    return {
        "key": e.key,
        "file": e.file,
        "line": e.line,
        "status": r.status,
        "reason": r.reason if r.status == "skipped" else None,
        "detail": r.detail if r.status == "skipped" else (r.no_test_reason or None),
        "examples": r.examples,
        "rejected": dict(r.rejected),
        "counterexample": counterexample,
        "emitted_test": r.emitted_test,
        "seconds": round(r.seconds, 3),
    }


def to_json(report: Report) -> dict[str, Any]:
    """The schema-1 JSON report (SPEC §4.4)."""
    return {
        "schema": 1,
        "lockstep": report.version,
        "python": report.python,
        "base": {"ref": report.base_ref, "sha": report.base_sha},
        "head": {
            "ref": report.head_ref,
            "sha": report.head_sha,
            "worktree": report.head_worktree,
        },
        "settings": dict(report.settings),
        "verdict": report.verdict,
        "counts": report.counts,
        "warnings": list(report.warnings),
        "functions": [function_json(r) for r in sorted(report.results, key=lambda r: r.entry.key)],
    }


def _plural(n: int, word: str) -> str:
    return f"{n} {word}" if n == 1 else f"{n} {word}s"


def markdown(report: Report) -> str:
    """The PR comment (SPEC §4.5). Its first line is the marker."""
    c = report.counts
    refs = f"(base {_short(report.base_sha)} → head {_short(report.head_sha)})"
    checked = c["changed"] + c["order-only"] + c["same"]
    if c["changed"]:
        verdict = f"**Lockstep: {_plural(c['changed'], 'function')} changed behaviour** {refs}"
    elif c["order-only"]:
        verdict = (
            f"**Lockstep: dict key order changed in {_plural(c['order-only'], 'function')}**, "
            f"no other behaviour change found {refs}"
        )
    elif checked:
        each = report.settings.get("max_examples", 0)
        verdict = (
            f"**Lockstep: no behaviour change found** in {_plural(checked, 'function')} "
            f"({each} examples each) {refs}"
        )
    else:
        verdict = f"**Lockstep: nothing checked** {refs}"
    lines = [MARKER, verdict, ""]
    rest: list[Result] = []
    for r in ordered(report.results):
        if r.status not in ("changed", "order-only") or r.difference is None:
            rest.append(r)
            continue
        e = r.entry
        before, now = outcome_lines(r.difference)
        note = " (dict key order only)" if r.status == "order-only" else ""
        lines += [
            f"### {e.key}{note}",
            f"`{e.file}:{e.line}`",
            "",
            "```python",
            r.difference.call,
            f"# before: {before}",
            f"# now:    {now}",
            "```",
        ]
        if r.emitted_test:
            lines.append(f"Regression test: `{r.emitted_test}`")
        elif r.no_test_reason:
            lines.append(f"No test emitted: {r.no_test_reason}")
        lines.append("")
    if rest:
        lines += [f"<details><summary>Same and skipped ({len(rest)})</summary>", ""]
        for r in rest:
            if r.status == "same":
                lines.append(f"- `{r.entry.key}`: no difference found in {r.examples} examples")
            else:
                detail = f": {r.detail}" if r.detail else ""
                lines.append(f"- `{r.entry.key}`: skipped, {r.reason}{detail}")
        lines += ["", "</details>", ""]
    for warning in report.warnings:
        lines += [f"> **Warning:** {warning}", ""]
    lines.append(f"{FOOTER} · Lockstep {report.version}")
    return "\n".join(lines) + "\n"
