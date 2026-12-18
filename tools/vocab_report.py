"""How well слова_для_подсказок.txt covers the game's real word list, and how the bot plays on it.

Run from the project folder (needs internet once to download the game's word pack):
    python tools/vocab_report.py            # coverage + 40 simulated games
    python tools/vocab_report.py --missing  # also list card words with fewer than 2 topic lines

The pack comes from the game site (https://codenames.typeowl.ru/packs/original) and is cached
in tools/.cache/, which git ignores. Games use simulated guessers, as in record_demo_game.py,
with Qwen switched off so the numbers measure the word list alone.
"""

import argparse
import contextlib
import io
import json
import random
import sys
import urllib.request
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from student import strategy  # noqa: E402
from student.vectors import DATA, closest_match  # noqa: E402

PACK_URL = "https://codenames.typeowl.ru/packs/original"
CACHE = ROOT / "tools" / ".cache" / "pack_original.json"


def game_words() -> list[str]:
    if not CACHE.exists():
        CACHE.parent.mkdir(parents=True, exist_ok=True)
        request = urllib.request.Request(PACK_URL, headers={"User-Agent": "Mozilla/5.0"})
        CACHE.write_bytes(urllib.request.urlopen(request, timeout=30).read())
    return json.loads(CACHE.read_text(encoding="utf-8"))


def topic_counts() -> Counter:
    """For each word, how many topic lines contain it (lowercase, ё as е)."""
    counts = Counter()
    for line in DATA.read_text(encoding="utf-8").lower().splitlines():
        counts.update({w.replace("ё", "е") for w in line.split()})
    return counts


def simulate(words: list[str], seed: int) -> tuple[int, int]:
    """Play red's side only until stuck: return (turns, red cards found)."""
    rng = random.Random(seed)
    cards = rng.sample(words, 25)
    colors = dict(zip(cards, ["red"] * 9 + ["blue"] * 8 + ["neutral"] * 7 + ["assassin"]))
    closed, turns, found = set(cards), 0, 0
    while found < 9 and turns < 15:
        board = {"ours": [], "opponents": [], "neutral": [], "assassin": [], "all": cards}
        for c in closed:
            k = colors[c]
            board["ours" if k == "red" else "opponents" if k == "blue" else k].append(c)
        with contextlib.redirect_stdout(io.StringIO()):
            clue = strategy.get_clue(board)
        word, n = clue.split()[0], int(clue.split()[1])
        turns += 1
        ranked = sorted((c for c in closed if closest_match(word, [c]) > 0),
                        key=lambda c: -closest_match(word, [c]))
        if not ranked:
            break  # nothing fits: the team would pass, and the bot is stuck
        for c in ranked[:n]:
            closed.discard(c)
            if colors[c] != "red":
                break
            found += 1
    return turns, found


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--missing", action="store_true")
    parser.add_argument("--games", type=int, default=40)
    args = parser.parse_args()

    words = game_words()
    counts = topic_counts()
    norm = {w: w.lower().replace("ё", "е") for w in words}
    by_lines = Counter(min(counts[norm[w]], 3) for w in words)
    print(f"{len(words)} game words. Topic lines per word: "
          f"0 lines {by_lines[0]}, 1 line {by_lines[1]}, 2 lines {by_lines[2]}, 3+ lines {by_lines[3]}")

    strategy.ollama_ready = lambda: False  # measure the word list alone
    results = [simulate(words, s) for s in range(args.games)]
    found = sum(f for _, f in results)
    turns = sum(t for t, _ in results)
    full = sum(f == 9 for _, f in results)
    print(f"{args.games} simulated games: {found / args.games:.1f} of 9 red cards found, "
          f"{found / turns:.2f} cards per turn, all 9 found in {full} games")

    if args.missing:
        weak = sorted(w for w in words if counts[norm[w]] < 2)
        print(f"\n{len(weak)} words with fewer than 2 topic lines:\n" + " ".join(weak))


if __name__ == "__main__":
    main()
