"""Static import check for the backend. Standard library only: runs in Termux with python3.

For every "from app.x import name" (top level or inside functions), it checks that the module file exists
and defines the name, or that the name is a submodule. Reports syntax errors too.
Run from the repository root: python3 backend/tests/import_check.py
"""
import ast
import pathlib
import sys

BACKEND = pathlib.Path(__file__).resolve().parents[1]


def module_path(mod):
    parts = mod.split(".")
    f = BACKEND.joinpath(*parts).with_suffix(".py")
    if f.is_file():
        return f
    pkg = BACKEND.joinpath(*parts) / "__init__.py"
    if pkg.is_file():
        return pkg
    return None


def defined_names(path):
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    names = set()
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(node.name)
        elif isinstance(node, ast.Assign):
            for t in node.targets:
                for n in ast.walk(t):
                    if isinstance(n, ast.Name):
                        names.add(n.id)
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            names.add(node.target.id)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            for a in node.names:
                names.add((a.asname or a.name).split(".")[0])
        elif isinstance(node, ast.Try):
            for sub in ast.walk(node):
                if isinstance(sub, (ast.FunctionDef, ast.ClassDef)):
                    names.add(sub.name)
                elif isinstance(sub, ast.Assign):
                    for t in sub.targets:
                        if isinstance(t, ast.Name):
                            names.add(t.id)
    return names


problems = []
for f in sorted(BACKEND.joinpath("app").rglob("*.py")):
    rel = f.relative_to(BACKEND)
    try:
        tree = ast.parse(f.read_text(encoding="utf-8"), filename=str(f))
    except SyntaxError as exc:
        problems.append(f"SYNTAX {rel}:{exc.lineno}: {exc.msg}")
        continue
    for node in ast.walk(tree):
        if not isinstance(node, ast.ImportFrom) or not node.module or not node.module.startswith("app"):
            continue
        target = module_path(node.module)
        if target is None:
            problems.append(f"MISSING MODULE {rel}:{node.lineno}: {node.module}")
            continue
        names = defined_names(target)
        for a in node.names:
            if a.name == "*" or a.name in names:
                continue
            sub = module_path(f"{node.module}.{a.name}")
            if sub is not None:
                continue
            problems.append(f"MISSING NAME {rel}:{node.lineno}: '{a.name}' not in {node.module}")

if problems:
    for p in problems:
        print(p)
    print(f"{len(problems)} problem(s)")
    sys.exit(1)
print("all app imports resolve")
