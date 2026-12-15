import json

import check_sboms  # type: ignore[import]


def _write(root, **files):
    for name, data in files.items():
        (root / name).write_text(data if isinstance(data, str) else json.dumps(data))


GOOD = {
    "python-sbom.json": {"dependencies": [1]},
    "python-sbom-cyclonedx.json": {"bomFormat": "CycloneDX"},
    "python-sbom-spdx.json": {"spdxVersion": "SPDX-2.3"},
}


def test_all_three_valid(tmp_path):
    _write(tmp_path, **GOOD)
    assert check_sboms.check(tmp_path) == []
    assert check_sboms.main([str(tmp_path)]) == 0


def test_missing_and_empty_files_fail(tmp_path):
    _write(tmp_path, **{**GOOD, "python-sbom-spdx.json": ""})
    del_path = tmp_path / "python-sbom.json"
    del_path.unlink()
    problems = check_sboms.check(tmp_path)
    assert any("python-sbom.json" in p for p in problems)
    assert any("python-sbom-spdx.json" in p for p in problems)
    assert check_sboms.main([str(tmp_path)]) == 1


def test_wrong_format_and_bad_json_fail(tmp_path):
    _write(
        tmp_path,
        **{
            "python-sbom.json": {},
            "python-sbom-cyclonedx.json": {"bomFormat": "other"},
            "python-sbom-spdx.json": "{not json",
        },
    )
    assert len(check_sboms.check(tmp_path)) == 3
