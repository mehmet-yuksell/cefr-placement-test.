"""Scripted run-through of the real HTTP API with three personas.

Usage:
    python tools/run_personas.py [--lang en|tr] [--out FILE] [--base-url URL]

Each persona answers like a simulated learner with a fixed true ability
(A2-like theta = -1.5, B2-like 0.5, C1-like 1.5): an item is answered
correctly with the 3PL probability for that ability, using a fixed seed.
Every request goes through the API exactly as the web frontend sends it
(start, question, answer, finish, result card as Markdown).

Without ``--base-url`` the API runs in process on a temporary SQLite database
with ``PLACEMENT_SEED`` fixed, so the output is reproducible; with it, a running
deployment is exercised (its own seed applies).
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import random
import sys
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

import httpx

from placement.bank import load_bank
from placement.scoring import p_correct

PERSONAS = (("A2-like", -1.5), ("B2-like", 0.5), ("C1-like", 1.5))


@dataclass
class PersonaRun:
    """Outcome of one scripted session."""

    name: str
    theta: float
    level: str
    n_answered: int
    markdown: str


def run_persona(client: httpx.Client, name: str, theta: float, lang: str, seed: int) -> PersonaRun:
    """Take a full test for one persona through the API and return its card."""
    bank = load_bank()
    rng = random.Random(f"{seed}:{name}")
    device_id = base64.urlsafe_b64encode(hashlib.sha256(name.encode()).digest()[:16]).rstrip(b"=").decode()
    started = client.post("/api/test/start", json={"device_id": device_id, "force_new": True})
    started.raise_for_status()
    token = started.json()["token"]
    headers = {"Authorization": f"Bearer {token}"}
    session = started.json()["session"]
    while session["current_position"] is not None:
        item = bank.get(session["current_item_id"])
        question = client.get(f"/api/test/question/{item.id}", headers=headers).json()
        correct = rng.random() < p_correct(theta, item.difficulty_b, item.discrimination_a, item.guessing_c)
        choice = item.correct_answer if correct else rng.choice(list(item.distractors))
        option_id = next(o["id"] for o in question["options"] if o["text"] == choice)
        response = client.post(
            "/api/test/answer",
            headers=headers,
            json={
                "position": session["current_position"],
                "item_id": item.id,
                "option_id": option_id,
                "response_time_ms": 5000,
            },
        )
        response.raise_for_status()
        session = response.json()
    client.post("/api/test/finish", headers=headers, json={"abandon": False}).raise_for_status()
    sid = session["session_id"]
    result = client.get(f"/api/test/result/{sid}", params={"lang": lang}, headers=headers).json()
    markdown = client.get(f"/api/test/result/{sid}/markdown", params={"lang": lang}, headers=headers)
    markdown.raise_for_status()
    return PersonaRun(name, theta, result["result"]["level"], result["answered"], markdown.text)


@contextmanager
def in_process_client(seed: int) -> Iterator[httpx.Client]:
    from fastapi.testclient import TestClient

    from placement_api.app import create_app
    from placement_api.settings import Settings

    tmp = Path(tempfile.mkdtemp(prefix="placement-run-"))
    settings = Settings(
        database_url=f"sqlite:///{(tmp / 'run.db').as_posix()}",
        auto_migrate=True,
        secret_key="5a" * 32,
        seed=seed,
        expiry_sweep_seconds=0,
        rate_limit_per_minute=0,
        log_level="WARNING",
    )
    with TestClient(create_app(settings)) as client:
        yield client


def main(argv: list[str] | None = None) -> int:
    """Run all personas and print (or save) their result cards."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--lang", choices=("en", "tr"), default="en")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--seed", type=int, default=42, help="base seed for the API and the personas")
    parser.add_argument("--base-url", help="exercise a running deployment instead of an in-process API")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    context = httpx.Client(base_url=args.base_url, timeout=30) if args.base_url else in_process_client(args.seed)
    chunks = []
    with context as client:
        for name, theta in PERSONAS:
            run = run_persona(client, name, theta, args.lang, seed=args.seed)
            summary = f"{run.name}: true theta {run.theta:+.1f} -> headline {run.level} ({run.n_answered} answers)"
            print(summary)
            chunks.append(f"<!-- {summary} -->\n{run.markdown}")
    text = "\n\n---\n\n".join(chunks)
    if args.out:
        args.out.write_bytes(text.encode("utf-8"))
    else:
        print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
