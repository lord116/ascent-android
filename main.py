import calendar
import json
import threading
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
import flet as ft
from ai_service import ask_coach

SAVE_PATH = Path.home() / "ascent_android_v2.json"
BG, CARD, BORDER, MINT, MUTED = "#0D120F", "#151C18", "#233029", "#6FD19A", "#93A69A"
MONTHS_RU = ["Январь", "Февраль", "Март", "Апрель", "Май", "Июнь", "Июль", "Август", "Сентябрь", "Октябрь", "Ноябрь", "Декабрь"]
SUGGESTIONS = ["Составь план на день", "Как не бросить привычку?", "Разбей цель на шаги", "С чего начать сегодня?"]
TAGS = ["Идеи", "Цели", "Рефлексия", "Личное", "Обучение"]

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
                "goals": [{"id": g.id, "title": g.title, "deadline": g.deadline, "image": g.image, "steps": [s.__dict__ for s in g.steps]} for g in self.goals],
                "habits": [h.__dict__ for h in self.habits],
                "notes": [{"id": n.id, "title": n.title, "body": n.body, "created": n.created.isoformat(), "tag": n.tag} for n in self.notes],
                "chat": [m.__dict__ for m in self.chat[-40:]],
            }
            SAVE_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:
            pass

    def load(self):
        welcome = [ChatMessage("coach", "Привет! Я твой AI Coach. Твой трекер готов к работе — напиши, какие задачи или цели поставим.", datetime.now().strftime("%H:%M"))]
        if not SAVE_PATH.exists():
            self.chat = welcome
            return
        try:
            d = json.loads(SAVE_PATH.read_text(encoding="utf-8"))
            self._next_id = d.get("next_id", 100)
            self.active_days = set(d.get("active_days", []))
            self.tasks = [Task(**x) for x in d.get("tasks", [])]
            self.goals = [Goal(x["id"], x["title"], x["deadline"], x.get("image", "peak_dawn.jpg"), [Step(**s) for s in x.get("steps", [])]) for x in d.get("goals", [])]
            self.habits = [Habit(**x) for x in d.get("habits", [])]
            self.notes = [Note(x["id"], x["title"], x["body"], date.fromisoformat(x["created"]), x["tag"]) for x in d.get("notes", [])]
            self.chat = [ChatMessage(**x) for x in d.get("chat", [])] or welcome
        except Exception:
            self.chat = welcome

    def reset_all(self):
        self.tasks.clear(); self.goals.clear(); self.habits.clear(); self.notes.clear(); self.active_days.clear()
        self.chat = [ChatMessage("coach", "Статистика сброшена. Начнём с чистого листа!", datetime.now().strftime("%H:%M"))]
        self.save()

    def mark_today(self):
        self.active_days.add(date.today().isoformat())

    def streak(self) -> int:
        if not self.active_days: return 0
        s, cur = 0, date.today()
        while cur.isoformat() in self.active_days:
            s += 1; cur = date.fromordinal(cur.toordinal() - 1)
        return s or (1 if date.today().isoformat() in self.active_days else len(self.active_days))

    def metrics(self) -> dict[str, int]:
        tp = round(100 * sum(t.done for t in self.tasks) / len(self.tasks)) if self.tasks else 0
        hp = round(100 * sum(h.done for h in self.habits) / len(self.habits)) if self.habits else 0
        gp = round(sum(g.progress for g in self.goals) / len(self.goals)) if self.goals else 0
        dp = min(100, self.streak() * 14) if self.active_days else 0
        vals = [x for x in (tp, hp, gp, dp) if x > 0]
        return {"overall": round(sum(vals) / len(vals)) if vals else 0, "disc": dp, "prod": tp, "hab": hp, "goal": gp}
