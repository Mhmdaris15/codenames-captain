"""Offline checks for student/strategy.py. No internet, Ollama or browser needed.

Run from the project folder:
    python tests/check_strategy.py

Checks that every clue is legal, fast and never missing, and that group clues
never point at a card that a dangerous card is linked to just as strongly.
The word list below is a sample of typical Codenames nouns, not the game's list.
"""

import contextlib
import io
import random
import sys
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from student import strategy  # noqa: E402
from student.clue_rules import validate_clue  # noqa: E402
from student.vectors import closest_match  # noqa: E402

POOL = list(dict.fromkeys("""
ракета луна звезда рыба якорь ключ замок корона поезд кошка мост банк гриб яблоко
врач снег часы стол книга окно музыка сыр лес нож солнце море гора река собака
лошадь птица змея волк медведь лиса кит акула паук пчела король королева принц
рыцарь пират шпион робот дракон призрак ангел школа больница театр кино музей
тюрьма церковь башня дворец самолёт корабль машина велосипед лодка вертолёт метро
трамвай телефон компьютер экран камера радио лампа свеча зеркало шляпа перчатка
сапог кольцо платье пояс карта письмо газета ручка бумага доска игла нитка молоток
пила лопата верёвка сеть мяч кукла барабан гитара скрипка пианино труба хлеб
молоко мёд суп торт вино чай кофе сахар соль перец лимон апельсин виноград морковь
картофель огонь вода воздух земля лёд дождь ветер облако молния гром радуга песок
камень золото серебро железо алмаз""".split()))

TIME_LIMIT = 60  # seconds per clue, from the hackathon rules


def board_from(words: list[str], ours: int = 9) -> dict:
    return {"ours": words[:ours], "opponents": words[9:17], "neutral": words[17:24],
            "assassin": words[24:25], "all": words}


def clue_for(board: dict) -> tuple[str, str, float]:
    """Return (clue, method, seconds) and check the clue is legal."""
    out = io.StringIO()
    start = time.perf_counter()
    with contextlib.redirect_stdout(out):
        clue = strategy.get_clue(board)
    seconds = time.perf_counter() - start
    validate_clue(clue, board)  # raises if the clue breaks a rule
    line = [l for l in out.getvalue().splitlines() if l.startswith("[strategy]")][-1]
    method = line.split("]", 1)[1].split(":", 1)[0].strip()
    return clue, method, seconds


def main() -> None:
    random.seed(1)
    failures = 0

    practice = ("ракета луна звезда рыба якорь ключ замок корона поезд "
                "кошка мост банк гриб яблоко врач снег часы "
                "стол книга окно музыка сыр лес нож солнце").split()
    clue, method, _ = clue_for(board_from(practice))
    print(f"practice board: {clue} ({method})")

    counts, methods, slowest, unsafe = Counter(), Counter(), 0.0, 0
    for _ in range(30):
        board = board_from(random.sample(POOL, 25))
        clue, method, seconds = clue_for(board)
        word, n = clue.split()
        counts[int(n)] += 1
        methods[method] += 1
        slowest = max(slowest, seconds)
        if method == "group":
            risk = strategy.danger(word, board)
            links = sorted((closest_match(word, [c]) for c in board["ours"]), reverse=True)
            if any(link <= risk for link in links[:int(n)]):
                unsafe += 1
    print(f"30 full boards: cards per clue {dict(sorted(counts.items()))}, "
          f"methods {dict(methods)}, slowest {slowest:.2f}s")

    end_methods = Counter()
    for _ in range(30):
        _, method, seconds = clue_for(board_from(random.sample(POOL, 25), ours=1))
        end_methods[method] += 1
        slowest = max(slowest, seconds)
    print(f"30 last-card boards: methods {dict(end_methods)}")

    if unsafe:
        print(f"FAIL: {unsafe} group clues tie with a dangerous card")
        failures += 1
    if slowest > TIME_LIMIT / 2:
        print(f"FAIL: slowest clue took {slowest:.1f}s, too close to the {TIME_LIMIT}s limit")
        failures += 1

    print("FAILED" if failures else "OK: every clue was legal, safe and fast")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
