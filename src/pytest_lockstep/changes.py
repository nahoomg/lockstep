"""Fingerprints, changed functions, dependents and checkability (SPEC §6.2). Pure."""

from __future__ import annotations

import ast
import copy
import fnmatch
from collections.abc import Iterator, Mapping
from dataclasses import dataclass

FuncNode = ast.FunctionDef | ast.AsyncFunctionDef


@dataclass(frozen=True)
class Entry:
    """One function in the scan, with its checkability."""

    key: str
    module: str
    qualname: str
    file: str
    line: int
    status: str  # changed | dependent | new | removed
    reason: str | None = None
    detail: str | None = None

    @property
    def checkable(self) -> bool:
        return self.reason is None

    def scan_dict(self) -> dict[str, object]:
        return {
            "key": self.key,
            "file": self.file,
            "line": self.line,
            "status": self.status,
            "reason": self.reason,
            "detail": self.detail,
        }


@dataclass(frozen=True)
class FileChange:
    """Both versions of one changed file. ``None`` means absent in that version."""

    path: str
    module: str
    base: str | None
    head: str | None


@dataclass
class _Func:
    qualname: str
    node: FuncNode
    nested: bool


def module_name(path: str, root: str) -> str:
    rel = path if root == "." else path[len(root) + 1 :]
    name = rel[: -len(".py")].replace("/", ".")
    if name.endswith(".__init__"):
        name = name[: -len(".__init__")]
    elif name == "__init__":
        name = ""
    return name


def strip_docstring(node: ast.AST) -> ast.AST:
    """A copy of a def or class with its leading docstring removed."""
    node = copy.deepcopy(node)
    body = getattr(node, "body", None)
    if (
        isinstance(body, list)
        and body
        and isinstance(body[0], ast.Expr)
        and isinstance(body[0].value, ast.Constant)
        and isinstance(body[0].value.value, str)
    ):
        body.pop(0)
        if not body:
            body.append(ast.Pass())
    return node


def fingerprint(node: ast.AST) -> str:
    return ast.dump(strip_docstring(node), include_attributes=False)


def _nested_defs(func: FuncNode, prefix: str) -> Iterator[_Func]:
    for child in ast.walk(func):
        if child is not func and isinstance(child, ast.FunctionDef | ast.AsyncFunctionDef):
            yield _Func(f"{prefix}.<locals>.{child.name}", child, nested=True)


def walk_functions(tree: ast.Module) -> dict[str, _Func]:
    """Module-level functions, methods (recursively through classes) and nested defs."""
    found: dict[str, _Func] = {}

    def visit(body: list[ast.stmt], prefix: str) -> None:
        for stmt in body:
            if isinstance(stmt, ast.FunctionDef | ast.AsyncFunctionDef):
                qual = f"{prefix}{stmt.name}"
                found[qual] = _Func(qual, stmt, nested=False)
                for nested in _nested_defs(stmt, qual):
                    found.setdefault(nested.qualname, nested)
            elif isinstance(stmt, ast.ClassDef):
                visit(stmt.body, f"{prefix}{stmt.name}.")

    visit(tree.body, "")
    return found


def _bound_names(stmt: ast.stmt) -> list[str]:
    names: list[str] = []
    if isinstance(stmt, ast.Assign | ast.AnnAssign | ast.AugAssign):
        targets = stmt.targets if isinstance(stmt, ast.Assign) else [stmt.target]
        for target in targets:
            for node in ast.walk(target):
                if isinstance(node, ast.Name):
                    names.append(node.id)
    elif isinstance(stmt, ast.Import):
        for alias in stmt.names:
            names.append(alias.asname or alias.name.split(".")[0])
    elif isinstance(stmt, ast.ImportFrom):
        for alias in stmt.names:
            names.append(alias.asname or alias.name)
    elif isinstance(stmt, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
        names.append(stmt.name)
    return names


def _class_header(node: ast.ClassDef) -> str:
    assigns: list[ast.stmt] = [
        s for s in node.body if isinstance(s, ast.Assign | ast.AnnAssign | ast.AugAssign)
    ]
    header = ast.ClassDef(
        name=node.name,
        bases=node.bases,
        keywords=node.keywords,
        body=assigns or [ast.Pass()],
        decorator_list=node.decorator_list,
        type_params=getattr(node, "type_params", []),
    )
    return ast.dump(header, include_attributes=False)


def top_level_names(tree: ast.Module) -> dict[str, str]:
    """Every module-level name, mapped to the fingerprint of what binds it."""
    names: dict[str, list[str]] = {}
    for stmt in tree.body:
        bound = _bound_names(stmt)
        if not bound:
            continue
        if isinstance(stmt, ast.ClassDef):
            fp = _class_header(stmt)
        elif isinstance(stmt, ast.FunctionDef | ast.AsyncFunctionDef):
            fp = fingerprint(stmt)
        else:
            fp = ast.dump(stmt, include_attributes=False)
        for name in bound:
            names.setdefault(name, []).append(fp)
    return {k: "\n".join(v) for k, v in names.items()}


def _loaded_names(func: FuncNode) -> set[str]:
    return {n.id for n in ast.walk(func) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)}


