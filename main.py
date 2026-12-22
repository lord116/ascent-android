import json
import threading
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
import flet as ft
from ai_service import ask_coach

SAVE_PATH = Path.home() / "ascent_android_state.json"

@dataclass
class Task:
    id: int
    title: str
    done: bool = False
    time: str = ""
    day: str = "today"
    tag: str = "Личное"
    priority: str = "medium"

@dataclass
class Step:
    title: str
    done: bool = False

@dataclass
class Goal:
    id: int
    title: str
    deadline: str
    image: str = "peak_dawn.jpg"
    steps: list[Step] = field(default_factory=list)

    @property
    def progress(self) -> int:
        return round(100 * sum(s.done for s in self.steps) / len(self.steps)) if self.steps else 0

@dataclass
class Habit:
    id: int
    title: str
    icon: str = "flame"
    streak: int = 0
    done: bool = False

@dataclass
class Note:
    id: int
    title: str
    body: str
    created: date
    tag: str
    icon: str = "lightbulb"

@dataclass
class ChatMessage:
    role: str
    text: str
    time: str

class AppState:
    def __init__(self):
        self.tasks: list[Task] = []
        self.goals: list[Goal] = []
        self.habits: list[Habit] = []
        self.notes: list[Note] = []
        self.chat: list[ChatMessage] = []
        self.active_days: set[str] = set()
        self._next_id = 100
        self.load()

    def save(self):
        try:
            data = {
                "next_id": self._next_id,
                "active_days": sorted(self.active_days),
                "tasks": [t.__dict__ for t in self.tasks],
                "goals": [{"id": g.id, "title": g.title, "deadline": g.deadline, "steps": [s.__dict__ for s in g.steps]} for g in self.goals],
                "habits": [h.__dict__ for h in self.habits],
                "notes": [{"id": n.id, "title": n.title, "body": n.body, "created": n.created.isoformat(), "tag": n.tag} for n in self.notes],
                "chat": [m.__dict__ for m in self.chat[-40:]],
            }
            SAVE_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:
            pass

    def load(self):
        welcome = [ChatMessage("coach", "Привет! Я твой AI Coach. Напиши, какие задачи или цели хочешь поставить на старт.", datetime.now().strftime("%H:%M"))]
        if not SAVE_PATH.exists():
            self.chat = welcome
            return
        try:
            d = json.loads(SAVE_PATH.read_text(encoding="utf-8"))
            self._next_id = d.get("next_id", 100)
            self.active_days = set(d.get("active_days", []))
            self.tasks = [Task(**x) for x in d.get("tasks", [])]
            self.goals = [Goal(x["id"], x["title"], x["deadline"], "peak_dawn.jpg", [Step(**s) for s in x.get("steps", [])]) for x in d.get("goals", [])]
            self.habits = [Habit(**x) for x in d.get("habits", [])]
            self.notes = [Note(x["id"], x["title"], x["body"], date.fromisoformat(x["created"]), x["tag"]) for x in d.get("notes", [])]
            self.chat = [ChatMessage(**x) for x in d.get("chat", [])] or welcome
        except Exception:
            self.chat = welcome

    def metrics(self) -> dict[str, int]:
        tp = round(100 * sum(t.done for t in self.tasks) / len(self.tasks)) if self.tasks else 0
        hp = round(100 * sum(h.done for h in self.habits) / len(self.habits)) if self.habits else 0
        gp = round(sum(g.progress for g in self.goals) / len(self.goals)) if self.goals else 0
        dp = min(100, len(self.active_days) * 14)
        vals = [x for x in (tp, hp, gp, dp) if x > 0]
        return {"overall": round(sum(vals) / len(vals)) if vals else 0, "disc": dp, "prod": tp, "hab": hp, "goal": gp}
