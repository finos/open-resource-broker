"""The custom quality checks must stay clean for src/orb/ui/pages."""

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_ui_pages_have_no_quality_findings():
    spec = importlib.util.spec_from_file_location(
        "quality_check_ui_pages", ROOT / "dev-tools" / "quality" / "quality_check.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)

    findings = []
    for path in sorted((ROOT / "src" / "orb" / "ui" / "pages").glob("*.py")):
        for checker in (module.DocstringChecker(), module.CommentChecker()):
            findings.extend(
                f"{v.file_path}:{v.line_num}: {v.message}" for v in checker.check_file(str(path))
            )
    assert findings == []
