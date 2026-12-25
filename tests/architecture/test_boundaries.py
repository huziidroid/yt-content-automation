import ast
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_services_do_not_reach_into_other_modules():
    modules = ROOT / "backend/app/modules"
    for source in modules.rglob("*.py"):
        owner = source.relative_to(modules).parts[0]
        for node in ast.walk(ast.parse(source.read_text())):
            if (
                isinstance(node, ast.ImportFrom)
                and node.module
                and node.module.startswith("app.modules.")
            ):
                _, _, target, *path = node.module.split(".")
                if owner != target:
                    assert not set(path) & {"models", "repositories"}, source


def test_only_core_imports_http_client():
    for source in (ROOT / "clients/web/packages").glob("*/src/*.ts*"):
        if source.parents[1].name not in {"core", "api"}:
            assert not re.search(r'from "(?:@studio/api|axios)"', source.read_text()), source


def test_workflows_no_io():
    path = ROOT / "backend/app/modules/jobs/workflows.py"
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.ImportFrom):
            assert node.module.split(".")[0] in {"datetime", "temporalio"}
