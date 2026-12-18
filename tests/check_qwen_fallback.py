"""Check the Qwen step of the strategy with a fake model, so Ollama is not needed.

Run from the project folder:
    python tests/check_qwen_fallback.py

Covers: a good answer with extra words, a board word, a same-root word,
an English answer, an error inside ask(), and a model that hangs.
"""

import contextlib
import io
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import support.llm  # noqa: E402
from student import strategy  # noqa: E402

# Our cards are words the topic file does not know, so only Qwen can help.
WORDS = ("гриб волк лиса акула велосипед лодка шляпа сапог ручка "
         "кошка мост банк яблоко врач снег часы стол "
         "книга окно музыка сыр лес нож поезд солнце").split()
BOARD = {"ours": WORDS[:9], "opponents": WORDS[9:17], "neutral": WORDS[17:24],
         "assassin": WORDS[24:], "all": WORDS}


def hang(_question: str) -> str:
    time.sleep(120)
    return "мухомор"


def fail(_question: str) -> str:
    raise RuntimeError("Ollama is down")


CASES = [
    # (description, fake ask(), time budget, expected clue)
    ("good answer with extra words", lambda q: "Ответ: Мухомор.", 40, "мухомор 1"),
    ("answer is a board word", lambda q: "Гриб", 40, None),
    ("answer shares a root with a card", lambda q: "грибной", 40, None),
    ("answer in English", lambda q: "mushroom", 40, None),
    ("plural turns into base form", lambda q: "Мухоморы", 40, "мухомор 1"),
    ("looks like a card (сапожник/сапог)", lambda q: "Сапожник", 40, None),
    ("not a noun", lambda q: "Ядовитый", 40, None),
    ("ask() raises an error", fail, 40, None),
    ("ask() hangs", hang, 8, None),
]


def main() -> None:
    failures = 0
    strategy.ollama_ready = lambda: True  # pretend Ollama is running
    for name, fake, budget, expected in CASES:
        support.llm.ask = fake
        strategy.TIME_BUDGET = budget
        start = time.monotonic()
        with contextlib.redirect_stdout(io.StringIO()):
            clue = strategy.qwen_clue(BOARD, start)
        seconds = time.monotonic() - start
        ok = clue == expected and seconds <= budget + 1
        failures += not ok
        print(f"{'ok  ' if ok else 'FAIL'} {name:<34} -> {clue!r} in {seconds:.1f}s")
    print("FAILED" if failures else "OK: the Qwen step handles every case")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
