"""Кнопка «Предложить шифр» вызывает get_clue(board) на ноутбуке капитана.

Стратегия перебирает четыре способа по очереди и берёт первый, который сработал:

1. group_clue  — одно слово сразу для 2–3 своих карточек. Карточка засчитывается,
                 только если слово связано с ней сильнее, чем с любой опасной.
                 Если Ollama запущена, checked_clue даёт Qwen сыграть угадывающего:
                 она видит подсказку и закрытые карточки без цветов и выбирает.
                 Сравниваем точные попадания. При нуле у всех проверяем одиночную.
2. single_clue — только если связь со своей карточкой сильнее риска.
3. qwen_clue   — если словарь не знает наших карточек, спрашиваем Qwen.
                 Только когда Ollama уже запущена, не больше MAX_QWEN_CALLS
                 запросов и не дольше TIME_BUDGET секунд.
4. filler_clue — последнее допустимое слово с наименьшим известным риском.

The strategy tries four methods in order and uses the first that works:
group clue (2–3 cards, checked by Qwen as a guesser if Ollama is running) → single clue
→ Qwen (if Ollama is running) → safe filler.
"""

import json
import random
import re
import threading
import time
from urllib.request import urlopen

from .board import Board
from .clue_rules import allowed_words, validate_clue
from .russian import dictionary_entries, russian_words
from .vectors import DATA, MODEL, closest_match

MAX_COUNT = 3  # Никогда не обещаем больше 3 карточек: так команде проще угадать.
ASSASSIN_WEIGHT = 1.25  # Связь с чёрной карточкой опаснее остальных.
TIME_BUDGET = 40  # Секунд на одну подсказку. Лимит соревнования — 60.
MAX_QWEN_CALLS = 3  # Запросов к модели в qwen_clue. Лимит — 10 на подсказку.
CHECK_CANDIDATES = 3  # До 3 групп, 1 запасная одиночная, 3 запроса в qwen_clue: 7 ≤ 10.
# Слова, которыми маленькая модель любит начинать ответ: «Ответ: ...», «Это ...».
QWEN_FILLER = {"ответ", "слово", "это", "ассоциация", "существительное", "одно", "конечно"}


def topic_widths(text: str) -> dict[str, dict[str, int]]:
    """Для каждой пары запомнить размер самой короткой общей темы."""
    widths = {}
    for line in text.lower().splitlines():
        words = set(line.split())
        for hint in words:
            row = widths.setdefault(hint, {})
            for word in words:
                key = word.replace("ё", "е")
                row[key] = min(row.get(key, len(words)), len(words))
    return widths


TOPIC_WIDTHS = topic_widths(DATA.read_text(encoding="utf-8"))


def widest_topic(hint: str, cards: list[str]) -> int:
    """Насколько широка тема у наименее конкретной связи в группе."""
    widths = TOPIC_WIDTHS[hint]
    return max(min(widths[w] for w in card.lower().replace("ё", "е").split() if w in widths)
               for card in cards)


def get_clue(board: Board) -> str:
    """Вернуть подсказку вида «слово число», перебирая способы по порядку."""
    start = time.monotonic()
    candidates = allowed_words(list(MODEL), board)
    ranked = ranked_groups(candidates, board)
    group = checked_clue(ranked, board, start)
    # Если Qwen забраковала все варианты, исключаем
    # эти слова и из резервных способов подбора.
    banned = {clue.split()[0] for clue, _ in ranked} if group is None else set()
    candidates = [word for word in candidates if word not in banned]
    methods = (
        ("group", lambda: group),
        ("single", lambda: single_clue(candidates, board)),
        ("qwen", lambda: qwen_clue(board, start)),
        ("filler", lambda: filler_clue(candidates, board)),
    )
    for name, method in methods:
        clue = method()
        if clue and clue.split()[0] not in banned:
            print(f"[strategy] {name}: {clue}", flush=True)
            return clue
    raise ValueError("Не удалось подобрать подсказку.")


def build_neighbors() -> dict[str, set[str]]:
    """Соседи — слова из тех же тем. Объединяем варианты е/ё и убираем само слово."""
    neighbors = {}
    for word, counts in MODEL.items():
        key = word.replace("ё", "е")
        neighbors.setdefault(key, set()).update(counts)
        neighbors[key].discard(key)
    return neighbors


NEIGHBORS = build_neighbors()


def indirect_risk(word: str, cards: list[str]) -> float:
    """Смотрим на общих соседей с каждой отдельной карточкой без прямой связи."""
    key = word.lower().replace("ё", "е")
    near = NEIGHBORS.get(key)
    if not near:
        return 0.0
    risk = 0.0
    for card in cards:
        for token in card.lower().replace("ё", "е").split():
            if token in near:
                continue  # Прямые связи уже считает closest_match.
            shared = near.intersection(NEIGHBORS.get(token, ()))
            # Два разных посредника приравниваем к одной прямой связи.
            # Один посредник снижает рейтинг, но не перевешивает прямую связь.
            if len(shared) >= 2:
                return 1.0
            if shared:
                risk = 0.25
    return risk


