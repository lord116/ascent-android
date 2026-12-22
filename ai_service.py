import json
import os
import urllib.request
import urllib.error

API_KEY = "ollama"
API_URL = "http://localhost:11434/v1/chat/completions"
MODEL = "qwen2.5:3b"


def build_system_prompt(state) -> str:
    tasks_txt = "\n".join(
        f"- [{'x' if t.done else ' '}] {t.title} (день: {t.day}, приоритет: {t.priority}, тег: {t.tag})"
        for t in state.tasks
    ) or "нет задач"

    goals_txt = "\n".join(
        f"- {g.title} (выполнено шагов: {sum(1 for s in g.steps if s.done)}/{len(g.steps)})"
        for g in state.goals
    ) or "нет целей"

    habits_txt = "\n".join(
        f"- {h.title} ({'выполнено сегодня' if h.done else 'не выполнено'}, серия: {h.streak} дн.)"
        for h in state.habits
    ) or "нет привычек"

    notes_txt = "\n".join(
        f"- {n.title}: {n.body[:120]}"
        for n in state.notes[:5]
    ) or "нет заметок"

    return (
        "Ты — AI Coach внутри трекера продуктивности Ascent. "
        "Отвечай кратко, поддерживающе и по делу на русском языке (2–4 предложения, без лишней воды и без markdown-разметки звёздочками).\n\n"
        f"Текущие данные пользователя:\n"
        f"ЗАДАЧИ:\n{tasks_txt}\n\n"
        f"ЦЕЛИ:\n{goals_txt}\n\n"
        f"ПРИВЫЧКИ:\n{habits_txt}\n\n"
        f"ПОСЛЕДНИЕ ЗАМЕТКИ:\n{notes_txt}"
    )


def ask_coach(state, history: list) -> str:
    if not API_KEY or "ВСТАВЬТЕ_СЮДА" in API_KEY:
        return "Добавьте бесплатный ключ OpenRouter в файл ai_service.py (строка API_KEY), чтобы я мог отвечать."

    messages = [{"role": "system", "content": build_system_prompt(state)}]
    for m in history[-10:]:
        role = "user" if m.role == "user" else "assistant"
        messages.append({"role": role, "content": m.text})

    payload = json.dumps({
        "model": MODEL,
        "messages": messages,
        "temperature": 0.7,
        "max_tokens": 450,
    }).encode("utf-8")

    req = urllib.request.Request(
        API_URL,
        data=payload,
        headers={
            "Authorization": f"Bearer {API_KEY}",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://ascent.local",
            "X-Title": "Ascent UI",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=25) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return data["choices"][0]["message"]["content"].strip()
    except urllib.error.HTTPError as e:
        return f"Ошибка API ({e.code}). Проверьте ключ OpenRouter или попробуйте через минуту."
    except Exception as e:
        return f"Не удалось связаться с нейросетью: {e}"
