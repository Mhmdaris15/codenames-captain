"""Print random boards from the game's pack with the Python bot's clue for each, as JSON.

Used by tools/check_web_bot.mjs. Usage: python tools/python_clues.py 150 > tools/.cache/python_clues.json
Qwen is switched off, because the browser copy has no Qwen step inside get_clue.
"""

import contextlib
import io
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from student import strategy  # noqa: E402
from vocab_report import game_words  # noqa: E402

strategy.ollama_ready = lambda: False
rng = random.Random(5)
words = game_words()
cases = []
for i in range(int(sys.argv[1]) if len(sys.argv) > 1 else 150):
    cards = rng.sample(words, 25)
    ours = rng.randint(1, 9)  # also boards late in the game
    board = {"ours": cards[:ours], "opponents": cards[9:17], "neutral": cards[17:24],
             "assassin": cards[24:], "all": cards}
    with contextlib.redirect_stdout(io.StringIO()):
        clue = strategy.get_clue(board)
    cases.append({"board": board, "clue": clue})
json.dump(cases, sys.stdout, ensure_ascii=False)
