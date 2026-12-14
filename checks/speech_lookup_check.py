"""Regression cases for questions submitted by voice, using the shipped database."""
from pathlib import Path
import sys
from unittest.mock import patch
from queue import Queue

package = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(package / "app"))
from assistant import BRIEFING, Index
from ai_answers import Answers, LiveAnswers

idx = Index(package / "app/base")
grade = Answers(idx, BRIEFING)
expected = idx.speech_lookup.find("какой лимит взятки по пго")
assert expected is not None and idx.speech_lookup.find("какой лимит взядтки по пго") == expected
assert idx.speech_lookup.find("какой лимит не взятки по пго") is None
assert idx.speech_lookup.find("какой лимит 4000 взятки по пго") is None
cases = [
    ("Я сейчас вижу сотрудников эф эс о. А чем они вообще занимаются?", ["ПГО · п. 12.1"]),
    ("Чем э-эф-эс-бэ занимается?", ["ПГО · п. 4.2"]),
    ("А что входит в обязанности фээсошников?", ["ПГО · п. 12.1"]),
    ("Так, следующий вопрос. Каковы обязанности сотрудников эф эс бэ?", ["ПГО · п. 4.2"]),
    ("Кому подчиняются сотрудники фэс о?", ["ПГО · п. 12.1"]),
    ("Подскажите, кому подчиняются сотрудники эм вэ дэ?", ["ПГО · п. 5.1"]),
    ("Мне интересно, чем занимается министерство внутренних дел и кому оно подчиняется?", ["ПГО · п. 5.2", "ПГО · п. 5.1"]),
    ("За что вообще губер может получить выговор?", ["Правила лидеров фракций · п. 1.8"]),
    ("Какой лимит взятки по пэ гэ о?", ["ПГО · п. 1.1.1"]),
    ("Какие недостатки действующего законодательства Росси онлайн вы обнаружили и какие конкретные поправки?", ["ПНС · предложения команды · Какие вопросы требуют изменений", "ПНС · предложения команды · Законодательные инициативы"]),
]
with patch("ai_answers.ollama_request", side_effect=AssertionError("verified lookup reached AI")):
    for phrase, target in cases:
        rows = grade.resolve(phrase, online=True)
        assert [r.get("source") for r in rows] == target, (phrase, rows)
        assert all(r["article_url"] for r in rows)
    events = Queue()
    live = LiveAnswers(idx, BRIEFING, True, lambda kind, **data: events.put((kind,data)))
    try:
        phrase, target = cases[6]
        live.submit(phrase)
        kind, data = events.get(timeout=3)
        assert kind == "answer" and "п. 5.2" in data["source"] and any("5.1" in link["title"] for link in data["related"])
        assert "full_answer" in data and "1." in data["full_answer"] and "2." in data["full_answer"]
        for chatter in ("Мы вчера возле офисов были", "Вижу сотрудников ФСО", "Взял фасоль на ферме"):
            before = live.turn
            live.submit(chatter)
            assert live.turn == before, chatter
    finally:
        live.close()
print("Speech variants, two-part question, detailed evidence and chatter checks passed.")
