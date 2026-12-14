"""Verify the bundled reference through the same resolver used by the overlay."""
import sys
from pathlib import Path
from unittest.mock import patch

package = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(package / "app"))
from assistant import BRIEFING, Index
from ai_answers import Answers

index = Index(package / "app/base")
resolver = Answers(index, BRIEFING)
with patch("ai_answers.ollama_request", side_effect=AssertionError("unexpected AI request")):
    for phrase in ("преамбола", "что такое преамбула", "Объясни простыми словами термин преамбула"):
        row, = resolver.resolve(phrase, online=True)
        assert row["kind"] == "answer" and "преамбул" in row["source"].lower(), (phrase, row)
        assert "https://" in row["article_url"] and "forum.russia.online" not in row["article_url"]
    for phrase, target in (
        ("Кто кому подчиняется по ПГО?", "ПГО"),
        ("Кому подчиняется Следственный комитет?", "ПГО"),
        ("Кому подчиняются сотрудники МВД?", "ПГО"),
        ("Что предлагает ваша партия?", "ПНС"),
        ("Каковы цели ПНС?", "ПНС"),
        ("О чём преамбула нашей партии?", "ПНС"),
        ("Кто кандидат в премьеры от нашей партии?", "ПНС"),
        ("Пункт 1.1 правил криминальных организаций", "Правила криминальных организаций"),
    ):
        row, = resolver.resolve(phrase, online=False)
        assert target in row.get("source", "") and "forum.russia.online" in row["article_url"], (phrase, row)
    import app_update
    if tuple(map(int, app_update.VERSION.split("."))) >= (1, 2, 1):
        for phrase, target in (
            ("Кто лидер партии?", "Евгений Клубничкин"),
            ("Кто основал вашу партию?", "Анатолий Чайка"),
            ("Какие полномочия у премьер-министра?", "министров"),
        ):
            row, = resolver.resolve(phrase, online=True)
            assert target in row["answer"] and row["article_url"], (phrase, row)
    if tuple(map(int, app_update.VERSION.split("."))) >= (1, 2, 2):
        topics = index.forum_rules.topics
        assert len({topic["id"] for topic in topics}) == 22
        posts = [post for topic in topics for post in topic["posts"]]
        assert len({post["url"] for post in posts}) == 33
        assert sum(post["kind"] == "history" for post in posts) == 11
        catalog = (package / "app/base/knowledge.html").read_text(encoding="utf-8")
        assert all(post["url"] in catalog and post["lines"] for post in posts)
        for phrase, target, fragment in (
            ("Что изменилось в ПГО?", "200 000", "#post-160991"),
            ("Какой лимит взятки по ПГО?", "200.000", "#post-11"),
            ("Сколько человек на аирдропе?", "70 человек", "#post-159568"),
            ("А на Тверском?", "100 человек", "#post-17377"),
            ("Пункт 2.1 правил выборов на Арбатском", "18 лет", "#post-97166"),
            ("Какой график нападения на армию на Кутузовском?", "16:00", "#post-17668"),
        ):
            row, = resolver.resolve(phrase, online=True)
            assert target in row["answer"] and fragment in row["article_url"], (phrase, row)
        print("All 22 forum topics, 33 posts, jurisdiction, history and offline catalog: OK")
    pair = resolver.resolve("Дай определения: преамбула и юрисдикция", online=False)
    assert len(pair) == 2 and all(r["kind"] == "answer" for r in pair), pair
print("Offline lookup, glossary, double question, party, chain of command and project rule: OK")

if sys.platform == "win32":
    import struct
    import subprocess
    import wave
    with wave.open(str(Path(__file__).parent / "fixtures/preamble.wav")) as audio:
        pcm = audio.readframes(audio.getnframes())
    reply = subprocess.run(
        [str(package / "whisper/rp-whisper.exe"), "models/ggml-small-q5_1.bin"],
        cwd=package, input=struct.pack("<I", len(pcm)) + pcm, capture_output=True, check=True, timeout=40,
    )
    phrase = reply.stdout.decode("utf-8").strip()
    print("Glossary audio recognized:", phrase, flush=True)
    row, = resolver.resolve(phrase, online=False)
    assert row["kind"] == "answer" and "Преамбула" in row["source"], (phrase, row)
