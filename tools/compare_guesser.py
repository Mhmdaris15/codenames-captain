"""Measure the "Qwen plays the guesser" check on boards from the game's 400 words.

For each board the word list ranks its clues (as the bot does), then each model plays the
guesser on the top CHECK_CANDIDATES clues. We report, per model:
  - seconds per guesser call and per whole clue (the rule is 60 s per clue);
  - how often the model fully understands the word list's first clue;
  - how often the check would switch to another clue, with examples to read.
To avoid a model grading its own choice, the switch is also scored by the other model.

Usage:  python tools/compare_guesser.py 20 qwen2.5:1.5b qwen3.5:4b
"""

import contextlib
import io
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import support.llm  # noqa: E402
from student import strategy  # noqa: E402
from student.clue_rules import allowed_words  # noqa: E402
from student.vectors import MODEL  # noqa: E402
from tools.vocab_report import game_words  # noqa: E402


def boards(n: int, seed: int = 11) -> list[dict]:
    words = sorted({w.lower() for w in game_words()})
    rng, out = random.Random(seed), []
    for _ in range(n):
        w = rng.sample(words, 25)
        ours = rng.choice([9, 8, 6, 4])
        out.append({"ours": w[:ours], "opponents": w[9:17], "neutral": w[17:24],
                    "assassin": w[24:], "all": w})
    return out


def guess(model: str, clue: str, board: dict) -> tuple[list[str], float]:
    support.llm.MODEL = model
    start = time.monotonic()
    with contextlib.redirect_stdout(io.StringIO()):
        picks = strategy.qwen_guesses(clue, board, 60)
    if picks is None:
        raise RuntimeError(f"{model} gave no answer: is Ollama running?")
    return picks, time.monotonic() - start


def main() -> None:
    n, models = int(sys.argv[1]), sys.argv[2:]
    strategy.ollama_ready = lambda: True
    rows = []
    for i, board in enumerate(boards(n)):
        ranked = strategy.ranked_groups(allowed_words(list(MODEL), board), board)
        top = ranked[:strategy.CHECK_CANDIDATES]
        row = {"top": [c for c, _ in top], "targets": [cards for _, cards in top]}
        for model in models:
            guess(model, top[0][0], board)  # warm-up so loading time is not counted
            scores, seconds = [], []
            for clue, _ in top:
                picks, s = guess(model, clue, board)
                scores.append(strategy.guess_score(picks, board))
                seconds.append(s)
            row[model] = {"scores": scores, "seconds": seconds}
        rows.append(row)
        print(f"board {i + 1}: {row['top']} " +
              " ".join(f"{m}={row[m]['scores']}" for m in models), flush=True)

    print()
    for model in models:
        calls = [s for r in rows for s in r[model]["seconds"]]
        per_clue = [sum(r[model]["seconds"]) for r in rows]
        full = sum(r[model]["scores"][0] == int(r["top"][0].split()[1]) for r in rows)
        switch = [r for r in rows if max(r[model]["scores"]) > r[model]["scores"][0]]
        print(f"{model}: {sum(calls) / len(calls):.1f} s per call, slowest clue "
              f"{max(per_clue):.1f} s; understood the first clue fully on {full}/{len(rows)} boards; "
              f"check switches clue on {len(switch)}/{len(rows)}")
        for other in (m for m in models if m != model):
            gain = 0
            for r in switch:
                pick = r[model]["scores"].index(max(r[model]["scores"]))
                gain += r[other]["scores"][pick] - r[other]["scores"][0]
            print(f"    scored by {other}: switched clues open {gain:+d} cards in total")
        for r in switch[:5]:
            pick = r[model]["scores"].index(max(r[model]["scores"]))
            print(f"    {r['top'][0]} (for {', '.join(r['targets'][0])}) -> "
                  f"{r['top'][pick]} (for {', '.join(r['targets'][pick])})")


if __name__ == "__main__":
    main()
