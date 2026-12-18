"""Проверка локальной модели до турнира на неигровом примере."""
from time import monotonic
from student.judge import request_number


if __name__ == "__main__":
    start = monotonic()
    try:
        reply = request_number(
            "Игра в ассоциации. Подсказка: планета. "
            "Выбери одно наиболее связанное по смыслу слово из списка. "
            "Ответь только его номером.\n1. Сатурн\n2. Вилка\n3. Диван\nНомер:", 35)
    except Exception as error:
        print("Проверьте запуск Ollama и установку модели.", error)
        raise SystemExit(1)
    if reply == "1":
        print(f"Qwen выбрала Сатурн за {monotonic() - start:.1f} с.")
    elif reply:
        print("Соединение работает. На контрольном вопросе модель ошиблась.", repr(reply))
    else:
        print("Нет ответа. Откройте Ollama и выполните ollama pull qwen2.5:1.5b")
        raise SystemExit(1)
