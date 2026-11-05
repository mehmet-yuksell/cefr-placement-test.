"""The frontend's generated files (UI strings, test config, OpenAPI schema) must match the backend."""

from __future__ import annotations

import re

from placement.i18n import STRINGS
from tools import export_frontend_contract as contract


def test_generated_frontend_files_are_up_to_date():
    stale = [
        str(path.relative_to(contract.ROOT))
        for path, content in contract.targets().items()
        if not path.exists() or path.read_text(encoding="utf-8") != content
    ]
    assert stale == [], f"run python tools/export_frontend_contract.py (stale: {stale})"


def test_both_languages_have_the_same_keys_and_placeholders():
    assert STRINGS["tr"].keys() == STRINGS["en"].keys()
    placeholder = re.compile(r"\{([a-z_]+)(?::[^}]*)?\}")
    for key, text in STRINGS["tr"].items():
        assert set(placeholder.findall(text)) == set(placeholder.findall(STRINGS["en"][key])), key


def test_api_schema_types_match_the_openapi_file():
    """api-schema.ts is generated from openapi.json; a schema change must regenerate it."""
    schema_ts = (contract.ROOT / "frontend" / "src" / "lib" / "api-schema.ts").read_text(encoding="utf-8")
    spec = contract.openapi()
    for name in spec["components"]["schemas"]:  # type: ignore[index]
        assert f"{name}: {{" in schema_ts, f"{name} missing from api-schema.ts (run npm run gen:api)"
