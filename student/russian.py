"""Русский словарь pymorphy3 разбирает написание слов, а families.txt связывает однокоренные слова."""

import re
import unicodedata
from pathlib import Path

from pymorphy3 import MorphAnalyzer
from pymorphy3.analyzer import Parse

morph = MorphAnalyzer()

# В families.txt одна строка объединяет родственные слова. Первое слово
# служит именем группы. Зная любое слово из строки, можно найти всю группу.
FAMILY: dict[str, str] = {}
families_file = Path(__file__).with_name("data") / "families.txt"
for line in families_file.read_text(encoding="utf-8").splitlines():
    relatives = line.split()
    for relative in relatives:
        FAMILY[relative] = relatives[0]


# extra_families.txt — наш дополнительный список родственных и спорных слов
# («бег побег», «боль болезнь больница»). Он только добавляет запреты: каждая строка
# получает своё имя группы, а прежние группы из families.txt остаются как были.
EXTRA: dict[str, set[str]] = {}
extra_file = Path(__file__).with_name("data") / "extra_families.txt"
if extra_file.exists():
    for number, line in enumerate(extra_file.read_text(encoding="utf-8").splitlines()):
        for relative in line.split():
            EXTRA.setdefault(relative.replace("ё", "е"), set()).add(f"extra:{number}")


def russian_words(text: str) -> list[str]:
    """Убрать знак ударения и выделить русские слова, включая части названий с дефисом."""
    text = unicodedata.normalize("NFC", text).replace("\u0301", "")
    return re.findall(r"[а-яё]+", text.lower())


def dictionary_entries(word: str) -> list[Parse]:
    """Получить известные словарю разборы. Для одного написания их может быть несколько."""
    return [entry for entry in morph.parse(word.lower()) if entry.is_known]


def word_forms(word: str) -> list[str]:
    """Собрать исходное написание, вариант с «е» и начальные формы для поиска в словаре."""
    word = word.lower()
    forms = [word, word.replace("ё", "е")]
    for entry in dictionary_entries(word):
        forms.append(entry.normal_form.replace("ё", "е"))
    return list(dict.fromkeys(forms))


def word_families(word: str) -> set[str]:
    """Найти все группы слова. Слова за пределами словаря родства сравниваются по форме."""
    forms = [form.replace("ё", "е") for form in word_forms(word)]
    families = {FAMILY.get(form, form) for form in forms}
    for form in forms:
        families |= EXTRA.get(form, set())
    return families
