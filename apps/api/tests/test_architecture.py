"""ADR 0001: a module may import another module only through its package (`oualimp.modules.<name>`)."""

import ast
import pathlib

MODULES = pathlib.Path(__file__).parents[1] / "src" / "oualimp" / "modules"


def find_violations(root: pathlib.Path) -> list[str]:
    violations = []
    for f in root.rglob("*.py"):
        own = f.relative_to(root).parts[0]
        for node in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            names = []
            if isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module]
            elif isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            for name in names:
                parts = name.split(".")
                if parts[:2] == ["oualimp", "modules"] and len(parts) > 3 and parts[2] != own:
                    violations.append(f"{f.relative_to(root)}: {name}")
    return violations


def test_modules_import_each_other_only_through_package():
    assert find_violations(MODULES) == []


def test_checker_detects_a_violation(tmp_path):
    (tmp_path / "billing").mkdir()
    (tmp_path / "billing" / "service.py").write_text("from oualimp.modules.identity.models import User\n")
    (tmp_path / "identity").mkdir()
    (tmp_path / "identity" / "ok.py").write_text("from oualimp.modules.identity.models import User\n")
    assert find_violations(tmp_path) == [str(pathlib.Path("billing/service.py")) + ": oualimp.modules.identity.models"]
