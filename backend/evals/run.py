"""Two separate tests: did search find the right page, and was the answer right?

    python -m evals.run search                      # needs no answer model
    python -m evals.run answers
    python -m evals.run answers --set holdout       # prints only the score

"clinic" is 30 questions on the made-up clinic documents, "public" is 30 on the real CDC, HHS and
OSHA documents. "holdout" is 24 more on both. Never tune anything on the holdout.
"""

import argparse
import json
import re
import statistics
from collections import Counter
from pathlib import Path
from typing import TypedDict

from app.ai import get_embedder, get_writer
from app.answer import Outcome, answer
from app.config import settings
from app.db import Role, prepare_database
from app.search import Mode, search

HERE = Path(__file__).parent


class Case(TypedDict):
    q: str
    # Every page that gives the right answer. Empty means the documents don't answer it.
    where: list[tuple[str, int]]
    # The answer needs one option from each group.
    facts: list[list[str]]


def load(name: str) -> list[Case]:
    cases: list[Case] = json.loads((HERE / f"{name}.json").read_text())
    for case in cases:
        case["where"] = [(title, page) for title, page in case["where"]]
    return cases


# "You cannot" and "you can't" say "not" too, with a straight or a curly apostrophe.
NEGATIVE = re.compile(r"\bcannot\b|\w+n['\u2019]t\b")


def mentions(text: str, fact: str) -> bool:
    """Whole words only, so "no" is not found inside "now", or "5" inside "15"."""
    tidy = " ".join(text.lower().split())
    if fact == "not" and NEGATIVE.search(tidy):
        return True
    return re.search(rf"(?<!\w){re.escape(fact)}(?!\w)", tidy) is not None


def grade(case: Case, outcome: Outcome) -> str:
    """Correct means: has the key facts, and every claim cites a page that gives the answer."""
    if outcome.status != "answered":
        return "no answer" if case["where"] else "correct"
    if not case["where"]:
        return "wrong"
    right_page = all((c.title, c.page) in case["where"] for c in outcome.claims)
    said = " ".join(c.text for c in outcome.claims)
    has_facts = all(any(mentions(said, option) for option in group) for group in case["facts"])
    return "correct" if right_page and has_facts else "wrong"


def score_search(cases: list[Case]) -> dict[str, tuple[int, int]]:
    """For each kind of search: right page first, and right page anywhere in the results."""
    embedder = get_embedder()
    limit = settings.passages_per_answer
    scores = {}
    for mode in Mode:
        first = found = 0
        for case in cases:
            results = search(case["q"], Role.MANAGER, embedder, limit, mode)
            hits = [(r.title, r.page) in case["where"] for r in results]
            first += hits[:1] == [True]
            found += any(hits)
        scores[mode.value] = (first, found)
    return scores


def score_answers(cases: list[Case], show: bool) -> tuple[Counter[str], float]:
    embedder, writer = get_embedder(), get_writer()
    results: Counter[str] = Counter()
    seconds = []
    for case in cases:
        outcome = answer(case["q"], Role.MANAGER, embedder, writer, settings.passages_per_answer)
        if outcome.status == "failed":
            raise SystemExit(f"Stopped, because the AI failed: {outcome.message}")
        result = grade(case, outcome)
        results[result] += 1
        seconds.append(outcome.milliseconds / 1000)
        if show:
            print(f"{result:10} {case['q']}")
            if result != "correct":
                for claim in outcome.claims:
                    print(f"{'':11}{claim.text} [{claim.title}, page {claim.page}]")
    return results, statistics.median(seconds)


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("what", choices=["search", "answers"])
    parser.add_argument("--set", choices=["clinic", "public", "holdout"], action="append")
    parser.add_argument("--json", action="store_true", help="used by evals.compare")
    options = parser.parse_args()
    prepare_database()
    report = {}
    for name in options.set or ["clinic", "public"]:
        cases = load(name)
        answerable = [case for case in cases if case["where"]]
        if options.what == "search":
            scores = score_search(answerable)
            report[name] = {"questions": len(answerable), "scores": scores}
            if not options.json:
                print(f"\n{name}, {len(answerable)} questions, search model {get_embedder().name}")
                print(f"{'':10}right page first   in top {settings.passages_per_answer}")
                for mode, (first, found) in scores.items():
                    print(f"{mode:10}{first:>16}{found:>11}")
        else:
            results, median = score_answers(cases, show=name != "holdout" and not options.json)
            report[name] = {"questions": len(cases), "scores": results, "seconds": median}
            if not options.json:
                print(
                    f"{name}, {get_writer().name}: {results['correct']} of {len(cases)} correct, "
                    f"{results['wrong']} wrong, {results['no answer']} no answer. "
                    f"Usual time: {median:.1f} seconds.\n"
                )
    if options.json:
        print(json.dumps(report))


if __name__ == "__main__":
    main()
