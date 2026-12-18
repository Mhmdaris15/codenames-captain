"""Подключение к языковой модели Qwen через локальное приложение Ollama.

Для работы с моделью установите Ollama с https://ollama.com/download и откройте приложение.
В стратегии функцию можно импортировать через `from support.llm import ask`.
Обычный вызов ask(question) возвращает готовый текст. Интернет нужен для загрузки модели.
"""

import json
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

# С 19.12 разрешены и модели 4B/9B (Qwen3.5). 4B на этом ноутбуке отвечает за 1–2 секунды
# с OLLAMA_IGPU_ENABLE=1; 9B не проверяли. Чтобы вернуться к старой: "qwen2.5:1.5b".
MODEL = "qwen3.5:4b"
# Модели Qwen3.5 сначала «думают вслух», и это съедает минуту на ход. think=False отключает
# это (старая qwen2.5 параметр просто игнорирует). num_predict ограничивает длину ответа:
# нам нужны одно слово или несколько номеров карточек. keep_alive держит модель в памяти
# час: первая загрузка занимает ~30 секунд, и её не нужно повторять каждый ход.
ANSWER_OPTIONS = {"think": False, "keep_alive": "1h", "options": {"num_predict": 40, "temperature": 0}}


def _request(endpoint: str, **payload: object) -> dict[str, object]:
    """Отправить запрос приложению Ollama на этом компьютере и прочитать ответ целиком."""
    request = Request(
        f"http://127.0.0.1:11434/api/{endpoint}",
        data=json.dumps({"model": MODEL, "stream": False, **payload}).encode(),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urlopen(request, timeout=1800) as response:
            result = json.load(response)
            if not isinstance(result, dict):
                raise RuntimeError("Ollama вернула неожиданный формат ответа.")
            return result
    except HTTPError as error:
        if endpoint == "generate" and error.code == 404:
            raise FileNotFoundError(MODEL) from error
        details = error.read().decode(errors="replace")
        raise RuntimeError(f"Ollama: {details or error.reason}") from error
    except URLError as error:
        raise RuntimeError(
            "Откройте приложение Ollama и снова нажмите «Предложить шифр»."
        ) from error


def ask(question: str) -> str:
    """Принять вопрос строкой, дождаться ответа Qwen и вернуть его тоже строкой.

    При первом обращении Ollama загрузит модель, если её ещё нет на ноутбуке.
    Последующие вопросы обрабатываются локально с уже скачанной моделью.
    """
    try:
        result = _request("generate", prompt=question, **ANSWER_OPTIONS)
    except FileNotFoundError:
        print("Скачиваю модель. Это нужно только в первый раз.", flush=True)
        _request("pull")
        result = _request("generate", prompt=question, **ANSWER_OPTIONS)
    text = result.get("response")
    if not isinstance(text, str):
        raise RuntimeError("В ответе Ollama нет текста.")
    return text.strip()