def main(page: ft.Page):
    page.title = "ASCENT"
    page.theme_mode = ft.ThemeMode.DARK
    page.bgcolor = "#0E1310"
    page.padding = 0
    page.window_width = 410
    page.window_height = 820
    st = AppState()
    MINT = "#6FD19A"
    CARD = "#161D19"
    tab_idx = 0
    body = ft.Column(expand=True, scroll=ft.ScrollMode.AUTO, spacing=12)

    def render():
        body.controls.clear()
        m = st.metrics()
        if tab_idx == 0:
            body.controls.append(ft.Container(padding=20, border_radius=18, bgcolor=CARD, content=ft.Column([
                ft.Text("ASCENT · ТВОЙ ПУТЬ К ВЕРШИНЕ", size=11, color=MINT, weight=ft.FontWeight.BOLD),
                ft.Text("Превзойди себя.", size=24, weight=ft.FontWeight.BOLD),
                ft.Text("Каждый день — шаг ближе к своей цели.", size=13, color="#9EB0A4"),
            ], spacing=6)))
            tt = [t for t in st.tasks if t.day == "today"]
            body.controls.append(ft.Row([
                ft.Container(expand=True, padding=14, border_radius=14, bgcolor=CARD, content=ft.Column([ft.Text(f"{sum(t.done for t in tt)}/{len(tt)}", size=20, weight=ft.FontWeight.BOLD), ft.Text("Задачи сегодня", size=12, color="#9EB0A4")])),
                ft.Container(expand=True, padding=14, border_radius=14, bgcolor=CARD, content=ft.Column([ft.Text(f"{m['overall']}%", size=20, weight=ft.FontWeight.BOLD, color=MINT), ft.Text("Общий прогресс", size=12, color="#9EB0A4")])),
            ], spacing=10))
            body.controls.append(ft.Row([ft.Text("Мои цели", size=17, weight=ft.FontWeight.BOLD, expand=True), ft.TextButton("+ Цель", on_click=open_goal_dialog)]))
            if not st.goals:
                body.controls.append(ft.Container(padding=14, border_radius=14, bgcolor=CARD, content=ft.Text("Целей пока нет. Нажмите «+ Цель».", size=13, color="#9EB0A4")))
            for g in st.goals:
                sb = [ft.Checkbox(label=s.title, value=s.done, active_color=MINT, on_change=lambda e, step=s: (setattr(step, "done", e.control.value), st.active_days.add(date.today().isoformat()), st.save(), render())) for s in g.steps]
                body.controls.append(ft.Container(padding=14, border_radius=14, bgcolor=CARD, content=ft.Column([
                    ft.Row([ft.Text(g.title, weight=ft.FontWeight.BOLD, expand=True), ft.Text(f"{g.progress}%", color=MINT)]),
                    ft.ProgressBar(value=g.progress / 100, color=MINT, bgcolor="#25302A"), *sb
                ], spacing=6)))
            body.controls.append(ft.Row([ft.Text("Привычки", size=17, weight=ft.FontWeight.BOLD, expand=True), ft.TextButton("+ Привычка", on_click=open_habit_dialog)]))
            if not st.habits:
                body.controls.append(ft.Container(padding=14, border_radius=14, bgcolor=CARD, content=ft.Text("Привычек пока нет. Нажмите «+ Привычка».", size=13, color="#9EB0A4")))
            for h in st.habits:
                body.controls.append(ft.Container(padding=10, border_radius=14, bgcolor=CARD, content=ft.Checkbox(
                    label=f"{h.title} (серия: {h.streak} дн.)", value=h.done, active_color=MINT,
                    on_change=lambda e, hb=h: (setattr(hb, "done", e.control.value), setattr(hb, "streak", max(0, hb.streak + (1 if e.control.value else -1))), st.active_days.add(date.today().isoformat()), st.save(), render())
                )))
        elif tab_idx == 1:
            body.controls.append(ft.Row([ft.Text("Задачи", size=22, weight=ft.FontWeight.BOLD, expand=True), ft.Button("+ Задача", bgcolor=MINT, color="#0E1310", on_click=open_task_dialog)]))
            if not st.tasks:
                body.controls.append(ft.Container(padding=16, border_radius=14, bgcolor=CARD, content=ft.Text("Список задач пуст. Добавьте первую задачу.", color="#9EB0A4")))
            for t in st.tasks:
                body.controls.append(ft.Container(padding=10, border_radius=14, bgcolor=CARD, content=ft.Row([
                    ft.Checkbox(label=t.title, value=t.done, active_color=MINT, expand=True, on_change=lambda e, tk=t: (setattr(tk, "done", e.control.value), st.active_days.add(date.today().isoformat()), st.save(), render())),
                    ft.IconButton(ft.Icons.DELETE_OUTLINE, icon_color="#9EB0A4", on_click=lambda e, tid=t.id: (setattr(st, "tasks", [x for x in st.tasks if x.id != tid]), st.save(), render()))
                ])))
        elif tab_idx == 2:
            body.controls.append(ft.Text("Аналитика", size=22, weight=ft.FontWeight.BOLD))
            body.controls.append(ft.Container(padding=18, border_radius=16, bgcolor=CARD, content=ft.Column([
                ft.Text(f"Общий индекс прогресса: {m['overall']}%", size=18, weight=ft.FontWeight.BOLD, color=MINT),
                ft.ProgressBar(value=m["overall"] / 100, color=MINT, bgcolor="#25302A"),
                ft.Text(f"Дисциплина: {m['disc']}% · Продуктивность: {m['prod']}%", size=13, color="#9EB0A4"),
                ft.Text(f"Привычки: {m['hab']}% · Цели: {m['goal']}%", size=13, color="#9EB0A4"),
            ], spacing=10)))
        elif tab_idx == 3:
            body.controls.append(ft.Row([ft.Text("Мои заметки", size=22, weight=ft.FontWeight.BOLD, expand=True), ft.Button("+ Заметка", bgcolor=MINT, color="#0E1310", on_click=open_note_dialog)]))
            if not st.notes:
                body.controls.append(ft.Container(padding=16, border_radius=14, bgcolor=CARD, content=ft.Text("Заметок пока нет.", color="#9EB0A4")))
            for n in st.notes:
                body.controls.append(ft.Container(padding=14, border_radius=14, bgcolor=CARD, content=ft.Column([
                    ft.Row([ft.Text(n.title, weight=ft.FontWeight.BOLD, expand=True), ft.IconButton(ft.Icons.DELETE_OUTLINE, icon_color="#9EB0A4", on_click=lambda e, nid=n.id: (setattr(st, "notes", [x for x in st.notes if x.id != nid]), st.save(), render()))]),
                    ft.Text(n.body, size=13, color="#C6D4CA"),
                ], spacing=4)))
        elif tab_idx == 4:
            body.controls.append(ft.Text("AI Coach", size=22, weight=ft.FontWeight.BOLD))
            for msg in st.chat:
                is_u = msg.role == "user"
                body.controls.append(ft.Row([ft.Container(padding=12, border_radius=14, bgcolor="#223329" if is_u else CARD, width=300, content=ft.Column([ft.Text(msg.text, size=13), ft.Text(msg.time, size=10, color="#8A9C90")], spacing=4))], alignment=ft.MainAxisAlignment.END if is_u else ft.MainAxisAlignment.START))
            inp = ft.TextField(hint_text="Напишите AI Coach...", expand=True, border_radius=12, bgcolor=CARD)
            def send(_):
                txt = (inp.value or "").strip()
                if not txt: return
                st.chat.append(ChatMessage("user", txt, datetime.now().strftime("%H:%M")))
                st.save(); render()
                def worker():
                    ans = ask_coach(st, st.chat)
                    st.chat.append(ChatMessage("coach", ans, datetime.now().strftime("%H:%M")))
                    st.save(); render()
                threading.Thread(target=worker, daemon=True).start()
            body.controls.append(ft.Row([inp, ft.IconButton(ft.Icons.SEND, icon_color=MINT, on_click=send)]))
        page.update()

    def show_dlg(title: str, controls: list, on_save):
        dlg = ft.AlertDialog(title=ft.Text(title), content=ft.Column(controls, tight=True, spacing=10), actions=[
            ft.TextButton("Отмена", on_click=lambda _: page.pop_dialog()),
            ft.Button("Сохранить", bgcolor=MINT, color="#0E1310", on_click=lambda _: (on_save(), page.pop_dialog(), st.save(), render()))
        ])
        page.show_dialog(dlg)

    def open_task_dialog(_):
        tf = ft.TextField(label="Название задачи")
        show_dlg("Новая задача", [tf], lambda: st.tasks.append(Task(len(st.tasks)+1, tf.value.strip())) if tf.value.strip() else None)

    def open_goal_dialog(_):
        tf = ft.TextField(label="Название цели"); sf = ft.TextField(label="Шаги (каждый с новой строки)", multiline=True, min_lines=3)
        show_dlg("Новая цель", [tf, sf], lambda: st.goals.append(Goal(len(st.goals)+1, tf.value.strip(), "31.12.2026", "peak_dawn.jpg", [Step(x.strip()) for x in (sf.value or "Первый шаг").splitlines() if x.strip()])) if tf.value.strip() else None)

    def open_habit_dialog(_):
        tf = ft.TextField(label="Название привычки")
        show_dlg("Новая привычка", [tf], lambda: st.habits.append(Habit(len(st.habits)+1, tf.value.strip())) if tf.value.strip() else None)

    def open_note_dialog(_):
        tf = ft.TextField(label="Заголовок"); bf = ft.TextField(label="Текст заметки", multiline=True, min_lines=3)
        show_dlg("Новая заметка", [tf, bf], lambda: st.notes.insert(0, Note(len(st.notes)+1, tf.value.strip(), bf.value.strip(), date.today(), "Личное")) if tf.value.strip() else None)

    def on_nav(e):
        nonlocal tab_idx
        tab_idx = e.control.selected_index
        render()

    page.navigation_bar = ft.NavigationBar(bgcolor="#121814", indicator_color="#23382C", on_change=on_nav, destinations=[
        ft.NavigationBarDestination(icon=ft.Icons.HOME_OUTLINED, selected_icon=ft.Icons.HOME, label="Главная"),
        ft.NavigationBarDestination(icon=ft.Icons.CHECK_CIRCLE_OUTLINE, selected_icon=ft.Icons.CHECK_CIRCLE, label="Задачи"),
        ft.NavigationBarDestination(icon=ft.Icons.BAR_CHART, label="Аналитика"),
        ft.NavigationBarDestination(icon=ft.Icons.NOTE_ALT_OUTLINED, selected_icon=ft.Icons.NOTE_ALT, label="Заметки"),
        ft.NavigationBarDestination(icon=ft.Icons.AUTO_AWESOME, label="Coach"),
    ])
    page.add(ft.Container(padding=16, expand=True, content=body))
    render()

ft.run(main)