def _decorator_name(dec: ast.expr) -> str:
    if isinstance(dec, ast.Call):
        dec = dec.func
    parts: list[str] = []
    while isinstance(dec, ast.Attribute):
        parts.append(dec.attr)
        dec = dec.value
    if isinstance(dec, ast.Name):
        parts.append(dec.id)
    return ".".join(reversed(parts))


def _has_yield(func: FuncNode) -> bool:
    stack: list[ast.AST] = list(func.body)
    while stack:
        node = stack.pop()
        if isinstance(node, ast.Yield | ast.YieldFrom):
            return True
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda | ast.ClassDef):
            continue
        stack.extend(ast.iter_child_nodes(node))
    return False


_PROPERTY = {"property", "cached_property", "functools.cached_property"}
_OVERLOAD = {"overload", "typing.overload", "typing_extensions.overload"}


def checkability(
    func: _Func, key: str, base: _Func | None, ignore: tuple[str, ...]
) -> tuple[str | None, str | None]:
    """The reason code of AC1.7 for a function in both versions, or (None, None)."""
    node = func.node
    if any(fnmatch.fnmatchcase(key, g) for g in ignore):
        return "ignored", "matches an ignore pattern"
    if isinstance(node, ast.AsyncFunctionDef):
        return "async", "async functions aren't checked"
    if _has_yield(node):
        return "generator", "generators aren't checked"
    decorators = [_decorator_name(d) for d in node.decorator_list]
    for dec in decorators:
        if dec in _PROPERTY or dec.rsplit(".", 1)[-1] in {"setter", "getter", "deleter"}:
            return "property", "properties aren't checked"
    if any(dec in _OVERLOAD for dec in decorators):
        return "overload", "overload stubs aren't checked"
    if func.nested:
        return "nested", "functions defined inside functions aren't checked"
    if base is not None:
        before = ast.dump(base.node.args, include_attributes=False)
        after = ast.dump(node.args, include_attributes=False)
        if before != after:
            return "signature-changed", "the signature changed"
    return None, None


def _parse(source: str | None) -> tuple[ast.Module | None, bool]:
    """(tree, failed). An absent file is (None, False)."""
    if source is None:
        return None, False
    try:
        return ast.parse(source), False
    except (SyntaxError, ValueError):
        return None, True


def file_entries(change: FileChange, ignore: tuple[str, ...] = ()) -> list[Entry]:
    """The entries for one changed file."""
    base_tree, base_bad = _parse(change.base)
    head_tree, head_bad = _parse(change.head)
    mod = change.module

    def entry(qual: str, line: int, status: str, reason: str | None, detail: str | None) -> Entry:
        return Entry(f"{mod}:{qual}", mod, qual, change.path, line, status, reason, detail)

    if base_bad or head_bad:
        side = "base" if base_bad else "head"
        tree = head_tree or base_tree
        bad = f"the {side} version doesn't parse"
        if tree is None:
            return [entry("<module>", 1, "changed", "syntax-error", bad)]
        funcs = walk_functions(tree)
        return [
            entry(q, f.node.lineno, "changed", "syntax-error", bad)
            for q, f in sorted(funcs.items())
        ]

    base_funcs = walk_functions(base_tree) if base_tree else {}
    head_funcs = walk_functions(head_tree) if head_tree else {}
    entries: list[Entry] = []
    for qual, f in head_funcs.items():
        if qual not in base_funcs:
            entries.append(
                entry(qual, f.node.lineno, "new", "new", "the function exists only in head")
            )
    for qual, f in base_funcs.items():
        if qual not in head_funcs:
            entries.append(
                entry(qual, f.node.lineno, "removed", "removed", "the function exists only in base")
            )
    if base_tree is None or head_tree is None:
        return sorted(entries, key=lambda e: e.key)

    base_names = top_level_names(base_tree)
    head_names = top_level_names(head_tree)
    changed_names = {
        n for n in base_names.keys() | head_names.keys() if base_names.get(n) != head_names.get(n)
    }
    for qual, f in head_funcs.items():
        b = base_funcs.get(qual)
        if b is None:
            continue
        if fingerprint(f.node) != fingerprint(b.node):
            reason, detail = checkability(f, f"{mod}:{qual}", b, ignore)
            entries.append(entry(qual, f.node.lineno, "changed", reason, detail))
        elif not f.nested:
            used = sorted(_loaded_names(f.node) & changed_names)
            if used:
                reason, detail = checkability(f, f"{mod}:{qual}", b, ignore)
                verb = "which changed" if len(used) == 1 else "which all changed"
                note = f"uses {', '.join(f'`{n}`' for n in used)}, {verb}"
                entries.append(entry(qual, f.node.lineno, "dependent", reason, detail or note))
    return sorted(entries, key=lambda e: e.key)


def find_entries(changes: Mapping[str, FileChange], ignore: tuple[str, ...] = ()) -> list[Entry]:
    """Entries for every changed file, in key order."""
    out: list[Entry] = []
    for path in sorted(changes):
        out.extend(file_entries(changes[path], ignore))
    return sorted(out, key=lambda e: e.key)
