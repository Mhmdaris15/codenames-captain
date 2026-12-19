"""Check the "Qwen plays the guesser" step (checked_clue) with a fake model.

Run from the project folder:
    python tests/check_guesser.py

The fake model reads the numbered card list from the question and answers with the
numbers of the cards we tell it to pick, so no Ollama is needed.
"""

import contextlib
import io
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import support.llm  # noqa: E402
from student import strategy  # noqa: E402

BOARD = {"ours": ["ракета", "луна", "звезда", "кошка"], "opponents": ["рыба", "якорь", "банк"],
         "neutral": ["стол", "окно"], "assassin": ["нож"]}
BOARD["all"] = sum((BOARD[k] for k in ("ours", "opponents", "neutral", "assassin")), [])
# What the word list ranked, best first.
RANKED = [("орбита 2", ["луна", "звезда"]), ("телескоп 2", ["луна", "звезда"]),
          ("космос 2", ["ракета", "звезда"])]


def picks(choices: dict[str, list[str]], extra: str = ""):
    """A fake ask(): for clue word X answer with the numbers of choices[X]."""
    def ask(question: str) -> str:
        word = re.search(r"подсказку «(.+?)»", question).group(1)
        listing = dict(re.findall(r"^(\d+)\. (.+)$", question, re.M))
        number = {card: n for n, card in listing.items()}
        return extra + ", ".join(number[card] for card in choices.get(word, []))
    return ask


def hang(_question: str) -> str:
    time.sleep(120)
    return "1"


def fail(_question: str) -> str:
    raise RuntimeError("Ollama is down")


def no_colours(question: str) -> str:
    """The question must not tell the guesser which cards are ours."""
    assert all(w not in question for w in ("красн", "син", "наш", "чёрн", "убийц")), question
    assert all(card in question for card in BOARD["all"]), question
    return "1, 2"


CASES = [
    # (description, fake ask(), Ollama ready, time budget, expected clue)
    ("first clue understood: keep it", picks({"орбита": ["луна", "звезда"],
                                              "телескоп": ["луна", "звезда"]}), True, 40, "орбита 2"),
    ("second clue understood better", picks({"орбита": ["луна", "рыба"],
                                             "телескоп": ["звезда", "луна"]}), True, 40, "телескоп 2"),
    ("first clue leads to the assassin", picks({"орбита": ["нож", "луна"],
                                                "телескоп": ["стол"]}), True, 40, "телескоп 2"),
    ("third is best", picks({"орбита": ["окно"], "телескоп": ["банк"],
                             "космос": ["ракета", "звезда"]}), True, 40, "космос 2"),
    ("answer has extra words", picks({"телескоп": ["луна", "звезда"]}, "Карточки: "), True, 40,
     "телескоп 2"),
    ("answer uses card names, not numbers", lambda q: "Звезда, луна", True, 40, "орбита 2"),
    ("names first card wrong, then right", lambda q: "окно и луна", True, 40, "орбита 2"),
    ("question shows no colours", no_colours, True, 40, None),
    ("Ollama not running", picks({"космос": ["ракета", "звезда"]}), False, 40, "орбита 2"),
    ("ask() raises an error", fail, True, 40, "орбита 2"),
    ("ask() hangs", hang, True, 8, "орбита 2"),
]


def main() -> None:
    from unittest.mock import patch

    mixed = [("крыло 2", ["самолёт", "птица"]), ("юпитер 1", ["сатурн"]),
             ("штурвал 1", ["корабль"])]
    board = dict(ours=["самолёт", "птица", "сатурн", "корабль", "Нью-Йорк"],
                 opponents=["колонна", "амфибия"], neutral=["Европа"], assassin=["нож"])
    with patch.object(strategy, "ollama_ready", return_value=True), patch.object(
            strategy, "qwen_guesses", return_value=["колонна", "Европа"]) as guess:
        assert strategy.checked_clue(mixed, board, time.monotonic()) == "крыло 2"
        assert guess.call_count == 1
        guess.return_value = ["нож"]
        assert strategy.checked_clue(mixed, board, time.monotonic()) == "юпитер 1"
        guess.return_value = ["кошка", "ракета"]
        assert strategy.checked_clue(RANKED, BOARD, time.monotonic()) == "орбита 2"
    assert strategy.guess_score(["Нью-Йорк"], board, ["корабль"]) == 0
    assert strategy.guess_score(["самолёт", "нож"], board, mixed[0][1]) == -10
    print("ok   group size, intended targets and assassin fallback")
    failures = 0
    for name, fake, ready, budget, expected in CASES:
        support.llm.ask = fake
        strategy.ollama_ready = lambda ready=ready: ready
        strategy.TIME_BUDGET = budget
        start = time.monotonic()
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                clue = strategy.checked_clue(RANKED, BOARD, start)
            ok = expected is None or clue == expected
        except AssertionError as error:
            clue, ok = f"assert: {error}"[:60], False
        seconds = time.monotonic() - start
        ok = ok and seconds <= budget + 1
        failures += not ok
        print(f"{'ok  ' if ok else 'FAIL'} {name:<36} -> {clue!r} in {seconds:.1f}s")
    print("FAILED" if failures else "OK: the guesser check handles every case")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
