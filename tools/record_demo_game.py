"""Record a full simulated game for the animated demo page (docs/how-it-plays.html).

Both captains use the original demo strategy (tools/replay_strategy.py). The guessers are simulated:
they open the closed cards most strongly linked to the clue in the bot's word list,
up to the number given, and stop at the first card that is not theirs.
For a Qwen clue the word list knows nothing, so we assume the team finds the card
Qwen was asked about, as a person would.

Run from the project folder:
    python tools/record_demo_game.py --seed 7 > docs/demo-game.json
Prints a short summary to stderr so you can pick a seed with an interesting game.
"""

import argparse
import contextlib
import io
import json
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tools import replay_strategy as strategy  # noqa: E402
from student.clue_rules import allowed_words  # noqa: E402
from student.vectors import MODEL, closest_match  # noqa: E402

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

OTHER = {"red": "blue", "blue": "red"}


def board_for(team: str, colors: dict, closed: set) -> dict:
    """The board dict the bot gets, as button.js would build it for this team."""
    board = {"ours": [], "opponents": [], "neutral": [], "assassin": [], "all": list(colors)}
    for word, color in colors.items():
        if word not in closed:
            continue
        group = ("ours" if color == team else "neutral" if color == "neutral"
                 else "assassin" if color == "assassin" else "opponents")
        board[group].append(word)
    return board


def bot_reasoning(board: dict, top: int = 5) -> list[dict]:
    """Best candidate words the way group_clue ranks them, for the 'bot's brain' panel."""
    rows = []
    for word in allowed_words(list(MODEL), board):
        risk = strategy.danger(word, board)
        links = {c: closest_match(word, [c]) for c in board["ours"]}
        cards = sorted((c for c, l in links.items() if l > risk), key=lambda c: -links[c])
        cards = cards[:strategy.MAX_COUNT]
        if cards:
            weakest = min(links[c] for c in cards)
            rows.append({"word": word, "cards": cards, "margin": weakest - risk, "risk": risk})
    rows.sort(key=lambda r: (len(r["cards"]), r["margin"], -r["risk"], r["word"]), reverse=True)
    return rows[:top]


def play(seed: int) -> dict:
    rng = random.Random(seed)
    words = rng.sample(POOL, 25)
    colors = {}
    for i, word in enumerate(words):
        colors[word] = ("red" if i < 9 else "blue" if i < 17 else "neutral" if i < 24 else "assassin")
    order = words[:]
    rng.shuffle(order)
    colors = {w: colors[w] for w in order}  # board order on screen
    closed = set(order)
    turns, team, winner = [], "red", None

    asked = []
    real_ask = strategy.ask_with_timeout

    def spy_ask(question, seconds):
        asked.append(question.split("«")[1].split("»")[0])
        return real_ask(question, seconds)

    strategy.ask_with_timeout = spy_ask

    while winner is None and len(turns) < 30:
        board = board_for(team, colors, closed)
        asked.clear()
        out = io.StringIO()
        start = time.perf_counter()
        with contextlib.redirect_stdout(out):
            clue = strategy.get_clue(board)
        seconds = time.perf_counter() - start
        method = out.getvalue().split("] ", 1)[1].split(":", 1)[0]
        word, n = clue.split()[0], int(clue.split()[1])

        links = {c: closest_match(word, [c]) for c in closed}
        if method == "group":
            risk = strategy.danger(word, board)
            targets = sorted((c for c in board["ours"] if links[c] > risk),
                             key=lambda c: -links[c])[:n]
        elif method == "single":
            targets = [max(board["ours"], key=lambda c: (links[c], c))]
        elif method == "qwen":
            targets = asked[-1:]
        else:
            targets = []

        # Simulated guessers: strongest link first; for Qwen, the asked card.
        ranked = sorted((c for c in order if c in closed and links[c] > 0),
                        key=lambda c: -links[c])
        if method == "qwen":
            ranked = targets + [c for c in ranked if c not in targets]
        guesses = []
        for card in ranked[:n]:
            closed.discard(card)
            guesses.append({"card": card, "color": colors[card]})
            if colors[card] == "assassin":
                winner = OTHER[team]
                break
            for side in ("red", "blue"):
                if not any(colors[c] == side for c in closed):
                    winner = side
            if winner or colors[card] != team:
                break

        turns.append({
            "team": team, "clue": word, "count": n, "method": method,
            "seconds": round(seconds, 2), "targets": targets,
            "danger": round(strategy.danger(word, board), 2),
            "links": {c: l for c, l in links.items() if l > 0},
            "brain": bot_reasoning(board) if method in ("group", "single") else [],
            "asked": asked[:], "guesses": guesses,
        })
        team = OTHER[team]

    strategy.ask_with_timeout = real_ask
    return {"seed": seed, "board": [{"word": w, "color": c} for w, c in colors.items()],
            "turns": turns, "winner": winner,
            "qwen": strategy.ollama_ready()}


PAGE = Path(__file__).resolve().parents[1] / "docs" / "how-it-plays.html"


def inject(games: list[dict]) -> None:
    """Put the recorded games inside docs/how-it-plays.html, between its markers."""
    html = PAGE.read_text(encoding="utf-8")
    head, rest = html.split("<!--games-start-->", 1)
    _, tail = rest.split("<!--games-end-->", 1)
    data = json.dumps(games, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    block = f'<!--games-start--><script id="games" type="application/json">{data}</script><!--games-end-->'
    PAGE.write_text(head + block + tail, encoding="utf-8")
    print(f"updated {PAGE.name} with {len(games)} games", file=sys.stderr)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--page", type=int, nargs="+", metavar="SEED",
                        help="record these seeds and put them into docs/how-it-plays.html")
    args = parser.parse_args()
    if args.page:
        inject([play(seed) for seed in args.page])
        return
    game = play(args.seed)
    for t in game["turns"]:
        got = ", ".join(f"{g['card']}({g['color'][0]})" for g in t["guesses"]) or "pass"
        print(f"{t['team']:<4} {t['clue']} {t['count']} [{t['method']}, {t['seconds']}s] -> {got}",
              file=sys.stderr)
    print(f"winner: {game['winner']} in {len(game['turns'])} turns, qwen ready: {game['qwen']}",
          file=sys.stderr)
    json.dump(game, sys.stdout, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
