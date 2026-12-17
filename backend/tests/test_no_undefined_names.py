from __future__ import annotations

import ast
import builtins
import pathlib

BUILTINS = frozenset(dir(builtins))

APP_ROOT = pathlib.Path("app")


def _module_level_names(tree: ast.Module) -> set[str]:
    names: set[str] = set()
    for node in tree.body:
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                names.add((alias.asname or alias.name).split(".")[0])
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(node.name)
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                names |= {
                    item.id for item in ast.walk(target) if isinstance(item, ast.Name)
                }
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            names.add(node.target.id)
        elif isinstance(node, (ast.If, ast.Try, ast.With, ast.For)):
            for item in ast.walk(node):
                if isinstance(item, ast.Name) and isinstance(item.ctx, ast.Store):
                    names.add(item.id)
                elif isinstance(item, (ast.Import, ast.ImportFrom)):
                    for alias in item.names:
                        names.add((alias.asname or alias.name).split(".")[0])
                elif isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    names.add(item.name)
    return names


def _bound_in(node: ast.AST) -> set[str]:
    names: set[str] = set()
    for item in ast.walk(node):
        if isinstance(item, ast.Name) and isinstance(item.ctx, ast.Store):
            names.add(item.id)
        elif isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(item.name)
        elif isinstance(item, (ast.Import, ast.ImportFrom)):
            for alias in item.names:
                names.add((alias.asname or alias.name).split(".")[0])
        elif isinstance(item, ast.ExceptHandler) and item.name:
            names.add(item.name)
        elif isinstance(item, ast.arg):
            names.add(item.arg)
        elif isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name):
            names.add(item.target.id)
        elif isinstance(item, (ast.Global, ast.Nonlocal)):
            names |= set(item.names)
    return names


def _undefined_names() -> list[str]:
    findings: list[str] = []
    for path in sorted(APP_ROOT.rglob("*.py")):
        if "__pycache__" in path.parts:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        module_names = _module_level_names(tree)

        def check(function: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
            in_scope = _bound_in(function)
            for item in ast.walk(function):
                if not (isinstance(item, ast.Name) and isinstance(item.ctx, ast.Load)):
                    continue
                if item.id in in_scope or item.id in module_names or item.id in BUILTINS:
                    continue
                findings.append(
                    f"{path.as_posix()}:{item.lineno} "
                    f"in {function.name}() -> '{item.id}'"
                )

        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                check(node)
            elif isinstance(node, ast.ClassDef):
                for member in node.body:
                    if isinstance(member, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        check(member)
    return sorted(set(findings))


def test_no_function_references_a_name_it_never_receives():
    findings = _undefined_names()
    assert findings == [], (
        "These names are read but never bound — each is a NameError waiting for "
        "the branch that reaches it, and through a browser it will look like a "
        "CORS failure rather than a 500:\n  " + "\n  ".join(findings)
    )


def test_the_check_actually_catches_the_bug_it_was_written_for():
    source = (
        "from fastapi import Depends\n"
        "def other(db=None):\n"
        "    return db\n"
        "def handler(project=None, current_user=None):\n"
        "    return has_permission(db, current_user, 'x', project.id)\n"
    )
    tree = ast.parse(source)
    module_names = _module_level_names(tree)
    handler = next(
        node for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "handler"
    )
    in_scope = _bound_in(handler)
    unresolved = {
        item.id for item in ast.walk(handler)
        if isinstance(item, ast.Name) and isinstance(item.ctx, ast.Load)
        and item.id not in in_scope and item.id not in module_names
        and item.id not in BUILTINS
    }
    assert "db" in unresolved, "the checker must still catch the original defect"
    assert "has_permission" in unresolved, "an unimported call is the same class of bug"
