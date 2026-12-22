from __future__ import annotations
import json
import urllib.request

API_URL = "https://pollinations.ai/openai"

SYSTEM_PROMPT = (
    "Ты Ascent AI Coach — персональный наставник по продуктивности, целям и привычкам. "
    "Отвечай на русском языке, коротко (2–5 предложений), по делу, с конкретным следующим шагом. "
    "Используй контекст задач, целей и привычек пользователя."
)

def _build_context(state) -> str:
    tasks = [f"{'[x]' if t.done else '[ ]'} {t.title}" for t in getattr(state, "tasks", [])[:10]]
    goals = [f"{g.title} ({g.progress}%)" for g in getattr(state, "goals", [])[:6]]
    habits = [f"{h.title} (серия {h.streak} дн.)" for h in getattr(state, "habits", [])[:8]]
    return (
        f"Задачи: {', '.join(tasks) or 'пока нет'}\n"
        f"Цели: {', '.join(goals) or 'пока нет'}\n"
        f"Привычки: {', '.join(habits) or 'пока нет'}"
    )

def ask_coach(state, messages: list) -> str:
    payload_msgs = [{"role": "system", "content": SYSTEM_PROMPT + "\n\nКонтекст:\n" + _build_context(state)}]
    for m in messages[-8:]:
        role = "user" if m.role == "user" else "assistant"
        payload_msgs.append({"role": role, "content": m.text})
    body = json.dumps({"model": "openai-fast", "messages": payload_msgs}).encode("utf-8")
    req = urllib.request.Request(
        API_URL,
        data=body,
        headers={"Content-Type": "application/json", "User-Agent": "AscentApp/1.1"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=25) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return data["choices"][0]["message"]["content"].strip()
    except Exception as exc:
        return f"Не удалось получить ответ от сервера ({exc}). Проверьте подключение к интернету."