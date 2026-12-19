# Codenames Captain

**English** | [Русский](README.ru.md)

[![Tests](https://github.com/Mhmdaris15/codenames-captain/actions/workflows/tests.yml/badge.svg)](https://github.com/Mhmdaris15/codenames-captain/actions/workflows/tests.yml)

Our team's bot for the ITMO Python course hackathon. On the last class, teams play
[Codenames](https://codenames.typeowl.ru) against each other. **The bot is the spymaster:** it
looks at the board and gives a one-word clue with a number. **The team guesses** which cards the clue points to.

**Try it in the browser, nothing to install: [https://mhmdaris15.github.io/codenames-captain/](https://mhmdaris15.github.io/codenames-captain/)**

| Page | What it is |
|---|---|
| [Practice](docs/practice.html) | You guess, the bot is your captain, on boards from the game's 400 words. After each turn it shows why it chose the clue. Also runs Qwen2.5-1.5B in the browser (WebLLM, Chrome or Edge with WebGPU) |
| [Replays](docs/how-it-plays.html) | An animated replay of three games recorded with the real bot and real Qwen |
| [Field manual](docs/field-manual.html) | The hackathon rules, a practice board, a code map, a setup checklist and a quiz |

The practice page runs a JavaScript copy of `student/strategy.py` (`docs/js/bot.js`) that gives the same clue as the Python bot on the same board.

## Contents

- [Quick start](#quick-start)
- [Game day](#game-day)
- [Hackathon rules](#hackathon-rules)
- [How the bot picks a clue](#how-the-bot-picks-a-clue)
- [Project structure](#project-structure)
- [Testing](#testing)
- [Known limitations](#known-limitations)
- [Credits](#credits)

## Quick start

You need Python 3.10 or newer, on Windows, macOS or Linux.

```bash
git clone https://github.com/Mhmdaris15/codenames-captain.git
cd codenames-captain
python setup_bot.py   # once: installs Playwright, pymorphy3 and Chromium
python agent.py       # every game: opens the game site with our button
```

In the browser that opens, join a room as the captain. On your turn, click
**«Предложить шифр»** (suggest a clue) and send the clue with **«+»**.

If `setup_bot.py` ends with `Failed to install browsers` but Chromium was installed before,
the bot may still work. Run `python agent.py` and check.

### Optional: Qwen

Qwen does two jobs: it **plays the guesser** to check our best clues, and it suggests a word for
cards the word list doesn't know. The model is `qwen3.5:4b` (allowed since 19.12; set in
[`support/llm.py`](support/llm.py), the only place to change it). To turn this on:

1. Install [Ollama](https://ollama.com/download).
2. On a laptop with Intel graphics, let Ollama use them. It makes each answer about 1.4 s instead of
   7–20 s. Run this once in PowerShell, then quit Ollama from the tray and open it again:
   ```powershell
   setx OLLAMA_IGPU_ENABLE 1
   ```
3. Download the model once, before game day (about 3.3 GB):
   ```bash
   ollama pull qwen3.5:4b
   ```
   If that fails with `redirect target not allowed ... non-public` (some VPNs cause this),
   run `python tools/fetch_model.py qwen3.5:4b` instead.
4. Load it into memory before the game. The first answer takes 30–60 s; after that the model stays
   loaded for an hour: `python check_ollama.py` (Kate's check: it asks a test question and says
   whether the model answered correctly and how fast).

If Ollama isn't running or the model isn't downloaded, the bot skips both Qwen steps and still gives
a clue from the word list. To go back to the old model, set `MODEL = "qwen2.5:1.5b"` in `support/llm.py`.

## Game day

1. The captain runs `python agent.py` on their laptop and joins the room as captain.
2. On each turn the captain clicks «Предложить шифр». The clue appears in the input box.
3. The captain sends it **exactly as it is** with «+». Editing it by hand is against the rules.
4. The team discusses and opens cards. Stop when unsure: a neutral card ends the turn, an
   opponent card helps them, and the assassin (black card) loses the game.

Before the game: charge the laptop, open Ollama and load the model (step 4 above), and get one test
clue in a practice room. Keep a second laptop with the project ready as a backup.

## Hackathon rules

From the course instructor's announcement. Breaking any of them means a technical loss.

| Rule | What it means for the code |
|---|---|
| Only one LLM at clue time: Qwen, 1.5B, or since 19.12 also 4B or 9B | We use `qwen3.5:4b`. No ChatGPT, Claude or other models during the game. Word lists and dictionaries are fine |
| At most 10 model calls and 1 minute per clue | The bot uses at most 6 calls (3 checks + 3 suggestions) and stops asking after 40 seconds |
| The clue is one Russian word and a number | `validate_clue()` rejects anything else |
| No board words, their forms or same-root words; no abbreviations or hyphenated words | Checked with pymorphy3 and `student/data/families.txt` |
| No other LLMs or manual edits during the game; the algorithm is fixed in advance | The captain sends what the bot gives |
| It must not crash without internet | The strategy works offline; Qwen runs locally and is optional |
| The team must be able to explain the code | Read this file and the field manual |

The winning team gets 20 exam points. Full game rules: [codenames.me/rules.pdf](https://codenames.me/rules.pdf).

## How the bot picks a clue

The button calls `get_clue(board)` in [`student/strategy.py`](student/strategy.py). It tries four
methods in order and uses the first one that works:

| # | Method | What it does |
|---|---|---|
| 1 | `group_clue` + `checked_clue` | Finds a word for up to 3 of our cards at once. A card only counts if the word is linked to it **more strongly than to any opponent, neutral or assassin card**. Prefers more cards, then a bigger safety margin. If Ollama is running, Qwen then **plays the guesser** on the 3 best words: it sees the clue and the closed cards without colours and names the cards it would open. We keep the word that leads it to the most of our cards before a wrong one; a word that leads it to the assassin loses. Ties keep the word list's order |
| 2 | `single_clue` | The starter logic: the best word for one card. Never picks a word linked to the assassin |
| 3 | `qwen_clue` | If our cards aren't in the word list and Ollama is running, asks Qwen for an association. The answer must pass the rules plus two extra checks: it must be a noun (used in its base form), and it must not start with the same 4 letters as any board word |
| 4 | `filler_clue` | A legal word linked to no dangerous card. It only exists so the bot never fails to give a clue |

**Where the links come from:** [`student/vectors.py`](student/vectors.py) reads
[`student/слова_для_подсказок.txt`](student/слова_для_подсказок.txt). Each line is one topic, such as
`зима мороз метель лёд …`. Two words are linked if they're on the same line, and the link is stronger
the more lines they share.

**Settings** at the top of `strategy.py`:

| Name | Value | Meaning |
|---|---|---|
| `MAX_COUNT` | 3 | Never promise more than 3 cards |
| `ASSASSIN_WEIGHT` | 1.25 | A link to the assassin counts 25% more than other danger |
| `TIME_BUDGET` | 40 | Seconds per clue (the limit is 60) |
| `MAX_QWEN_CALLS` | 3 | Model calls per clue (the limit is 10) |

The console shows which method gave each clue, for example `[strategy] group: орбита 2`.

## Project structure

```
codenames-captain/
├── agent.py                   start the bot (run before every game)
├── setup_bot.py               install the libraries (run once)
├── student/                   our part
│   ├── strategy.py            how a clue is chosen: edit this
│   ├── vectors.py             word links from the topic file
│   ├── слова_для_подсказок.txt  188 topic lines: the bot's vocabulary
│   ├── clue_rules.py          rule checks: allowed_words, validate_clue
│   ├── russian.py             word forms and same-root families
│   ├── board.py               the board format get_clue receives
│   └── data/                  families.txt, extra_families.txt and their sources
├── support/                   starter plumbing: leave as it is
│   ├── browser.py             opens Chromium and adds the button
│   ├── button.js              reads card colours from the page
│   └── llm.py                 ask(): talks to Qwen through Ollama
├── tests/                     offline checks, also run by GitHub Actions
├── tools/                     helper scripts, see below
└── docs/                      the GitHub Pages site: index, practice, replays, field manual
```

## Testing

These checks run offline, with no browser or Ollama needed:

```bash
python tests/check_strategy.py       # clues are legal, safe and fast on sample boards
python tests/check_qwen_fallback.py  # the Qwen suggestion step, tested with a fake model
python tests/check_guesser.py        # the Qwen guesser check, tested with a fake model
```

Helper scripts in `tools/` (they download the game's word pack once and cache it):

```bash
python tools/vocab_report.py --missing        # how well the topic file covers the game's 400 words
python tools/export_web_data.py               # rebuild docs/data/bot.json after editing the topic file
python tools/python_clues.py 150 > tools/.cache/python_clues.json
node tools/check_web_bot.mjs                  # the browser bot must give the same clues as Python
python tools/record_demo_game.py --page 9 3 6 # re-record the replays
python tools/compare_guesser.py 12 qwen2.5:1.5b qwen3.5:4b  # speed and accuracy of Qwen as the guesser
python tools/fetch_model.py qwen3.5:4b        # download a model when `ollama pull` fails behind a VPN
```

[GitHub Actions](.github/workflows/tests.yml) runs these checks on every push and pull request, on
Windows and Linux with Python 3.12 and 3.13. If the badge at the top is red, don't take that
version to the game.

## Known limitations

Measured with `tools/vocab_report.py` on the game's real 400 words, with simulated guessers.

- **Every game word is in the topic file**, and after our expansion to 403 lines, 395 of 400 appear on two
  or more lines (before: 133). In 40 simulated games the bot found all 9 cards every time.
- **Still mostly 1-card clues later in a game.** It averages 1.14 cards per turn (1.03 before the
  expansion). More lines that put two game words under one clear clue word is the way to raise it.
- **Real people don't think like the word list.** The simulated guessers follow the bot's own links,
  so treat these numbers as an upper bound.
- **Filler clues aren't real hints.** If a clue doesn't seem to fit any card, end the turn.
- Without Ollama, cards outside the vocabulary only get filler clues.
- **The guesser check is unproven.** On 12 boards `qwen3.5:4b` fully understood the word list's first
  clue 4 times (1.5B: once) and switched to another clue 4 times. The switches read sensibly, but only
  real games can show whether people agree with Qwen more than with the word list.

## Credits

- Starter code (`agent.py`, `setup_bot.py`, `support/`, and the original `student/` files) by the
  course instructor. The strategy, tests, workflow, docs and field manual were added by our team.
- `student/data/families.txt` is adapted from [MorphyNet](https://github.com/kbatsuren/MorphyNet)
  by Khuyagbaatar Batsuren, Gábor Bella and Fausto Giunchiglia, under
  [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/). See
  [`student/data/SOURCES.md`](student/data/SOURCES.md).
- Codenames is a board game by Vlaada Chvátil, published by Czech Games Edition.
