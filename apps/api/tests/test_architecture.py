"""ADR 0001: a module may import another module only through its package (`oualimp.modules.<name>`)."""

import ast
import pathlib

MODULES = pathlib.Path(__file__).parents[1] / "src" / "oualimp" / "modules"


PREFIX = ["oualimp", "modules"]


def imported_modules(f: pathlib.Path, root: pathlib.Path) -> list[str]:
    """Absolute dotted names a file imports, with relative imports resolved and
    `from pkg import sub` expanded to `pkg.sub` when `sub` is a submodule file or package."""
    package = PREFIX + list(f.relative_to(root).parent.parts)
    found = []
    for node in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            found += [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            base = package[: len(package) - node.level + 1] if node.level else []
            module = base + (node.module.split(".") if node.module else [])
            found.append(".".join(module))
            for alias in node.names:
                sub = root.joinpath(*module[2:], alias.name)
                if module[:2] == PREFIX and (sub.with_suffix(".py").is_file() or sub.is_dir()):
                    found.append(".".join(module + [alias.name]))
    return found


def find_violations(root: pathlib.Path) -> list[str]:
    violations = []
    for f in sorted(root.rglob("*.py")):
        own = f.relative_to(root).parts[0]
        for name in imported_modules(f, root):
            parts = name.split(".")
            if parts[:2] == PREFIX and len(parts) > 3 and parts[2] != own:
                violations.append(f"{f.relative_to(root)}: {name}")
    return violations


def test_modules_import_each_other_only_through_package():
    assert MODULES.is_dir(), "modules folder moved? update MODULES so this check keeps working"
    assert find_violations(MODULES) == []


def test_checker_detects_a_violation(tmp_path):
    (tmp_path / "billing").mkdir()
    (tmp_path / "billing" / "service.py").write_text("from oualimp.modules.identity.models import User\n")
    (tmp_path / "identity").mkdir()
    (tmp_path / "identity" / "ok.py").write_text("from oualimp.modules.identity.models import User\n")
    assert find_violations(tmp_path) == [str(pathlib.Path("billing/service.py")) + ": oualimp.modules.identity.models"]


def make_identity_module(root: pathlib.Path) -> None:
    (root / "identity").mkdir()
    (root / "identity" / "__init__.py").write_text("")
    (root / "identity" / "models.py").write_text("")
    (root / "billing").mkdir()


def test_checker_detects_submodule_imported_as_a_name(tmp_path):
    make_identity_module(tmp_path)
    (tmp_path / "billing" / "service.py").write_text("from oualimp.modules.identity import models\n")
    assert find_violations(tmp_path) == [str(pathlib.Path("billing/service.py")) + ": oualimp.modules.identity.models"]


def test_checker_allows_public_names_from_the_package(tmp_path):
    make_identity_module(tmp_path)
    (tmp_path / "billing" / "service.py").write_text("from oualimp.modules.identity import CurrentUser\n")
    assert find_violations(tmp_path) == []


def test_checker_resolves_relative_imports(tmp_path):
    make_identity_module(tmp_path)
    (tmp_path / "billing" / "service.py").write_text("from ..identity.models import User\nfrom .local import x\n")
    assert find_violations(tmp_path) == [str(pathlib.Path("billing/service.py")) + ": oualimp.modules.identity.models"]
