"""A test bank: the real bank plus synthetic listening items whose clips are the sample tones."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from placement.config import ANCHOR_B, CEFR_LEVELS

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ROOT / "data" / "audio" / "samples"

# Option sets of equal length, so the bank-wide key-length balance is unaffected.
OPTION_SETS = (
    (
        "The meeting moved to Friday.",
        "The meeting moved to Monday.",
        "The meeting moved to Sunday.",
        "The meeting moved to May.",
    ),
    (
        "She sounds pleased about it.",
        "She sounds worried about it.",
        "She sounds annoyed about it.",
        "She sounds bored with it.",
    ),
    (
        "He wants a quieter office.",
        "He wants a larger office.",
        "He wants a cheaper office.",
        "He wants a closer office.",
    ),
    (
        "They will travel by train.",
        "They will travel by coach.",
        "They will travel by plane.",
        "They will travel by ferry.",
    ),
)
TAGS = ("Gist", "Detail", "Speaker attitude", "Detail")


def _item(level: str, n: int, *, audio: str | None, passage_id: str | None, variant: int) -> dict[str, object]:
    options = list(OPTION_SETS[variant % len(OPTION_SETS)])
    key = options[variant % 4]
    distractors = [o for o in options if o != key]
    record: dict[str, object] = {
        "id": f"{level}-LST-{n:03d}",
        "cefr_level": level,
        "type": "listening",
        "question": f"Listening question {level} {n}: what does the speaker say?",
        "options": options,
        "correct_answer": key,
        "skill_tested": TAGS[variant % len(TAGS)],
        "explanation": f"Synthetic test item {level}-{n}; the recording is a tone used only to test the software.",
        "domain": "listening",
        "passage_id": passage_id,
        "difficulty_b": ANCHOR_B[level] + (0.1 if n % 2 else -0.1),
        "discrimination_a": 1.0,
        "guessing_c": 0.25,
        "distractor_rationale": {d: "Synthetic distractor." for d in distractors},
        "status": "provisional",
        "author_notes": "Synthetic listening fixture for tests.",
        "version": 1,
    }
    if audio is not None:
        record["audio_path"] = audio
    return record


def build_listening_bank(tmp: Path) -> tuple[Path, Path]:
    """Copy the real bank to ``tmp`` and add 4 listening items per level (2 stand-alone, 1 audio passage of 2)."""
    bank_dir, audio_dir = tmp / "item_bank", tmp / "audio"
    shutil.copytree(ROOT / "data" / "item_bank", bank_dir)
    shutil.copytree(SAMPLES, audio_dir / "samples")
    passages = json.loads((bank_dir / "passages.json").read_text(encoding="utf-8"))
    for index, level in enumerate(CEFR_LEVELS):
        records = json.loads((bank_dir / f"{level.lower()}.json").read_text(encoding="utf-8"))
        pid = f"P-{level}-{90 + index:02d}"
        passages.append(
            {
                "id": pid,
                "cefr_level": level,
                "title": f"Recording {level}",
                "text": f"Transcript {level}: the meeting moved to Friday because the room was busy.",
                "status": "provisional",
                "version": 1,
                "audio_path": "samples/tone-b.wav",
            }
        )
        records += [
            _item(level, 1, audio="samples/tone-a.wav", passage_id=None, variant=index),
            _item(level, 2, audio="samples/tone-b.wav", passage_id=None, variant=index + 1),
            _item(level, 3, audio=None, passage_id=pid, variant=index + 2),
            _item(level, 4, audio=None, passage_id=pid, variant=index + 3),
        ]
        (bank_dir / f"{level.lower()}.json").write_text(json.dumps(records, ensure_ascii=False), encoding="utf-8")
    (bank_dir / "passages.json").write_text(json.dumps(passages, ensure_ascii=False), encoding="utf-8")
    return bank_dir, audio_dir
