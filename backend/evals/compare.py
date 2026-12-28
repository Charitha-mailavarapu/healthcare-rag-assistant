"""Compares models and settings on the same questions, and prints a table for the README.

    python -m evals.compare search --models nomic-embed-text mxbai-embed-large
    python -m evals.compare search --sizes 400 700 1200
    python -m evals.compare answers --models qwen2.5-coder:3b llama3.2:3b

Every row gets its own temporary database, so your own data is never touched. The holdout is not an
option here on purpose. Pick a winner with these questions, then run the holdout once.
"""

import argparse
import json
import os
import subprocess
import sys
import tempfile
from typing import Any

import httpx

from app.config import BACKEND_DIR, settings


def vector_size(model: str) -> int:
    headers = (
        {"Authorization": f"Bearer {settings.embed_api_key}"} if settings.embed_api_key else {}
    )
    response = httpx.post(
        f"{settings.embed_base_url.rstrip('/')}/embeddings",
        json={"model": model, "input": ["size check"]},
        headers=headers,
        timeout=settings.ai_timeout_seconds,
    )
    response.raise_for_status()
    return len(response.json()["data"][0]["embedding"])


def measure(what: str, changes: dict[str, str]) -> dict[str, Any]:
    """Runs the real app code in a fresh process, with a few settings changed."""
    with tempfile.TemporaryDirectory(prefix="rag-compare-") as folder:
        env = os.environ | {"DATA_DIR": folder, "DATABASE_URL": ""} | changes
        for command in (["app.seed"], ["evals.run", what, "--json"]):
            done = subprocess.run(  # noqa: S603  our own modules, with no text from outside
                [sys.executable, "-m", *command],
                env=env,
                cwd=BACKEND_DIR,
                capture_output=True,
                text=True,
            )
            if done.returncode:
                raise SystemExit(done.stderr.strip()[-800:])
    result: dict[str, Any] = json.loads(done.stdout.splitlines()[-1])
    return result


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("what", choices=["search", "answers"])
    parser.add_argument("--models", nargs="+")
    parser.add_argument("--sizes", nargs="+", type=int, default=[settings.passage_size])
    options = parser.parse_args()
    searching = options.what == "search"
    default = settings.embed_model if searching else settings.llm_model
    if not searching and not (options.models or default):
        raise SystemExit("Name the answer models with --models, or set LLM_MODEL.")

    if searching:
        print("| Search model | Passage size | Questions | Words | Meaning | Both |")
        print("| --- | --- | --- | --- | --- | --- |")
    else:
        print("| Answer model | Questions | Correct | Wrong | No answer | Usual seconds |")
        print("| --- | --- | --- | --- | --- | --- |")
    for model in options.models or [default]:
        for size in options.sizes:
            changes = {"PASSAGE_SIZE": str(size)}
            if not searching:
                changes["LLM_MODEL"] = model
            elif model:
                changes |= {"EMBED_MODEL": model, "EMBED_SIZE": str(vector_size(model))}
            for name, result in measure(options.what, changes).items():
                scores, total = result["scores"], result["questions"]
                if searching:
                    cells = [
                        f"{scores[m][0]} / {scores[m][1]}" for m in ("words", "meaning", "both")
                    ]
                    print(f"| {model or 'demo'} | {size} | {name}, {total} | {' | '.join(cells)} |")
                else:
                    counts = [str(scores.get(k, 0)) for k in ("correct", "wrong", "no answer")]
                    row = " | ".join(counts)
                    print(f"| {model} | {name}, {total} | {row} | {result['seconds']:.1f} |")
                sys.stdout.flush()
    if searching:
        print("\nEach cell: right page first / right page in the top", settings.passages_per_answer)


if __name__ == "__main__":
    main()
