"""Export what the browser copy of the bot needs: docs/data/bot.json.

The practice page (docs/practice.html) runs a JavaScript port of student/strategy.py.
JavaScript has no pymorphy3, so the rule checks are precomputed here:
- "lines": the topic lines from слова_для_подсказок.txt (the bot's word links)
- "cands": every word that can ever be a clue, with its same-root families
- "cards": every word of the game's pack, with the families it blocks
A clue is allowed on a board when its families share nothing with the families of
any card on the board, exactly as allowed_words() decides in Python.

Run from the project folder after changing the topic file:
    python tools/export_web_data.py
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from student.clue_rules import word_problem  # noqa: E402
from student.russian import russian_words, word_families  # noqa: E402
from student.vectors import DATA, MODEL  # noqa: E402
from vocab_report import game_words  # noqa: E402

OUT = ROOT / "docs" / "data" / "bot.json"


def main() -> None:
    pack = game_words()
    families: dict[str, int] = {}

    def ids(fams: set[str]) -> list[int]:
        return sorted(families.setdefault(f, len(families)) for f in fams)

    # word_problem with nothing blocked runs every check except the board one.
    cands = {word: ids(word_families(word)) for word in MODEL if word_problem(word, {}) is None}
    cards = {card: ids({f for w in russian_words(card) for f in word_families(w)}) for card in pack}
    lines = [line for line in DATA.read_text(encoding="utf-8").splitlines() if line.strip()]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"lines": lines, "cands": cands, "cards": cards, "pack": pack},
                              ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)}: {len(lines)} lines, {len(cands)} clue words, "
          f"{len(cards)} cards, {OUT.stat().st_size // 1024} KB")


if __name__ == "__main__":
    main()
