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

    # Two distinct shared neighbors can make a clue ambiguous without any
    # direct match. Never count unrelated bridges on different cards together.
    water = dict(ours=["раковина", "течение"], opponents=["Байкал"],
                 neutral=[], assassin=["опера"])
    assert strategy.closest_match("ныряние", ["Байкал"]) == 0
    assert strategy.indirect_risk("ныряние", ["Байкал"]) == 1
    assert strategy.indirect_risk("ныряние", ["бассейн", "канал"]) == 0.25
    assert strategy.indirect_risk("тайга", ["вода"]) == 0.25
    assert strategy.group_clue(["ныряние", "море"], water) is None
    assert strategy.single_clue(["ныряние"], water) is None
    assert strategy.filler_clue(["ныряние"], water) is None
    plain = dict(water, opponents=[])
    assert strategy.group_clue(["ныряние"], plain) == "ныряние 2"
    assert strategy.group_clue(["ныряние"], dict(plain, neutral=["байкал"])) is None
    assert strategy.group_clue(["ныряние"], dict(plain, assassin=["байкал"])) is None
    # A model prediction confirms a weak association with one wrong card.
    weak = dict(plain, opponents=["бассейн"])
    with patch.object(strategy, "ollama_ready", return_value=True), patch.object(
            strategy, "qwen_guesses", return_value=["раковина", "бассейн"]):
        options = strategy.ranked_groups(["ныряние"], weak)
        assert options and strategy.checked_clue(options, weak, time.monotonic()) is None
    print("ok   indirect associations and fallback safety")
    mixed = [("крыло 2", ["самолёт", "птица"]), ("юпитер 1", ["сатурн"]),
             ("штурвал 1", ["корабль"])]
    board = dict(ours=["самолёт", "птица", "сатурн", "корабль", "Нью-Йорк"],
                 opponents=["колонна", "амфибия"], neutral=["Европа"], assassin=["нож"])
    with patch.object(strategy, "ollama_ready", return_value=True), patch.object(
            strategy, "qwen_guesses", return_value=["колонна", "Европа"]) as guess:
        assert strategy.checked_clue(mixed, board, time.monotonic()) == "крыло 2"
        assert guess.call_count == 2
        guess.return_value = ["нож"]
        assert strategy.checked_clue(mixed, board, time.monotonic()) == "штурвал 1"
        guess.side_effect = [["колонна"], ["сатурн"]]
        assert strategy.checked_clue(mixed, board, time.monotonic()) == "юпитер 1"
        guess.side_effect = None
        guess.return_value = ["кошка", "ракета"]
        assert strategy.checked_clue(RANKED, BOARD, time.monotonic()) == "космос 2"
    assert strategy.guess_score(["Нью-Йорк"], board, ["корабль"]) == 0
    assert strategy.guess_score(["самолёт", "нож"], board, mixed[0][1]) == -10
    print("ok   group size, intended targets and assassin fallback")
    # Equal counts and risk: prefer the pair from narrower topics, even offline.
    compact = dict(ours=["карта", "москва", "снеговик", "перчатка"],
                   opponents=["блин"], neutral=["акт"], assassin=["больница"])
    ordered = strategy.ranked_groups(["тайга", "зима"], compact)
    assert ordered[0][0] == "зима 2" and len(ordered) == 2
    with patch.object(strategy, "ollama_ready", return_value=False):
        assert strategy.checked_clue(ordered, compact, time.monotonic()) == "зима 2"

    # Synthetic board reproducing the observed partial scores.
    winter = dict(ours=["сибирь", "урал", "снег", "лёд"], opponents=["город"],
                  neutral=["окно"], assassin=["нож"])
    clues = [("тайга 2", ["сибирь", "урал"]), ("зима 2", ["снег", "лёд"]),
             ("сугроб 1", ["снег"])]
    trio = [("мороз 3", ["сибирь", "снег", "лёд"])]
    for options, answers, expected in [
        (clues, [["город", "окно"], ["снег", "окно"]], "зима 2"),
        (clues, [["сибирь", "окно"], ["снег", "город"]], "тайга 2"),
        (clues, [["сибирь", "окно"], None], "тайга 2"),
        (clues, [["город"], ["окно"], ["снег"]], "сугроб 1"),
        (clues, [["город", "нож"], ["окно"], ["урал"]], "зима 2"),
        (clues, [["нож"], ["нож"], ["нож"]], None),
        (trio + clues, [["снег", "лёд", "окно"], ["город"], ["снег", "лёд"]], "зима 2"),
        (trio + clues, [["окно"], ["город"], ["город"], ["снег"]], "сугроб 1"),
    ]:
        with patch.object(strategy, "ollama_ready", return_value=True), patch.object(
                strategy, "qwen_guesses", side_effect=answers) as guess:
            actual = strategy.checked_clue(options, winter, time.monotonic())
            assert actual == expected, (actual, expected)
            assert guess.call_count == len(answers) <= strategy.CHECK_CANDIDATES + 1
    print("ok   partial matches, ties, vetoes and verified single fallback")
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