def danger(word: str, board: Board) -> float:
    """Риск по прямым и косвенным связям. Сильная связь с чёрной исключает слово."""
    assassin = board["assassin"]
    black = max(closest_match(word, assassin), indirect_risk(word, assassin))
    if black >= 1:
        return float("inf")
    others = board["opponents"] + board["neutral"]
    return max(closest_match(word, others), indirect_risk(word, others),
               ASSASSIN_WEIGHT * black)


def group_clue(candidates: list[str], board: Board) -> str | None:
    """Найти слово, которое надёжно указывает на как можно больше своих карточек."""
    ranked = ranked_groups(candidates, board)
    return ranked[0][0] if ranked else None


def ranked_groups(candidates: list[str], board: Board) -> list[tuple[str, list[str]]]:
    """Все подходящие слова от лучшего к худшему: [(«слово число», карточки), ...]."""
    found = []
    for word in candidates:
        if not closest_match(word, board["ours"]):
            continue
        risk = danger(word, board)
        links = {card: closest_match(word, [card]) for card in board["ours"]}
        # Карточка засчитывается, только если связь с ней сильнее любой опасной.
        cards = [card for card, link in links.items() if link > risk]
        if not cards:
            continue
        cards = sorted(cards, key=lambda card: -links[card])[:MAX_COUNT]
        weakest = min(links[card] for card in cards)
        # Сначала больше карточек, потом больший запас над опасностью.
        # При равенстве предпочитаем более узкие темы, не меняя фильтр риска.
        width = widest_topic(word, cards) if len(cards) > 1 else 0
        key = (len(cards), weakest - risk, -risk, -width, word)
        found.append((key, f"{word} {len(cards)}", cards))
    found.sort(reverse=True)
    return [(clue, cards) for _, clue, cards in found]


def checked_clue(ranked: list[tuple[str, list[str]]], board: Board, start: float) -> str | None:
    """Сравнить группы по числу угаданных целей, затем по доле попаданий."""
    if not ranked:
        return None
    if not ollama_ready():
        return ranked[0][0]

    options = ranked[:CHECK_CANDIDATES]
    if len(ranked[0][1]) > 1:
        # Не тратим места групп на одиночные. Проверяем одну запасную
        # только если ни одна проверенная группа не дала попаданий.
        options = [item for item in options if len(item[1]) > 1]
        single = next((item for item in ranked if len(item[1]) == 1), None)
        if single:
            options.append(single)

    rejected = set()
    best_clue = None
    best_key = (0, 0)
    for clue, targets in options:
        size = len(targets)
        if size == 1 and best_clue is not None:
            break
        left = TIME_BUDGET - (time.monotonic() - start)
        if left < 5:
            break
        picks = qwen_guesses(clue, board, left)
        if picks is None:
            break
        # Даже слабая связь важна, если угадывающая модель сама выбрала
        # именно эту чужую или нейтральную карточку.
        wrong = [c for c in picks if c in board["opponents"] or c in board["neutral"]]
        word = clue.split()[0]
        if wrong and (closest_match(word, wrong) or indirect_risk(word, wrong)):
            rejected.add(clue)
            print(f"[check] {clue}: риск ошибки", flush=True)
            continue
        score = guess_score(picks, board, targets)
        print(f"[check] {clue}: {score}/{size}", flush=True)
        if score < 0:
            rejected.add(clue)
            continue
        # 1/2 лучше 0/2, а 2/2 лучше 2/3. При равенстве сохраняем
        # порядок словаря, в котором уже учтена опасность.
        key = (score, score / size)
        if key > best_key:
            best_clue, best_key = clue, key
        # Список идёт от больших групп к меньшим. Полное попадание
        # уже нельзя улучшить следующими вариантами.
        if score == size:
            break

    if best_clue is not None:
        return best_clue
    # Нет полезного ответа модели — оставляем выбор словаря без чёрной.
    return next((clue for clue, _ in ranked if clue not in rejected), None)


def qwen_guesses(clue: str, board: Board, seconds: float) -> list[str] | None:
    """Спросить Qwen как угадывающего игрока: какие карточки подходят к подсказке?"""
    word, number = clue.split()
    closed = board["ours"] + board["opponents"] + board["neutral"] + board["assassin"]
    # Порядок перемешан, чтобы цвета нельзя было угадать по месту в списке,
    # но одинаково для одного и того же поля, чтобы результат повторялся.
    closed = sorted(closed)
    random.Random(clue).shuffle(closed)
    listing = "\n".join(f"{i}. {card}" for i, card in enumerate(closed, 1))
    answer = ask_with_timeout(
        f"Игра Codenames. Карточки на столе:\n{listing}\n"
        f"Капитан дал подсказку «{word}» и число {number}: к подсказке относятся "
        f"{number} из этих карточек. Какие? Начни с самой подходящей. "
        f"Ответь только номерами через запятую.",
        seconds,
    )
    if answer is None:
        return None
    # Обычно модель отвечает номерами, но маленькая иногда пишет сами слова — берём и то,
    # и другое в том порядке, в каком оно стоит в ответе.
    found = []
    for match in re.finditer(r"(?<!\w)[0-9]{1,2}(?!\w)", answer):
        index = int(match.group()) - 1
        if 0 <= index < len(closed):
            found.append((match.start(), closed[index]))
    lowered = answer.lower().replace("ё", "е")
    for card in closed:
        name = re.escape(card.lower().replace("ё", "е"))
        match = re.search(r"(?<![\w-])" + name + r"(?![\w-])", lowered)
        if match:
            found.append((match.start(), card))
    picks = []
    for _, card in sorted(found):
        if card not in picks:
            picks.append(card)
    return picks[:int(number)]