def main(page: ft.Page):
    page.title = "ASCENT"
    page.theme_mode = ft.ThemeMode.DARK
    page.bgcolor = BG
    page.padding = 0
    page.window_width = 415
    page.window_height = 840
    st = AppState()
    tab_idx = 0
    task_filter = 0
    an_period = 0
    cal_date = date.today()
    body = ft.Column(expand=True, scroll=ft.ScrollMode.AUTO, spacing=12)

    def card(content, pad=16, img=None):
        return ft.Container(
            padding=pad, border_radius=18, bgcolor=CARD,
            border=ft.Border.all(1, BORDER),
            image=ft.DecorationImage(src=f"images/{img}", fit=ft.BoxFit.COVER, opacity=0.32) if img else None,
            content=content
        )

    def build_calendar():
        nonlocal cal_date
        y, mo = cal_date.year, cal_date.month
        weeks = calendar.monthcalendar(y, mo)
        today = date.today()
        grid = [ft.Row([ft.Container(expand=True, alignment=ft.Alignment(0, 0), content=ft.Text(d, size=11, color=MUTED)) for d in ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"]])]
        for w in weeks:
            cells = []
            for day_num in w:
                if day_num == 0:
                    cells.append(ft.Container(expand=True, height=30))
                else:
                    iso = date(y, mo, day_num).isoformat()
                    is_today = (y == today.year and mo == today.month and day_num == today.day)
                    is_done = iso in st.active_days
                    cells.append(ft.Container(
                        expand=True, height=30, border_radius=15, alignment=ft.Alignment(0, 0),
                        bgcolor=MINT if is_done else ("#23352B" if is_today else None),
                        border=ft.Border.all(1, MINT) if (is_today and not is_done) else None,
                        content=ft.Text(str(day_num), size=12, weight=ft.FontWeight.BOLD if (is_today or is_done) else None, color="#0D120F" if is_done else "#E4EDE7")
                    ))
            grid.append(ft.Row(cells, spacing=2))
        return card(ft.Column([
            ft.Row([
                ft.Icon(ft.Icons.CALENDAR_MONTH, color=MINT, size=20),
                ft.Text(f"{MONTHS_RU[mo - 1]} {y}", size=16, weight=ft.FontWeight.BOLD, expand=True),
                ft.TextButton("Сегодня", on_click=lambda _: set_cal(date.today())),
            ]),
            *grid
        ], spacing=6))

    def set_cal(d: date):
        nonlocal cal_date
        cal_date = d; render()

    def render():
        body.controls.clear()
        m = st.metrics()
        tt = [t for t in st.tasks if t.day == "today"]
        pending = sum(not t.done for t in tt) + sum(not h.done for h in st.habits)

        if tab_idx == 0:
            body.controls.append(ft.Row([
                ft.Icon(ft.Icons.TERRAIN, color=MINT, size=26),
                ft.Text("ASCENT", size=19, weight=ft.FontWeight.BOLD, expand=True),
                ft.IconButton(ft.Icons.AUTO_AWESOME, icon_color=MINT, on_click=lambda _: switch_tab(4)),
                ft.IconButton(ft.Icons.NOTIFICATIONS_OUTLINED, icon_color=MINT if pending else "#E4EDE7", on_click=open_notifs),
                ft.IconButton(ft.Icons.PERSON_OUTLINE, icon_color="#E4EDE7", on_click=open_profile),
            ]))
            body.controls.append(card(ft.Column([
                ft.Text("ТВОЙ ПУТЬ К ВЕРШИНЕ", size=11, color=MINT, weight=ft.FontWeight.BOLD),
                ft.Text("Превзойди себя.", size=24, weight=ft.FontWeight.BOLD),
                ft.Text("Каждый день — шаг ближе к своей цели.", size=13, color="#C7D5CC"),
                ft.Text("DISCIPLINE · FOCUS · SUMMIT", size=10, color="#8FA596"),
            ], spacing=6), pad=20, img="hero.jpg"))
            body.controls.append(ft.Row([
                card(ft.Column([ft.Icon(ft.Icons.CHECK_BOX_OUTLINED, color=MINT, size=20), ft.Text(f"{sum(t.done for t in tt)}/{len(tt)}", size=20, weight=ft.FontWeight.BOLD), ft.Text("Задач на сегодня", size=12, color=MUTED)], spacing=4), pad=14),
                card(ft.Column([ft.Icon(ft.Icons.TRACK_CHANGES, color=MINT, size=20), ft.Text(str(len(st.goals)), size=20, weight=ft.FontWeight.BOLD), ft.Text("Активные цели", size=12, color=MUTED)], spacing=4), pad=14),
            ], spacing=10))
            for r in body.controls[-1].controls: r.expand = True
            body.controls.append(ft.Row([
                card(ft.Column([ft.Icon(ft.Icons.LOCAL_FIRE_DEPARTMENT, color=MINT, size=20), ft.Text(str(st.streak()), size=20, weight=ft.FontWeight.BOLD), ft.Text("Дней дисциплины", size=12, color=MUTED)], spacing=4), pad=14),
                card(ft.Column([ft.Icon(ft.Icons.BAR_CHART, color=MINT, size=20), ft.Text(f"{m['overall']}%", size=20, weight=ft.FontWeight.BOLD, color=MINT), ft.Text("Общий прогресс", size=12, color=MUTED)], spacing=4), pad=14),
            ], spacing=10))
            for r in body.controls[-1].controls: r.expand = True

            body.controls.append(build_calendar())

            goal_items = [ft.Row([ft.Icon(ft.Icons.TRACK_CHANGES, color=MINT, size=18), ft.Text("Мои цели", size=16, weight=ft.FontWeight.BOLD, expand=True), ft.TextButton("+ Цель", on_click=open_goal_dlg)])]
            if not st.goals:
                goal_items.append(ft.Text("Целей пока нет. Нажмите «+ Цель», чтобы задать направление.", size=13, color=MUTED))
            for g in st.goals:
                goal_items.append(ft.Row([
                    ft.Text(g.title, weight=ft.FontWeight.BOLD, expand=True),
                    ft.Text(f"{g.progress}%", color=MINT, weight=ft.FontWeight.BOLD),
                    ft.IconButton(ft.Icons.DELETE_OUTLINE, icon_size=18, icon_color=MUTED, on_click=lambda e, gid=g.id: (setattr(st, "goals", [x for x in st.goals if x.id != gid]), st.save(), render()))
                ]))
                goal_items.append(ft.ProgressBar(value=g.progress / 100, color=MINT, bgcolor="#25302A"))
                for s in g.steps:
                    goal_items.append(ft.Checkbox(label=s.title, value=s.done, active_color=MINT, on_change=lambda e, step=s: (setattr(step, "done", e.control.value), st.mark_today(), st.save(), render())))
            body.controls.append(card(ft.Column(goal_items, spacing=6)))

            t_items = [ft.Row([ft.Icon(ft.Icons.CHECK_BOX_OUTLINED, color=MINT, size=18), ft.Text("Задачи на сегодня", size=16, weight=ft.FontWeight.BOLD, expand=True), ft.TextButton("Все задачи", on_click=lambda _: switch_tab(1))])]
            if not tt:
                t_items.append(ft.Text("На сегодня задач нет. Перейдите в «Задачи», чтобы добавить.", size=13, color=MUTED))
            for t in tt[:5]:
                t_items.append(ft.Checkbox(label=f"{t.title} {('· ' + t.time) if t.time else ''}", value=t.done, active_color=MINT, on_change=lambda e, tk=t: (setattr(tk, "done", e.control.value), st.mark_today(), st.save(), render())))
            body.controls.append(card(ft.Column(t_items, spacing=4)))

            h_items = [ft.Row([ft.Icon(ft.Icons.AUTORENEW, color=MINT, size=18), ft.Text("Привычки", size=16, weight=ft.FontWeight.BOLD, expand=True), ft.TextButton("+ Привычка", on_click=open_habit_dlg)])]
            if not st.habits:
                h_items.append(ft.Text("Привычек пока нет. Нажмите «+ Привычка», чтобы начать серию.", size=13, color=MUTED))
            for h in st.habits:
                h_items.append(ft.Row([
                    ft.Checkbox(label=f"{h.title} ({h.streak} дн.)", value=h.done, active_color=MINT, expand=True, on_change=lambda e, hb=h: (setattr(hb, "done", e.control.value), setattr(hb, "streak", max(0, hb.streak + (1 if e.control.value else -1))), st.mark_today(), st.save(), render())),
                    ft.IconButton(ft.Icons.DELETE_OUTLINE, icon_size=18, icon_color=MUTED, on_click=lambda e, hid=h.id: (setattr(st, "habits", [x for x in st.habits if x.id != hid]), st.save(), render()))
                ]))
            body.controls.append(card(ft.Column(h_items, spacing=4)))

            body.controls.append(ft.GestureDetector(on_tap=lambda _: switch_tab(4), content=card(ft.Row([
                ft.Icon(ft.Icons.AUTO_AWESOME, color=MINT, size=26),
                ft.Column([ft.Text("ASCENT AI COACH", size=11, color=MINT, weight=ft.FontWeight.BOLD), ft.Text("Твой следующий шаг начинается здесь", size=13, color="#DCE6DF")], spacing=2, expand=True),
                ft.Icon(ft.Icons.CHEVRON_RIGHT, color=MINT),
            ]), pad=16, img="ridge.jpg")))
        elif tab_idx == 1:
            done_c = sum(t.done for t in tt)
            body.controls.append(ft.Row([ft.Text("Задачи", size=24, weight=ft.FontWeight.BOLD, expand=True), ft.Button("+ Задача", bgcolor=MINT, color="#0D120F", on_click=open_task_dlg)]))
            body.controls.append(card(ft.Column([
                ft.Text("СЕГОДНЯ", size=11, color=MINT, weight=ft.FontWeight.BOLD),
                ft.Text(f"{done_c}/{len(tt)} выполнено", size=22, weight=ft.FontWeight.BOLD),
                ft.ProgressBar(value=(done_c / len(tt)) if tt else 0, color=MINT, bgcolor="#25302A"),
            ], spacing=8), pad=18, img="ridge.jpg"))
            body.controls.append(ft.Row([
                ft.Button(lbl, bgcolor=MINT if task_filter == i else CARD, color="#0D120F" if task_filter == i else "#E4EDE7", expand=True, on_click=lambda e, idx=i: set_tf(idx))
                for i, lbl in enumerate(["Все", "Сегодня", "Выполнено"])
            ], spacing=8))
            shown = [t for t in st.tasks if (task_filter == 0) or (task_filter == 1 and t.day == "today") or (task_filter == 2 and t.done)]
            if not shown:
                body.controls.append(card(ft.Text("Здесь пока пусто. Отметьте задачу выполненной или создайте новую.", size=13, color=MUTED)))
            for t in shown:
                p_col = "#E87A7A" if t.priority == "high" else (MINT if t.priority == "medium" else MUTED)
                sub = f"{'Сегодня' if t.day == 'today' else 'Завтра'}{(' · ' + t.time) if t.time else ''}"
                body.controls.append(card(ft.Row([
                    ft.Checkbox(value=t.done, active_color=MINT, on_change=lambda e, tk=t: (setattr(tk, "done", e.control.value), st.mark_today(), st.save(), render())),
                    ft.Column([ft.Text(t.title, weight=ft.FontWeight.BOLD), ft.Text(sub, size=11, color=p_col)], spacing=2, expand=True),
                    ft.IconButton(ft.Icons.DELETE_OUTLINE, icon_color=MUTED, on_click=lambda e, tid=t.id: (setattr(st, "tasks", [x for x in st.tasks if x.id != tid]), st.save(), render()))
                ]), pad=10))
            if any(x.done for x in st.tasks):
                body.controls.append(ft.TextButton("Очистить выполненные", icon=ft.Icons.DELETE_SWEEP, on_click=lambda _: (setattr(st, "tasks", [x for x in st.tasks if not x.done]), st.save(), render())))

        elif tab_idx == 2:
            body.controls.append(ft.Text("Аналитика", size=24, weight=ft.FontWeight.BOLD))
            body.controls.append(ft.Row([
                ft.Button(lbl, bgcolor=MINT if an_period == i else CARD, color="#0D120F" if an_period == i else "#E4EDE7", expand=True, on_click=lambda e, idx=i: set_ap(idx))
                for i, lbl in enumerate(["Неделя", "Месяц", "Год"])
            ], spacing=8))
            body.controls.append(card(ft.Row([
                ft.Stack([ft.ProgressRing(value=m["overall"] / 100, width=78, height=78, stroke_width=8, color=MINT, bgcolor="#25302A"), ft.Container(width=78, height=78, alignment=ft.Alignment(0, 0), content=ft.Text(f"{m['overall']}%", weight=ft.FontWeight.BOLD, size=16))]),
                ft.Column([ft.Text("Общий прогресс", size=17, weight=ft.FontWeight.BOLD), ft.Text("Среднее по дисциплине, задачам, привычкам и целям", size=12, color=MUTED)], spacing=4, expand=True)
            ], spacing=16)))
            body.controls.append(ft.Row([
                card(ft.Column([ft.Icon(ft.Icons.CHECK_BOX_OUTLINED, color=MINT, size=20), ft.Text(str(sum(t.done for t in st.tasks)), size=18, weight=ft.FontWeight.BOLD), ft.Text("выполнено", size=11, color=MUTED)], spacing=2), pad=12),
                card(ft.Column([ft.Icon(ft.Icons.LOCAL_FIRE_DEPARTMENT, color=MINT, size=20), ft.Text(str(st.streak()), size=18, weight=ft.FontWeight.BOLD), ft.Text("дней серии", size=11, color=MUTED)], spacing=2), pad=12),
                card(ft.Column([ft.Icon(ft.Icons.TRACK_CHANGES, color=MINT, size=20), ft.Text(str(len(st.goals)), size=18, weight=ft.FontWeight.BOLD), ft.Text("целей", size=11, color=MUTED)], spacing=2), pad=12),
            ], spacing=8))
            for r in body.controls[-1].controls: r.expand = True
            bars_col = [ft.Row([ft.Icon(ft.Icons.TRENDING_UP, color=MINT, size=18), ft.Text("Показатели", size=16, weight=ft.FontWeight.BOLD)])]
            for nm, val in [("Дисциплина", m["disc"]), ("Продуктивность", m["prod"]), ("Привычки", m["hab"]), ("Работа над целями", m["goal"])]:
                bars_col.append(ft.Row([ft.Text(nm, expand=True), ft.Text(f"{val}%", color=MINT, weight=ft.FontWeight.BOLD)]))
                bars_col.append(ft.ProgressBar(value=val / 100, color=MINT, bgcolor="#25302A"))
            body.controls.append(card(ft.Column(bars_col, spacing=8)))
            ins = "Начните выполнять задачи и отмечать привычки — здесь появится анализ вашего прогресса." if m["overall"] == 0 else f"Ваш индекс прогресса — {m['overall']}%. Продолжайте закрывать задачи каждый день!"
            body.controls.append(card(ft.Column([ft.Text("ИНСАЙТ", size=11, color=MINT, weight=ft.FontWeight.BOLD), ft.Text(ins, size=13, color="#DCE6DF")], spacing=6), pad=18, img="night.jpg"))
        elif tab_idx == 3:
            body.controls.append(ft.Row([ft.Text("Мои заметки", size=24, weight=ft.FontWeight.BOLD, expand=True), ft.Button("+ Заметка", bgcolor=MINT, color="#0D120F", on_click=open_note_dlg)]))
            if not st.notes:
                body.controls.append(card(ft.Text("Заметок пока нет. Нажмите «+ Заметка», чтобы сохранить мысль или идею.", size=13, color=MUTED)))
            for n in st.notes:
                body.controls.append(card(ft.Column([
                    ft.Row([ft.Container(padding=ft.Padding.symmetric(horizontal=8, vertical=2), border_radius=8, bgcolor="#223329", content=ft.Text(n.tag, size=11, color=MINT)), ft.Text(n.created.strftime("%d.%m.%Y"), size=11, color=MUTED, expand=True), ft.IconButton(ft.Icons.DELETE_OUTLINE, icon_size=18, icon_color=MUTED, on_click=lambda e, nid=n.id: (setattr(st, "notes", [x for x in st.notes if x.id != nid]), st.save(), render()))]),
                    ft.Text(n.title, size=16, weight=ft.FontWeight.BOLD),
                    ft.Text(n.body, size=13, color="#C8D6CC"),
                ], spacing=6)))

        elif tab_idx == 4:
            body.controls.append(ft.Row([
                ft.Icon(ft.Icons.AUTO_AWESOME, color=MINT, size=22),
                ft.Text("AI Coach", size=22, weight=ft.FontWeight.BOLD, expand=True),
                ft.IconButton(ft.Icons.MORE_HORIZ, icon_color="#E4EDE7", on_click=open_chat_menu),
            ]))
            for msg in st.chat:
                is_u = msg.role == "user"
                body.controls.append(ft.Row([ft.Container(padding=12, border_radius=16, bgcolor="#22352A" if is_u else CARD, border=ft.Border.all(1, BORDER), width=310, content=ft.Column([ft.Text(msg.text, size=13), ft.Text(msg.time, size=10, color=MUTED)], spacing=4))], alignment=ft.MainAxisAlignment.END if is_u else ft.MainAxisAlignment.START))
            body.controls.append(ft.Row([ft.TextButton(s, on_click=lambda e, q=s: send_text(q)) for s in SUGGESTIONS[:2]], wrap=True))
            inp = ft.TextField(hint_text="Напишите AI Coach...", expand=True, border_radius=14, bgcolor=CARD, on_submit=lambda e: send_text(e.control.value))
            body.controls.append(ft.Row([inp, ft.IconButton(ft.Icons.SEND, icon_color=MINT, on_click=lambda _: send_text(inp.value))]))
        page.update()

    def set_tf(i: int):
        nonlocal task_filter
        task_filter = i; render()

    def set_ap(i: int):
        nonlocal an_period
        an_period = i; render()

    def switch_tab(i: int):
        nonlocal tab_idx
        tab_idx = i; page.navigation_bar.selected_index = i; render()

    def send_text(raw: str):
        txt = (raw or "").strip()
        if not txt: return
        st.chat.append(ChatMessage("user", txt, datetime.now().strftime("%H:%M")))
        st.save(); render()
        def worker():
            ans = ask_coach(st, st.chat)
            st.chat.append(ChatMessage("coach", ans, datetime.now().strftime("%H:%M")))
            st.save(); render()
        threading.Thread(target=worker, daemon=True).start()

    def show_dlg(title: str, controls: list, on_save=None):
        acts = [ft.TextButton("Закрыть", on_click=lambda _: page.pop_dialog())]
        if on_save:
            acts.append(ft.Button("Сохранить", bgcolor=MINT, color="#0D120F", on_click=lambda _: (on_save(), page.pop_dialog(), st.save(), render())))
        page.show_dialog(ft.AlertDialog(title=ft.Text(title), content=ft.Column(controls, tight=True, spacing=10), actions=acts))

    def open_notifs(_):
        ut = [t for t in st.tasks if t.day == "today" and not t.done]
        uh = [h for h in st.habits if not h.done]
        items = [ft.Text("Все дела на сегодня выполнены!" if (not ut and not uh) else f"Осталось задач: {len(ut)}, привычек: {len(uh)}")]
        for t in ut[:4]: items.append(ft.Text(f"• {t.title}", size=13, color=MUTED))
        for h in uh[:4]: items.append(ft.Text(f"• {h.title}", size=13, color=MUTED))
        show_dlg("Уведомления на сегодня", items)

    def open_profile(_):
        m = st.metrics()
        rb = ft.Button("Сбросить всю статистику в ноль", bgcolor="#5C2626", color="#FFFFFF", on_click=lambda _: (st.reset_all(), page.pop_dialog(), render()))
        show_dlg("Профиль и прогресс", [
            ft.Text(f"Активных дней в календаре: {len(st.active_days)}"),
            ft.Text(f"Всего задач: {len(st.tasks)} · Целей: {len(st.goals)} · Привычек: {len(st.habits)}"),
            ft.Text(f"Общий индекс прогресса: {m['overall']}%", weight=ft.FontWeight.BOLD, color=MINT),
            rb
        ])

    def open_chat_menu(_):
        cb = ft.Button("Очистить историю переписки", bgcolor="#5C2626", color="#FFFFFF", on_click=lambda _: (setattr(st, "chat", [ChatMessage("coach", "История очищена. Чем помочь?", datetime.now().strftime("%H:%M"))]), st.save(), page.pop_dialog(), render()))
        show_dlg("Настройки AI Coach", [ft.Text("Ассистент учитывает ваши задачи, цели и привычки.", size=13, color=MUTED), cb])

    def open_task_dlg(_):
        tf = ft.TextField(label="Название задачи")
        tm = ft.TextField(label="Время (например 09:30)")
        dd = ft.Dropdown(label="Когда", value="today", options=[ft.dropdown.Option("today", "Сегодня"), ft.dropdown.Option("tomorrow", "Завтра")])
        pr = ft.Dropdown(label="Приоритет", value="medium", options=[ft.dropdown.Option("high", "Высокий"), ft.dropdown.Option("medium", "Средний"), ft.dropdown.Option("low", "Низкий")])
        show_dlg("Новая задача", [tf, tm, dd, pr], lambda: st.tasks.append(Task(len(st.tasks)+1, tf.value.strip(), False, (tm.value or "").strip(), dd.value or "today", "Личное", pr.value or "medium")) if tf.value.strip() else None)

    def open_goal_dlg(_):
        tf = ft.TextField(label="Название цели"); dl = ft.TextField(label="Срок", value="31.12.2026")
        sf = ft.TextField(label="Шаги (каждый с новой строки)", multiline=True, min_lines=3)
        show_dlg("Новая цель", [tf, dl, sf], lambda: st.goals.append(Goal(len(st.goals)+1, tf.value.strip(), dl.value.strip() or "31.12.2026", "peak_dawn.jpg", [Step(x.strip()) for x in (sf.value or "Первый шаг").splitlines() if x.strip()])) if tf.value.strip() else None)

    def open_habit_dlg(_):
        tf = ft.TextField(label="Название привычки")
        show_dlg("Новая привычка", [tf], lambda: st.habits.append(Habit(len(st.habits)+1, tf.value.strip())) if tf.value.strip() else None)

    def open_note_dlg(_):
        tf = ft.TextField(label="Заголовок"); tg = ft.Dropdown(label="Тег", value="Идеи", options=[ft.dropdown.Option(x, x) for x in TAGS])
        bf = ft.TextField(label="Текст заметки", multiline=True, min_lines=3)
        show_dlg("Новая заметка", [tf, tg, bf], lambda: st.notes.insert(0, Note(len(st.notes)+1, tf.value.strip(), (bf.value or "").strip(), date.today(), tg.value or "Идеи")) if tf.value.strip() else None)

    page.navigation_bar = ft.NavigationBar(bgcolor="#111714", indicator_color="#23382C", on_change=lambda e: switch_tab(e.control.selected_index), destinations=[
        ft.NavigationBarDestination(icon=ft.Icons.HOME_OUTLINED, selected_icon=ft.Icons.HOME, label="Главная"),
        ft.NavigationBarDestination(icon=ft.Icons.CHECK_CIRCLE_OUTLINE, selected_icon=ft.Icons.CHECK_CIRCLE, label="Задачи"),
        ft.NavigationBarDestination(icon=ft.Icons.BAR_CHART, label="Аналитика"),
        ft.NavigationBarDestination(icon=ft.Icons.NOTE_ALT_OUTLINED, selected_icon=ft.Icons.NOTE_ALT, label="Заметки"),
        ft.NavigationBarDestination(icon=ft.Icons.AUTO_AWESOME, label="Coach"),
    ])
    page.add(ft.Container(padding=16, expand=True, content=body))
    render()

ft.run(main)