# Captain

[Открыть инструкцию на русском](README.ru.md) · [Результаты проверки](ПРОВЕРКА.md)

This is the team’s local extension of [Mhmdaris15/codenames-captain](https://github.com/Mhmdaris15/codenames-captain/tree/e1048827dc1d800464e0bb64df5893390ca8de65). It preserves the course browser interface and combines the team's association lists, checks against all board words, disjoint group planning, local Qwen guessing and previous-clue history. The original documentation in docs is for historical reference.

Use Python 3.10 or later. In a virtual environment run `python setup_bot.py` once, then `python tests/test_captain.py` and `python agent.py`. For local guessing, prepare Ollama with `ollama pull qwen2.5:1.5b` before the event. The standard deck works without the model. The site needs a network connection. Do not edit the clue or show the captain’s board to guessers.

The [recorded games](docs/how-it-plays.html) and `tools/record_demo_game.py` use the original four-step strategy from c7fe2d7, preserved in `tools/replay_strategy.py`. The live button runs `student/strategy.py`.