def guess_score(picks: list[str], board: Board, targets: list[str] | None = None) -> int:
    """В игре считаем только задуманные цели, в старом отчёте — все свои."""
    if any(card in board["assassin"] for card in picks):
        return -10
    remaining = set(board["ours"] if targets is None else targets)
    score = 0
    for card in picks:
        if card not in board["ours"]:
            break
        if card in remaining:
            remaining.remove(card)
            score += 1
    return score


def single_clue(candidates: list[str], board: Board) -> str | None:
    """Стартовая логика: лучшее слово для одной карточки, но без риска с чёрной."""
    best_word, best_score = None, None
    for word in candidates:
        own = closest_match(word, board["ours"])
        if not own:
            continue
        score = own - danger(word, board)
        if score <= 0:
            continue
        if best_score is None or (score, word) > (best_score, best_word):
            best_word, best_score = word, score
    return f"{best_word} 1" if best_word else None


def ollama_ready() -> bool:
    """Проверить за 1 секунду, что Ollama запущена и модель уже скачана."""
    try:
        with urlopen("http://127.0.0.1:11434/api/tags", timeout=1) as response:
            models = json.load(response).get("models", [])
        # Название модели берём из support/llm.py, чтобы менять его в одном месте.
        import support.llm

        return any(model.get("name") == support.llm.MODEL for model in models)
    except Exception:
        return False


def ask_with_timeout(question: str, seconds: float) -> str | None:
    """Спросить Qwen, но не ждать дольше seconds. При любой ошибке вернуть None."""
    from support.llm import ask

    result: list[str] = []

    def run() -> None:
        try:
            result.append(ask(question))
        except Exception as error:
            print(f"[strategy] Qwen error: {error}", flush=True)

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    thread.join(seconds)
    return result[0] if result else None


def qwen_clue(board: Board, start: float) -> str | None:
    """Попросить у Qwen ассоциацию к своей карточке и проверить её правилами."""
    if not ollama_ready():
        return None
    # Сначала спрашиваем про карточки, которых нет в нашем словаре: там Qwen нужнее всего.
    unknown_first = sorted(board["ours"], key=lambda c: c in MODEL or c.replace("ё", "е") in MODEL)
    for card in unknown_first[:MAX_QWEN_CALLS]:
        left = TIME_BUDGET - (time.monotonic() - start)
        if left < 5:
            break
        answer = ask_with_timeout(
            f"Назови одно русское существительное, которое ассоциируется со словом "
            f"«{card}». Ответь только одним словом.",
            left,
        )
        words = [w.lower() for w in re.findall(r"[А-Яа-яЁё]+", answer or "")]
        for answer_word in [w for w in words if w not in QWEN_FILLER][:3]:
            word = qwen_noun(answer_word, board)
            if word is None:
                continue
            clue = f"{word} 1"
            try:
                validate_clue(clue, board)
            except ValueError:
                continue
            # Если словарь знает это слово, оно не должно вести к опасной карточке.
            if danger(word, board) == 0:
                return clue
    return None


def qwen_noun(word: str, board: Board) -> str | None:
    """Дополнительная проверка только для ответов Qwen, которая строже общих правил.

    Берём только существительное и ставим его в начальную форму («росы» → «роса»).
    Отбрасываем слово, если его первые 4 буквы совпадают с началом слова на карточке:
    так ловим похожие слова, которых нет в families.txt («картошка» при «картофель»).
    """
    nouns = [entry for entry in dictionary_entries(word) if "NOUN" in entry.tag]
    if not nouns:
        return None
    word = nouns[0].normal_form
    start = word.replace("ё", "е")[:4]
    for card in board["all"]:
        if any(w.replace("ё", "е")[:4] == start for w in russian_words(card)):
            return None
    return word


def filler_clue(candidates: list[str], board: Board) -> str | None:
    """Последний шанс: допустимое слово с наименьшей связью с опасными карточками."""
    if not candidates:
        return None
    risk, _, word = min((danger(w, board), -closest_match(w, board["ours"]), w)
                        for w in candidates)
    return f"{word} 1" if risk < 1 else None
