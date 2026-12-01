#!/usr/bin/env python3
"""Validate and repackage the v1.5.0 candidate without publishing it."""
from __future__ import annotations

import ast
import hashlib
import re
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BASE_ZIP = ROOT / "20BAR_Ozon_Monitor_Update.zip"
CANDIDATE_ZIP = ROOT / "candidate" / "20BAR_Ozon_Monitor_Update_v1.5.0.zip"
OUTPUT_DIR = ROOT / "dist"
OUTPUT_ZIP = OUTPUT_DIR / "20BAR_Ozon_Monitor_Update_v1.5.0.zip"
EXPECTED_FILES = {
    "app.py",
    "update_utils.py",
    "requirements.txt",
    "Run_20BAR.bat",
    "Update_20BAR.ps1",
}
PROTECTED_FUNCTIONS = {
    "render_connection_setup",
    "save_db_config",
    "get_saved_password",
    "load_saved_db_config",
    "get_engine",
    "load_daily_sales",
    "load_product_history",
    "load_product_metadata",
    "calculate_pricing_advice",
    "render_update_controls",
    "launch_update_installer",
}
EXPECTED_BASE_SHA256 = "692ce05c8f0cc20dc1da160023e6105abf4a8def24addda804499e7b6531c913"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_package(path: Path) -> dict[str, bytes]:
    if not path.is_file():
        raise SystemExit(f"Required package not found: {path}")
    with zipfile.ZipFile(path, "r") as archive:
        names = archive.namelist()
        if len(names) != len(set(names)) or set(names) != EXPECTED_FILES:
            raise SystemExit(f"Unexpected ZIP inventory in {path.name}: {sorted(names)}")
        bad = archive.testzip()
        if bad:
            raise SystemExit(f"ZIP CRC failure in {path.name}: {bad}")
        return {name: archive.read(name) for name in names}


def function_ast_map(source: str) -> dict[str, str]:
    tree = ast.parse(source, filename="app.py")
    result: dict[str, str] = {}
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in PROTECTED_FUNCTIONS:
            result[node.name] = ast.dump(node, include_attributes=False)
    return result


def main() -> None:
    baseline_bytes = BASE_ZIP.read_bytes()
    actual_base_sha = sha256(baseline_bytes)
    if actual_base_sha != EXPECTED_BASE_SHA256:
        raise SystemExit(
            f"Baseline v1.4.4 ZIP SHA-256 mismatch: expected {EXPECTED_BASE_SHA256}, got {actual_base_sha}"
        )

    baseline = read_package(BASE_ZIP)
    candidate = read_package(CANDIDATE_ZIP)

    # Only app.py is expected to change in this navigation-only candidate.
    for name in sorted(EXPECTED_FILES - {"app.py"}):
        if baseline[name] != candidate[name]:
            raise SystemExit(f"Unexpected change in protected package file: {name}")

    app = candidate["app.py"].decode("utf-8")
    base_app = baseline["app.py"].decode("utf-8")
    compile(app, "app.py", "exec")
    version = re.search(r'^APP_VERSION\s*=\s*[\'"]([^\'"]+)', app, re.MULTILINE)
    if not version or version.group(1) != "1.5.0":
        raise SystemExit('Candidate app.py does not declare APP_VERSION = "1.5.0"')

    before = function_ast_map(base_app)
    after = function_ast_map(app)
    missing = sorted(PROTECTED_FUNCTIONS - before.keys())
    if missing:
        raise SystemExit(f"Baseline is missing expected protected functions: {missing}")
    missing = sorted(PROTECTED_FUNCTIONS - after.keys())
    if missing:
        raise SystemExit(f"Candidate is missing protected functions: {missing}")
    changed = sorted(name for name in PROTECTED_FUNCTIONS if before[name] != after[name])
    if changed:
        raise SystemExit(f"Protected function bodies changed unexpectedly: {changed}")

    required_markers = (
        '"home", "our_monitor", "competitor_monitor"',
        'if active_section == "competitor_monitor":',
        'if active_section == "our_monitor":',
    )
    for marker in required_markers:
        if marker not in app:
            raise SystemExit(f"Candidate navigation validation failed: {marker}")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(OUTPUT_ZIP, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name in sorted(EXPECTED_FILES):
            archive.writestr(name, candidate[name])

    built = read_package(OUTPUT_ZIP)
    if built != candidate:
        raise SystemExit("Rebuilt ZIP contents differ from the candidate source package")
    output_hash = sha256(OUTPUT_ZIP.read_bytes())
    (OUTPUT_DIR / "SHA256SUMS.txt").write_text(
        f"{output_hash}  {OUTPUT_ZIP.name}\n", encoding="utf-8"
    )
    print(f"Candidate validated and repackaged: {OUTPUT_ZIP}")
    print("Version: 1.5.0")
    print(f"SHA-256: {output_hash}")
    print("Checks passed: ZIP inventory/CRC, Python syntax, baseline checksum, unchanged non-app files, protected function ASTs, navigation markers.")
    print("Publication status: NOT PUBLISHED; latest.json and main branch are not modified by this builder.")


if __name__ == "__main__":
    main()
