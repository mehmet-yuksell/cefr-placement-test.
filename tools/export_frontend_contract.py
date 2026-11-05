"""Export what the web frontend shares with the backend: UI strings and the OpenAPI schema.

``placement.i18n`` stays the single source of every user-facing string, and the
FastAPI app the single source of the API contract. The frontend imports the
generated files; ``tests/test_frontend_contract.py`` fails when they are stale.

    python tools/export_frontend_contract.py          # rewrite both files
    python tools/export_frontend_contract.py --check  # exit 1 if either is stale
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from placement.config import (
    CEFR_LEVELS,
    MIN_ITEMS_FOR_RESULT,
    TEST_LENGTH,
    stage_lengths,
)
from placement.i18n import LANGUAGES, STRINGS, cefr_short, faq, level_group

ROOT = Path(__file__).resolve().parents[1]
MESSAGES_PATH = ROOT / "frontend" / "src" / "i18n" / "messages.json"
OPENAPI_PATH = ROOT / "frontend" / "openapi.json"
CONFIG_PATH = ROOT / "frontend" / "src" / "lib" / "test-config.json"


def messages() -> dict[str, object]:
    return {
        lang: {
            "strings": dict(sorted(STRINGS[lang].items())),
            "levelGroups": {level: level_group(level, lang) for level in CEFR_LEVELS},
            "cefrShort": {level: cefr_short(level, lang) for level in CEFR_LEVELS},
            "faq": [{"q": q, "a": a} for q, a in faq(lang)],
        }
        for lang in LANGUAGES
    }


def test_config() -> dict[str, object]:
    return {
        "testLength": TEST_LENGTH,
        "stageSizes": list(stage_lengths(TEST_LENGTH)),
        "minItemsForResult": MIN_ITEMS_FOR_RESULT,
        "levels": list(CEFR_LEVELS),
    }


def openapi() -> dict[str, object]:
    from placement_api.app import create_app
    from placement_api.settings import Settings

    app = create_app(Settings(database_url="sqlite://", secret_key="00" * 32, expiry_sweep_seconds=0))
    return app.openapi()


def render(data: object) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2, sort_keys=False) + "\n"


def targets() -> dict[Path, str]:
    return {MESSAGES_PATH: render(messages()), OPENAPI_PATH: render(openapi()), CONFIG_PATH: render(test_config())}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="fail if a generated file is out of date")
    args = parser.parse_args(argv)
    stale = []
    for path, content in targets().items():
        current = path.read_text(encoding="utf-8") if path.exists() else None
        if current == content:
            continue
        if args.check:
            stale.append(path)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content.encode("utf-8"))
            print(f"wrote {path.relative_to(ROOT)}")
    for path in stale:
        print(f"stale: {path.relative_to(ROOT)} (run python tools/export_frontend_contract.py)", file=sys.stderr)
    return 1 if stale else 0


if __name__ == "__main__":
    sys.exit(main())
