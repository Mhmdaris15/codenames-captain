"""Проверка локальной модели до турнира на неигровом примере.

Идея и вопрос — Катя (ветка feature/captain-improvements). Её версия брала функцию из
student/judge.py, которого нет в репозитории, поэтому здесь используются наши функции
из student/strategy.py и название модели из support/llm.py.

Запуск: python check_ollama.py
"""
import re
from time import monotonic

import support.llm
from student.strategy import ask_with_timeout, ollama_ready

QUESTION = (
    "Игра в ассоциации. Подсказка: планета. "
    "Выбери одно наиболее связанное по смыслу слово из списка. "
    "Ответь только его номером.\n1. Сатурн\n2. Вилка\n3. Диван\nНомер:"
)

if __name__ == "__main__":
    if not ollama_ready():
        print(f"Ollama не запущена или модели {support.llm.MODEL} нет. "
              f"Откройте Ollama и выполните: ollama pull {support.llm.MODEL}")
        raise SystemExit(1)
    start = monotonic()
    # 60 секунд: первая загрузка модели в память занимает до минуты.
    reply = ask_with_timeout(QUESTION, 60)
    seconds = monotonic() - start
    if reply is None:
        print("Модель не ответила за 60 секунд. Запустите проверку ещё раз: модель уже грузится.")
        raise SystemExit(1)
    number = re.search(r"\d", reply)
    if number and number.group() == "1" or "сатурн" in reply.lower():
        print(f"{support.llm.MODEL} выбрала Сатурн за {seconds:.1f} с. Всё готово к игре.")
    else:
        print(f"Соединение работает, но на контрольном вопросе модель ошиблась: {reply!r}")
