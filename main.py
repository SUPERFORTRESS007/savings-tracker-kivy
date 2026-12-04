"""Savings Tracker (Kivy). Save as main.py and run: python main.py"""
import calendar
import json
import math
import os
import random
import re
import time
from datetime import date, timedelta

from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.graphics import Color, Line, Rectangle
from kivy.metrics import dp, sp
from kivy.properties import ListProperty, NumericProperty
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.modalview import ModalView
from kivy.uix.popup import Popup
from kivy.uix.scrollview import ScrollView
from kivy.uix.spinner import Spinner
from kivy.uix.textinput import TextInput
from kivy.uix.widget import Widget
from kivy.utils import escape_markup

UP, FLAT, DOWN = "#2FD07A", "#F0A04B", "#EF5B5B"
DAY = 86400
MIN_YEAR, MAX_YEAR = 1, 9999  # the range Python dates (and so this calendar) support

# Bright colours for the goal calendar.
BRIGHT = ["#FF2D95", "#00E5FF", "#FFEA00", "#76FF03", "#FF9100", "#E040FB"]
UNITS = [("YEARS", "#FF2D95"), ("MONTHS", "#448AFF"), ("WEEKS", "#E040FB"), ("DAYS", "#00E5FF"),
         ("HOURS", "#FFEA00"), ("MINUTES", "#76FF03"), ("SECONDS", "#FF9100")]
TEEN_UNITS = ("WEEKS", "DAYS", "HOURS", "MINUTES", "SECONDS")

# Each age group has its own colour theme.
AGES = {
    "teen": {
        "name": "Teen", "range": "13-17",
        "rule": "50% spend, 30% short-term goals, 20% long-term savings.",
        "bg": "#050505", "card": "#121212", "input": "#1C1C1C", "accent": "#00F5D4",
        "text": "#FFFFFF", "accent_text": "#050505", "muted": "#7A7A7A",
    },
    "youth": {
        "name": "Youth", "range": "18-25",
        "rule": "50% needs, 30% wants, 20% savings.",
        "bg": "#120E1A", "card": "#1F192B", "input": "#2D243F", "accent": "#9B5DE5",
        "text": "#FFFFFF", "accent_text": "#120E1A", "muted": "#8F7BB5",
    },
    "adult": {
        "name": "Adult", "range": "26-54",
        "rule": "Add your monthly expenses. Wants are capped at 10% of income.",
        "bg": "#111111", "card": "#1A1A1A", "input": "#2A2A2A", "accent": "#D4AF37",
        "text": "#FFFFFF", "accent_text": "#111111", "muted": "#AA8C2C",
    },
    "pensioner": {
        "name": "Pensioner", "range": "55+",
        "rule": "No wants. Everything left after expenses goes into savings.",
        "bg": "#1B2421", "card": "#24302B", "input": "#2F3E37", "accent": "#A3C6B4",
        "text": "#FFFFFF", "accent_text": "#1B2421", "muted": "#7E9A8C",
    },
}


def load_quotes():
    try:
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "quotes.json")
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


QUOTES = load_quotes()


def color_from_hex(value):
    value = value.lstrip("#")
    return [int(value[i:i + 2], 16) / 255 for i in (0, 2, 4)] + [1]


def money(value):
    return f"R {value:,.2f}"


def to_float(text):
    try:
        return float(text)
    except (TypeError, ValueError):
        return 0.0


def plan_rows(age, income, expenses):
    if age == "teen":
        return [("Spend", income * .5, "50%"), ("Short-term goals", income * .3, "30%"),
                ("Long-term savings", income * .2, "20%")]
    if age == "youth":
        return [("Needs", income * .5, "50%"), ("Wants", income * .3, "30%"),
                ("Savings", income * .2, "20%")]
    left = max(income - expenses, 0)
    if age == "adult":
        wants = min(income * .1, left)
        return [("Monthly expenses", expenses, ""), ("Wants", wants, "max 10%"),
                ("Savings", left - wants, "")]
    return [("Monthly expenses", expenses, ""), ("Wants", 0, "none"),
            ("Savings", left, "all that is left")]


def goal_status(goal):
    log = goal["log"]
    if not log:
        return "No deposits yet", FLAT
    last = log[-1]
    n = days_ago(last["t"])
    if n > 7:
        return f"Standing still ({n} days)", FLAT
    if last["type"] == "deposit":
        return "Saving money", UP
    return "Losing money from your target", DOWN


def month_totals(goal):
    now = time.localtime()
    dep = wd = 0.0
    for x in goal["log"]:
        t = time.localtime(x["t"])
        if (t.tm_year, t.tm_mon) == (now.tm_year, now.tm_mon):
            if x["type"] == "deposit":
                dep += x["amt"]
            else:
                wd += x["amt"]
    return dep, wd


def days_ago(ts):
    return max(0, (date.today() - date.fromtimestamp(ts)).days)


def plural(n, word):
    return f"{n} {word}" + ("" if n == 1 else "s")


def day_stats(goal):
    days = {date.fromtimestamp(x["t"]) for x in goal["log"] if x["type"] == "deposit"}
    d = date.today()
    if d not in days:
        d -= timedelta(days=1)
    streak = 0
    while d in days:
        streak += 1
        d -= timedelta(days=1)
    return days_ago(goal["id"]) + 1, streak, len(days)


def last_deposit_text(goal):
    deps = [x for x in goal["log"] if x["type"] == "deposit"]
    if not deps:
        return "No deposits yet"
    n = days_ago(deps[-1]["t"])
    if n == 0:
        return "Last deposit: today"
    if n == 1:
        return "Last deposit: yesterday"
    return f"Last deposit: {n} days ago"


def invert_hex(value):
    r, g, b = color_from_hex(value)[:3]
    return [1 - r, 1 - g, 1 - b, 1]


def readable_on(rgba):
    r, g, b = rgba[:3]
    return [0, 0, 0, 1] if 0.299 * r + 0.587 * g + 0.114 * b > 0.55 else [1, 1, 1, 1]


def parse_date_text(text):
    """Accepts 2030-05-14, 14/05/2030, 2030-05, 05/2030 or 2030 -> (year, month, day or None)."""
    parts = re.findall(r"\d+", text)
    if not 1 <= len(parts) <= 3:
        return None
    year_i = next((i for i, p in enumerate(parts) if len(p) >= 3), None)
    if year_i is None:
        return None
    year = int(parts[year_i])
    rest = [int(p) for i, p in enumerate(parts) if i != year_i]
    if not rest:
        month, day = 1, None
    elif len(rest) == 1:
        month, day = rest[0], None
    elif year_i == 0:
        month, day = rest[0], rest[1]
    else:
        month, day = rest[1], rest[0]
    if not (MIN_YEAR <= year <= MAX_YEAR and 1 <= month <= 12):
        return None
    if day is not None:
        try:
            date(year, month, day)
        except ValueError:
            return None
    return year, month, day


def units_for(age):
    return [u for u, _c in UNITS if age != "teen" or u in TEEN_UNITS]


def forecast(goal, data):
    """How long until the goal is reached. Sleep shrinks the hours you can earn."""
    remaining = goal["target"] - goal["saved"]
    if remaining <= 0:
        return "done"
    awake = 24 - min(max(data["sleep"], 0), 23)
    earn = data["earn_hours"]
    hours = min(earn, awake) if earn > 0 else awake
    if data["rate"] > 0:
        daily = data["rate"] * hours
    else:  # use your own history, assuming a 16 hour awake day
        daily = max(goal["saved"], 0) / max(day_stats(goal)[0], 1) * hours / 16
    if daily <= 0:
        return None
    return {"days": remaining / daily, "daily": daily, "awake": awake, "hours": hours}


def unit_values(days):
    return {"YEARS": f"{days / 365.25:,.2f}", "MONTHS": f"{days / 30.4375:,.1f}",
            "WEEKS": f"{days / 7:,.1f}", "DAYS": f"{days:,.1f}", "HOURS": f"{days * 24:,.0f}",
            "MINUTES": f"{days * 1440:,.0f}", "SECONDS": f"{days * 86400:,.0f}"}


class ColorPanel(BoxLayout):
    panel_color = ListProperty([0, 0, 0, 1])

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        with self.canvas.before:
            self._color = Color(*self.panel_color)
            self._rect = Rectangle(pos=self.pos, size=self.size)
        self.bind(pos=self._update, size=self._update, panel_color=self._update)

    def _update(self, *_):
        self._rect.pos = self.pos
        self._rect.size = self.size
        self._color.rgba = self.panel_color


class Bar(Widget):
    value = NumericProperty(0)
    track_color = ListProperty([.2, .2, .2, 1])
    fill_color = ListProperty([1, 1, 1, 1])

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.bind(pos=self.draw, size=self.draw, value=self.draw,
                  track_color=self.draw, fill_color=self.draw)
        self.draw()

    def draw(self, *_):
        self.canvas.clear()
        with self.canvas:
            Color(*self.track_color)
            Rectangle(pos=self.pos, size=self.size)
            Color(*self.fill_color)
            Rectangle(pos=self.pos, size=(self.width * min(max(self.value, 0), 1), self.height))


class Graph(Widget):
    """Line graph: green = deposit, red = withdrawal, dashed line = target."""
    points = ListProperty([])
    target = NumericProperty(1)
    line_color = ListProperty([.5, .5, .5, 1])

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.bind(pos=self.draw, size=self.draw, points=self.draw, target=self.draw)
        self.draw()

    def draw(self, *_):
        self.canvas.clear()
        pts = list(self.points)
        if len(pts) < 2:
            return
        pad = dp(8)
        w, h = self.width - 2 * pad, self.height - 2 * pad
        top = max([self.target] + pts) or 1
        n = len(pts) - 1

        def px(i):
            return self.x + pad + w * i / n

        def py(v):
            return self.y + pad + h * v / top

        with self.canvas:
            Color(*self.line_color)
            Line(points=[self.x + pad, py(self.target), self.right - pad, py(self.target)],
                 dash_length=dp(4), dash_offset=dp(4))
            for i in range(1, n + 1):
                if pts[i] > pts[i - 1]:
                    c = UP
                elif pts[i] < pts[i - 1]:
                    c = DOWN
                else:
                    c = FLAT
                Color(*color_from_hex(c))
                Line(points=[px(i - 1), py(pts[i - 1]), px(i), py(pts[i])], width=dp(2))


class AnalogClock(Widget):
    face_color = ListProperty([.5, .5, .5, 1])
    hand_color = ListProperty([1, 1, 1, 1])
    second_color = ListProperty([1, 0, 0, 1])

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.bind(pos=self.draw, size=self.draw)
        self.draw()

    def draw(self, *_):
        self.canvas.clear()
        cx, cy = self.center
        r = min(self.width, self.height) / 2 - dp(4)
        now = time.localtime()
        hour = ((now.tm_hour % 12) + now.tm_min / 60) / 12
        minute = (now.tm_min + now.tm_sec / 60) / 60
        second = now.tm_sec / 60

        def tip(frac, length):
            angle = math.pi / 2 - 2 * math.pi * frac
            return cx + math.cos(angle) * r * length, cy + math.sin(angle) * r * length

        with self.canvas:
            Color(*self.face_color)
            Line(circle=(cx, cy, r), width=dp(2))
            for i in range(12):
                x1, y1 = tip(i / 12, 0.86)
                x2, y2 = tip(i / 12, 0.98)
                Line(points=[x1, y1, x2, y2], width=dp(1.5 if i % 3 == 0 else 1))
            Color(*self.hand_color)
            Line(points=[cx, cy, *tip(hour, 0.5)], width=dp(3), cap="round")
            Line(points=[cx, cy, *tip(minute, 0.78)], width=dp(2), cap="round")
            Color(*self.second_color)
            Line(points=[cx, cy, *tip(second, 0.88)], width=dp(1))


class DoubleTapLabel(Label):
    """Label that calls callback when it is double tapped."""

    def __init__(self, callback=None, **kwargs):
        super().__init__(**kwargs)
        self.callback = callback

    def on_touch_down(self, touch):
        if self.callback and self.collide_point(*touch.pos) and touch.is_double_tap:
            self.callback()
            return True
        return super().on_touch_down(touch)


class Burger(Button):
    """Hamburger button: three bars drawn on the canvas."""
    bar_color = ListProperty([0, 0, 0, 1])

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.bind(pos=self.draw, size=self.draw, bar_color=self.draw)
        self.draw()

    def draw(self, *_):
        self.canvas.after.clear()
        w, h = dp(24), dp(3)
        x = self.center_x - w / 2
        with self.canvas.after:
            Color(*self.bar_color)
            for dy in (-dp(8), 0, dp(8)):
                Rectangle(pos=(x, self.center_y + dy - h / 2), size=(w, h))


class SavingsApp(App):
    # ---------- data ----------
    def data_path(self):
        return os.path.join(self.user_data_dir, "savings_data.json")

    def load(self):
        self.data = {"age": None, "income": 0.0, "expenses": 0.0, "goals": [],
                     "sleep": 8.0, "earn_hours": 0.0, "rate": 0.0,
                     "unit": "All units"}
        try:
            with open(self.data_path(), encoding="utf-8") as f:
                saved = json.load(f)
            if isinstance(saved, dict):
                self.data.update(saved)
        except (OSError, ValueError):
            pass
        if self.data["age"] not in AGES:
            self.data["age"] = None

    def save(self):
        try:
            with open(self.data_path(), "w", encoding="utf-8") as f:
                json.dump(self.data, f)
        except OSError:
            pass

    # ---------- widget helpers (all use the current age theme) ----------
    def col(self, key):
        return color_from_hex(self.t[key])

    def label(self, text, size=10, bold=False, color="muted", height=dp(22), halign="left"):
        lbl = Label(text=text, font_size=sp(size), bold=bold, color=self.col(color),
                    halign=halign, valign="middle", size_hint_y=None, height=height)
        lbl.bind(size=lambda inst, s: setattr(inst, "text_size", s))
        return lbl

    def entry(self, hint, numeric=True, text=""):
        return TextInput(hint_text=hint, text=text, multiline=False,
                         input_filter="float" if numeric else None, font_size=sp(15),
                         size_hint_y=None, height=dp(42), padding=[dp(10), dp(10)],
                         background_color=self.col("input"), foreground_color=self.col("text"),
                         hint_text_color=self.col("muted"), cursor_color=self.col("accent"))

    def button(self, text, callback, filled=True, height=dp(44)):
        return Button(text=text, font_size=sp(12), bold=True, size_hint_y=None, height=height,
                      background_normal="", background_down="",
                      background_color=self.col("accent" if filled else "input"),
                      color=self.col("accent_text" if filled else "accent"),
                      on_release=callback)

    def card(self):
        panel = ColorPanel(orientation="vertical", size_hint_y=None, padding=[dp(12), dp(10)],
                           spacing=dp(6), panel_color=self.col("card"))
        panel.bind(minimum_height=panel.setter("height"))
        return panel

    def stack(self, spacing=0):
        box = BoxLayout(orientation="vertical", size_hint_y=None, spacing=spacing)
        box.bind(minimum_height=box.setter("height"))
        return box

    # ---------- app ----------
    def build(self):
        self.title = "Savings Tracker"
        Window.softinput_mode = "below_target"
        self.load()
        self.t = AGES[self.data["age"] or "teen"]
        self.tick = None
        self.last_day = ""
        self._fc_busy = False
        self.fc_map = {}
        self.goal_cards = {}
        self._msg_event = None
        self.menu = None
        self.sel_date = None
        self._finish = {}
        self.shell = BoxLayout(orientation="vertical", size_hint_x=None)
        outer = BoxLayout(orientation="horizontal")
        outer.add_widget(Widget())
        outer.add_widget(self.shell)
        outer.add_widget(Widget())
        Window.bind(width=self.fit_width)
        self.fit_width()
        if self.data["age"]:
            self.show_main()
        else:
            self.show_ages()
        return outer

    # ---------- age screen ----------
    def show_ages(self, *_):
        self.stop_tick()
        Window.clearcolor = color_from_hex("#15121C")
        self.shell.clear_widgets()
        box = BoxLayout(orientation="vertical", padding=dp(20), spacing=dp(12))
        title = Label(text="Which group are you in?", font_size=sp(22), bold=True,
                      size_hint_y=None, height=dp(56))
        sub = Label(text="Your colours and monthly budget guide match your stage of life.",
                    font_size=sp(12), color=color_from_hex("#9A93AD"), halign="center",
                    size_hint_y=None, height=dp(40))
        sub.bind(size=lambda inst, s: setattr(inst, "text_size", s))
        box.add_widget(title)
        box.add_widget(sub)
        for key, a in AGES.items():
            box.add_widget(Button(
                text=f"{a['name'].upper()}\n{a['range']}", font_size=sp(20), bold=True,
                halign="center", background_normal="", background_down="",
                background_color=color_from_hex(a["accent"]), color=color_from_hex(a["accent_text"]),
                on_release=lambda _b, k=key: self.choose_age(k)))
        self.shell.add_widget(box)

    def choose_age(self, key):
        self.data["age"] = key
        self.save()
        self.show_main()

    # ---------- main screen ----------
    def show_main(self):
        self.stop_tick()
        age = self.data["age"]
        self.t = AGES[age]
        Window.clearcolor = self.col("bg")
        self.shell.clear_widgets()

        header = BoxLayout(size_hint_y=None, height=dp(50), spacing=dp(4))
        header.add_widget(Burger(size_hint_x=None, width=dp(56), background_normal="",
                                 background_down="", background_color=self.col("accent"),
                                 bar_color=self.col("accent_text"),
                                 on_release=lambda _b: self.menu.open()))
        header.add_widget(self.button(
            f"{self.t['name'].upper()} ({self.t['range']}) - CHANGE AGE GROUP",
            self.show_ages, height=dp(50)))
        self.shell.add_widget(header)
        self.msg_label = Label(text="", font_size=sp(12), bold=True, size_hint_y=None, height=0,
                               color=color_from_hex(DOWN))
        self.shell.add_widget(self.msg_label)

        scroll = ScrollView()
        content = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(10),
                            padding=[dp(14), dp(10), dp(14), dp(20)])
        content.bind(minimum_height=content.setter("height"))
        scroll.add_widget(content)
        self.shell.add_widget(scroll)

        # hamburger menu: time and goal calendar live here
        menu = BoxLayout(orientation="vertical", spacing=dp(8), padding=dp(10))
        top = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(8))
        top.add_widget(self.label("TIME AND GOAL CALENDAR", 12, True, "accent", dp(44)))
        close = self.button("CLOSE", lambda _b: self.menu.dismiss(), filled=False, height=dp(44))
        close.size_hint_x = None
        close.width = dp(90)
        top.add_widget(close)
        menu.add_widget(top)
        menu_scroll = ScrollView()
        menu_content = self.stack(dp(10))
        menu_scroll.add_widget(menu_content)
        menu.add_widget(menu_scroll)
        self.menu = ModalView(size_hint=(None, 0.94), width=min(Window.width * 0.96, dp(600)),
                              background="",
                              background_color=self.col("bg"), auto_dismiss=True)
        self.menu.add_widget(menu)

        # clock and date (synced with the phone clock)
        clock_card = self.card()
        row = BoxLayout(size_hint_y=None, height=dp(120), spacing=dp(14))
        self.clock_widget = AnalogClock(size_hint=(None, 1), width=dp(120),
                                        face_color=self.col("muted"), hand_color=self.col("text"),
                                        second_color=self.col("accent"))
        row.add_widget(self.clock_widget)
        info = BoxLayout(orientation="vertical")
        self.time_label = self.label("", 30, True, "text", dp(44))
        self.date_label = self.label("", 12, False, "accent", dp(40))
        info.add_widget(Widget())
        info.add_widget(self.time_label)
        info.add_widget(self.date_label)
        info.add_widget(Widget())
        row.add_widget(info)
        clock_card.add_widget(row)
        menu_content.add_widget(clock_card)

        # motivational quote
        quote_card = self.card()
        self.quote_label = self.label("", 12, False, "accent", dp(52))
        quote_card.add_widget(self.quote_label)
        content.add_widget(quote_card)

        # total saved
        total = self.card()
        total.add_widget(self.label("TOTAL SAVED", 10, True))
        self.total_label = self.label("R 0.00", 30, True, "text", dp(48))
        self.count_label = self.label("", 10)
        total.add_widget(self.total_label)
        total.add_widget(self.count_label)
        content.add_widget(total)

        # monthly plan
        plan = self.card()
        plan.add_widget(self.label("MONTHLY PLAN", 10, True, "accent"))
        rule = self.label(self.t["rule"], 10, False, "muted", dp(34))
        plan.add_widget(rule)
        plan.add_widget(self.label("MONTHLY INCOME: R", 10, True))
        income_in = self.entry("0.00", text=f"{self.data['income']:g}" if self.data["income"] else "")
        income_in.bind(text=lambda _i, v: self.on_money("income", v))
        plan.add_widget(income_in)
        if age in ("adult", "pensioner"):
            plan.add_widget(self.label("MONTHLY EXPENSES: R", 10, True))
            exp_in = self.entry("0.00", text=f"{self.data['expenses']:g}" if self.data["expenses"] else "")
            exp_in.bind(text=lambda _i, v: self.on_money("expenses", v))
            plan.add_widget(exp_in)
        self.plan_box = self.stack(dp(2))
        plan.add_widget(self.plan_box)
        content.add_widget(plan)

        # goal calendar and forecast
        fc = self.card()
        fc.add_widget(self.label("GOAL CALENDAR", 10, True, "accent"))
        self.fc_spin = Spinner(text="Add a goal first", values=[], size_hint_y=None, height=dp(42),
                               background_normal="", background_color=self.col("input"),
                               color=self.col("accent"), font_size=sp(13))
        self.fc_spin.bind(text=self.on_goal_pick)
        fc.add_widget(self.fc_spin)
        fc.add_widget(self.label("HOURS I SLEEP PER DAY:", 10, True))
        sleep_in = self.entry("8", text=f"{self.data['sleep']:g}")
        sleep_in.bind(text=lambda _i, v: self.on_calc("sleep", v))
        fc.add_widget(sleep_in)
        fc.add_widget(self.label("HOURS PER DAY I CAN GET MONEY (blank = all awake hours):", 10, True, "muted", dp(34)))
        earn_in = self.entry("all awake hours", text=f"{self.data['earn_hours']:g}" if self.data["earn_hours"] else "")
        earn_in.bind(text=lambda _i, v: self.on_calc("earn_hours", v))
        fc.add_widget(earn_in)
        fc.add_widget(self.label("R I CAN SAVE PER HOUR (blank = use my history):", 10, True))
        rate_in = self.entry("use my history", text=f"{self.data['rate']:g}" if self.data["rate"] else "")
        rate_in.bind(text=lambda _i, v: self.on_calc("rate", v))
        fc.add_widget(rate_in)

        fc.add_widget(self.label("SHOW TIME IN:", 10, True))
        self.unit_spin = Spinner(text=self.data.get("unit", "All units"), values=["All units"],
                                 size_hint_y=None, height=dp(42), background_normal="",
                                 background_color=self.col("input"), color=self.col("accent"),
                                 font_size=sp(13))
        self.unit_spin.bind(text=self.on_unit_pick)
        fc.add_widget(self.unit_spin)
        self.fc_boxes = {}
        self.fc_rows = {}
        for unit, color in UNITS:
            row = BoxLayout(size_hint_y=None, height=dp(34))
            name_lbl = self.label(unit, 12, True, "text", dp(34))
            name_lbl.color = color_from_hex(color)
            val_lbl = self.label("-", 20, True, "text", dp(34), "right")
            val_lbl.color = color_from_hex(color)
            row.add_widget(name_lbl)
            row.add_widget(val_lbl)
            fc.add_widget(row)
            self.fc_rows[unit] = val_lbl
            self.fc_boxes[unit] = row
        self.fc_note = self.label("", 10, False, "muted", dp(46))
        fc.add_widget(self.fc_note)
        self.cal_box = self.stack(dp(4))
        fc.add_widget(self.cal_box)
        self.fc_legend = self.stack(dp(2))
        fc.add_widget(self.fc_legend)
        today = date.today()
        self.cal_year, self.cal_month = today.year, today.month
        menu_content.add_widget(fc)

        # new goal
        new = self.card()
        new.add_widget(self.label("NEW GOAL", 10, True, "accent"))
        self.goal_name = self.entry("What are you saving for?", numeric=False)
        self.goal_target = self.entry("Target amount (R)")
        new.add_widget(self.goal_name)
        new.add_widget(self.goal_target)
        new.add_widget(self.button("ADD GOAL", self.add_goal))
        content.add_widget(new)

        # goals
        self.goals_box = self.stack(dp(10))
        content.add_widget(self.goals_box)

        self.update_plan()
        self.update_total()
        self.render_goals()
        self.update_forecast(True)
        self.last_day = time.strftime("%Y-%m-%d")
        self.tick_clock()
        self.tick = Clock.schedule_interval(self.tick_clock, 1)
        self.set_quote(self.open_moment())

    def open_moment(self):
        goals = self.data["goals"]
        if goals:
            last = max((g["log"][-1]["t"] if g["log"] else g["id"]) for g in goals)
            if days_ago(last) >= 1:
                return "idle"
        return "daily"

    def set_quote(self, moment):
        pool = QUOTES.get(self.data["age"], {}).get(moment) or ["Small steps add up."]
        choices = [q for q in pool if q != self.quote_label.text] or pool
        self.quote_label.text = random.choice(choices)

    def fit_width(self, *_):
        self.shell.width = min(Window.width, dp(600))
        if self.menu:
            self.menu.width = min(Window.width * 0.96, dp(600))

    def stop_tick(self):
        if self.tick:
            self.tick.cancel()
            self.tick = None

    def tick_clock(self, *_):
        now = time.localtime()
        self.time_label.text = time.strftime("%H:%M:%S", now)
        self.date_label.text = time.strftime("%A\n%d %B %Y", now)
        self.clock_widget.draw()
        today = time.strftime("%Y-%m-%d", now)
        if today != self.last_day:
            self.last_day = today
            self.render_goals()
            self.update_forecast()

    def on_calc(self, key, value):
        self.data[key] = to_float(value)
        self.save()
        self.update_forecast()

    def on_unit_pick(self, *_):
        if not self._fc_busy:
            self.data["unit"] = self.unit_spin.text
            self.save()
            self.update_forecast()

    def on_goal_pick(self, *_):
        if not self._fc_busy:
            self.update_forecast(True)

    def shift_month(self, step):
        index = self.cal_year * 12 + (self.cal_month - 1) + step
        index = min(max(index, MIN_YEAR * 12), MAX_YEAR * 12 + 11)
        self.cal_year, self.cal_month = index // 12, index % 12 + 1
        self.render_calendar(self._finish)

    def go_today(self):
        today = date.today()
        self.cal_year, self.cal_month = today.year, today.month
        self.sel_date = None
        self.render_calendar(self._finish)

    def go_to(self, year, month, day=None):
        self.cal_year, self.cal_month = year, month
        self.sel_date = date(year, month, day) if day else None
        self.render_calendar(self._finish)

    def select_day(self, d):
        self.sel_date = None if d == self.sel_date else d
        self.render_calendar(self._finish)

    def ask_date(self, *_):
        box = BoxLayout(orientation="vertical", padding=dp(12), spacing=dp(8))
        box.add_widget(Label(text="Type a date, a month or a year", font_size=sp(13),
                             size_hint_y=None, height=dp(24)))
        field = self.entry("2030-05-14 or 14/05/2030 or 2030", numeric=False)
        error = self.label("", 11, False, "muted", dp(22))
        error.color = color_from_hex(DOWN)
        popup = Popup(title="Go to date", content=box, size_hint=(None, None),
                      size=(min(Window.width * 0.9, dp(420)), dp(250)))

        def go(*_):
            parsed = parse_date_text(field.text)
            if not parsed:
                error.text = f"Use a real date between the years {MIN_YEAR} and {MAX_YEAR}."
                return
            popup.dismiss()
            self.go_to(*parsed)

        field.bind(on_text_validate=go)
        row = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(8))
        row.add_widget(self.button("CANCEL", lambda _b: popup.dismiss(), filled=False))
        row.add_widget(self.button("GO", go))
        box.add_widget(field)
        box.add_widget(error)
        box.add_widget(row)
        popup.open()

    def update_forecast(self, jump=False):
        self._fc_busy = True
        goals = self.data["goals"]
        labels = [f"{i + 1}. {g['name']}" for i, g in enumerate(goals)]
        self.fc_map = dict(zip(labels, goals))
        self.fc_spin.values = labels
        if self.fc_spin.text not in self.fc_map:
            self.fc_spin.text = labels[0] if labels else "Add a goal first"
            jump = True

        # finish date of every goal, shown in the legend and on the calendar
        finish = {}
        self.fc_legend.clear_widgets()
        for i, g in enumerate(goals):
            f = forecast(g, self.data)
            color = BRIGHT[i % len(BRIGHT)]
            if f == "done":
                text = "goal reached"
            elif f is None:
                text = "no forecast yet"
            elif f["days"] > 36500:
                text = "more than 100 years away"
            else:
                d = date.today() + timedelta(days=math.ceil(f["days"]))
                finish[d] = color if d not in finish else "#FFFFFF"
                text = d.strftime("%d %b %Y")
            line = self.label(f"[color={color}]#{i + 1}[/color] {escape_markup(g['name'])}: {text}",
                              11, False, "text", dp(20))
            line.markup = True
            self.fc_legend.add_widget(line)

        # time units for the selected goal
        sel = self.fc_map.get(self.fc_spin.text)
        f = forecast(sel, self.data) if sel else None
        if isinstance(f, dict):
            vals = unit_values(f["days"])
            note = (f"Sleep {self.data['sleep']:g} h, awake {f['awake']:g} h, earning {f['hours']:g} h a day\n"
                    f"Saving {money(f['daily'])} a day, {f['days'] * f['hours']:,.0f} h of earning time needed")
            if jump and f["days"] <= 36500:
                d = date.today() + timedelta(days=math.ceil(f["days"]))
                self.cal_year, self.cal_month = d.year, d.month
        elif f == "done":
            vals, note = {u: "0" for u, _c in UNITS}, "Goal reached!"
        elif sel:
            vals, note = {u: "-" for u, _c in UNITS}, "Make a deposit or enter R per hour to see a forecast."
        else:
            vals, note = {u: "-" for u, _c in UNITS}, "Add a goal to see a forecast."
        age_units = units_for(self.data["age"])
        self.unit_spin.values = ["All units"] + age_units
        if self.unit_spin.text not in self.unit_spin.values:
            self.unit_spin.text = "All units"
            self.data["unit"] = "All units"
        pick = self.unit_spin.text
        for unit, _c in UNITS:
            self.fc_rows[unit].text = vals[unit]
            show = unit in age_units and pick in ("All units", unit)
            box = self.fc_boxes[unit]
            box.height = dp(34) if show else 0
            box.opacity = 1 if show else 0
            box.disabled = not show
        self.fc_note.text = note
        self._finish = finish
        self.render_calendar(finish)
        self._fc_busy = False

    def render_calendar(self, finish):
        box = self.cal_box
        box.clear_widgets()
        today = date.today()
        inv = invert_hex(self.t["accent"])  # today = the inverse of the age theme
        inv_text = readable_on(inv)

        head = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(4))
        for text, step in (("<<", -12), ("<", -1)):
            b = self.button(text, lambda _b, s=step: self.shift_month(s), filled=False, height=dp(40))
            b.size_hint_x = None
            b.width = dp(44)
            head.add_widget(b)
        title = DoubleTapLabel(callback=self.ask_date,
                               text=f"{calendar.month_name[self.cal_month]} {self.cal_year}",
                               font_size=sp(14), bold=True, color=self.col("text"),
                               halign="center", valign="middle")
        title.bind(size=lambda inst, s: setattr(inst, "text_size", s))
        head.add_widget(title)
        for text, step in ((">", 1), (">>", 12)):
            b = self.button(text, lambda _b, s=step: self.shift_month(s), filled=False, height=dp(40))
            b.size_hint_x = None
            b.width = dp(44)
            head.add_widget(b)
        box.add_widget(head)

        actions = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(6))
        actions.add_widget(self.button("TODAY", lambda _b: self.go_today(), height=dp(40)))
        actions.add_widget(self.button("GO TO DATE", lambda _b: self.ask_date(), filled=False, height=dp(40)))
        box.add_widget(actions)

        names = BoxLayout(size_hint_y=None, height=dp(20))
        for n in ("Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"):
            names.add_widget(self.label(n, 10, True, "muted", dp(20), "center"))
        box.add_widget(names)

        weeks = calendar.monthcalendar(self.cal_year, self.cal_month)
        grid = GridLayout(cols=7, spacing=dp(3), size_hint_y=None,
                          height=dp(38) * len(weeks) + dp(3) * (len(weeks) - 1))
        for week in weeks:
            for day in week:
                if not day:
                    grid.add_widget(Widget())
                    continue
                d = date(self.cal_year, self.cal_month, day)
                if d in finish:
                    bg, fg = color_from_hex(finish[d]), color_from_hex("#000000")
                elif d == self.sel_date:
                    bg, fg = self.col("accent"), self.col("accent_text")
                elif d == today:
                    bg, fg = inv, inv_text
                else:
                    bg, fg = self.col("input"), self.col("text")
                grid.add_widget(Button(text=str(day), font_size=sp(12), bold=True,
                                       background_normal="", background_down="",
                                       background_color=bg, color=fg,
                                       on_release=lambda _b, dd=d: self.select_day(dd)))
        box.add_widget(grid)

        chip = ColorPanel(size_hint_y=None, height=dp(34), padding=[dp(10), 0], panel_color=inv)
        chip_lbl = Label(text=f"TODAY: {today.strftime('%A, %d %B %Y')}", font_size=sp(12), bold=True,
                         color=inv_text, halign="left", valign="middle")
        chip_lbl.bind(size=lambda inst, s: setattr(inst, "text_size", s))
        chip.add_widget(chip_lbl)
        box.add_widget(chip)

        if self.sel_date:
            n = (self.sel_date - today).days
            when = "today" if n == 0 else f"in {plural(n, 'day')}" if n > 0 else f"{plural(-n, 'day')} ago"
            text = f"Selected: {self.sel_date.strftime('%A, %d %B %Y')} ({when})"
            goal = self.fc_map.get(self.fc_spin.text)
            f = forecast(goal, self.data) if goal else None
            if n > 0 and isinstance(f, dict):
                projected = min(goal["target"], goal["saved"] + f["daily"] * n)
                text += f"\nBy then you could have {money(projected)} of {money(goal['target'])}."
            box.add_widget(self.label(text, 11, False, "text", dp(48)))

        box.add_widget(self.label(
            "Bright days are goal finish dates (white = several goals). Tap a day to select it. "
            "Double tap the month name to type any date. << and >> jump a year.", 10, False, "muted", dp(46)))

    def on_money(self, key, value):
        self.data[key] = to_float(value)
        self.save()
        self.update_plan()

    def update_plan(self):
        self.plan_box.clear_widgets()
        age, inc, exp = self.data["age"], self.data["income"], self.data["expenses"]
        if inc <= 0:
            self.plan_box.add_widget(self.label("Enter your monthly income to see your plan.", 11))
            return
        for name, amount, tag in plan_rows(age, inc, exp):
            row = BoxLayout(size_hint_y=None, height=dp(26))
            row.add_widget(self.label(f"{name} {tag}".strip(), 12, False, "text", dp(26)))
            row.add_widget(self.label(money(amount), 13, True, "accent", dp(26), "right"))
            self.plan_box.add_widget(row)
        if age in ("adult", "pensioner") and exp > inc:
            warn = self.label("Your expenses are higher than your income.", 11)
            warn.color = color_from_hex(DOWN)
            self.plan_box.add_widget(warn)

    def update_total(self):
        goals = self.data["goals"]
        self.total_label.text = money(sum(g["saved"] for g in goals))
        remaining = sum(max(g["target"] - g["saved"], 0) for g in goals)
        if goals:
            word = "goal" if len(goals) == 1 else "goals"
            self.count_label.text = f"Across {len(goals)} {word}, {money(remaining)} to go."
        else:
            self.count_label.text = "Add your first goal below."
        self.update_forecast()

    # ---------- goals ----------
    def add_goal(self, *_):
        name = self.goal_name.text.strip()
        target = to_float(self.goal_target.text)
        if not name or target <= 0:
            self.notify("Enter a goal name and a target above R0.")
            return
        self.data["goals"].append({"id": time.time(), "name": name, "target": target,
                                   "saved": 0.0, "log": []})
        self.goal_name.text = ""
        self.goal_target.text = ""
        self.save()
        self.update_total()
        self.render_goals()

    def delete_goal(self, goal):
        self.data["goals"].remove(goal)
        self.save()
        self.update_total()
        self.render_goals()

    def transact(self, goal, kind, amount_text, note):
        amount = to_float(amount_text)
        if amount <= 0:
            self.notify("Enter an amount first.")
            return
        if kind == "withdraw" and amount > goal["saved"] + 1e-9:
            self.notify(f"You only have {money(goal['saved'])} in this goal.")
            return
        before = goal["saved"] / goal["target"]
        sign = 1 if kind == "deposit" else -1
        goal["saved"] = round(goal["saved"] + sign * amount, 2)
        goal["log"].append({"t": time.time(), "type": kind, "amt": round(amount, 2),
                            "note": note.strip(), "bal": goal["saved"]})
        self.save()
        self.update_total()
        self.refresh_goal(goal)
        after = goal["saved"] / goal["target"]
        crossed = kind == "deposit" and any(before < m <= after for m in (0.5, 1.0))
        self.set_quote("milestone" if crossed else kind)

    def render_goals(self):
        self.goals_box.clear_widgets()
        self.goal_cards = {}
        for goal in self.data["goals"]:
            card = self.goal_card(goal)
            self.goal_cards[id(goal)] = card
            self.goals_box.add_widget(card)

    def refresh_goal(self, goal):
        old = self.goal_cards.get(id(goal))
        if old is None or old.parent is not self.goals_box:
            self.render_goals()
            return
        index = self.goals_box.children.index(old)
        new = self.goal_card(goal)
        self.goals_box.remove_widget(old)
        self.goals_box.add_widget(new, index=index)
        self.goal_cards[id(goal)] = new

    def notify(self, text):
        self.msg_label.text = text
        self.msg_label.height = dp(30)
        if self._msg_event:
            self._msg_event.cancel()
        self._msg_event = Clock.schedule_once(self.clear_notice, 4)

    def clear_notice(self, *_):
        self.msg_label.text = ""
        self.msg_label.height = 0

    def confirm_delete(self, goal):
        box = BoxLayout(orientation="vertical", padding=dp(12), spacing=dp(10))
        msg = Label(text=f'Delete "{goal["name"]}" and its whole history?', font_size=sp(13),
                    halign="center", valign="middle")
        msg.bind(size=lambda inst, s: setattr(inst, "text_size", s))
        row = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(8))
        popup = Popup(title="Delete goal", content=box, size_hint=(None, None),
                      size=(min(Window.width * 0.9, dp(420)), dp(200)))
        row.add_widget(self.button("CANCEL", lambda _b: popup.dismiss(), filled=False))
        row.add_widget(self.button("DELETE", lambda _b: (popup.dismiss(), self.delete_goal(goal))))
        box.add_widget(msg)
        box.add_widget(row)
        popup.open()

    def goal_card(self, g):
        card = self.card()
        saved, target = g["saved"], g["target"]
        pct = min(saved / target, 1)

        head = BoxLayout(size_hint_y=None, height=dp(26))
        name = self.label(g["name"], 15, True, "text", dp(26))
        name.shorten = True
        name.size_hint_x = 0.5
        amt = self.label(f"{money(saved)} of {money(target)}", 11, False, "muted", dp(26), "right")
        amt.size_hint_x = 0.5
        head.add_widget(name)
        head.add_widget(amt)
        card.add_widget(head)

        card.add_widget(Bar(value=pct, size_hint_y=None, height=dp(12),
                            track_color=self.col("input"), fill_color=self.col("accent")))
        done = saved >= target
        card.add_widget(self.label(
            "GOAL REACHED" if done else f"{int(pct * 100)}% saved - {money(target - saved)} to go",
            11, True, "accent" if done else "muted"))

        text, hex_color = goal_status(g)
        status = self.label(text, 12, True)
        status.color = color_from_hex(hex_color)
        card.add_widget(status)

        dep, wd = month_totals(g)
        card.add_widget(self.label(
            f"This month: {money(dep)} saved, {money(wd)} withdrawn, net {money(dep - wd)}", 10))

        day_no, streak, days_saved = day_stats(g)
        card.add_widget(self.label(
            f"Day {day_no} - streak: {plural(streak, 'day')} - saved on {plural(days_saved, 'day')}", 10))
        card.add_widget(self.label(last_deposit_text(g), 10))

        # Every day without an update adds a flat orange step to the graph.
        pts = [0.0] + [x["bal"] for x in g["log"]]
        idle = days_ago(g["log"][-1]["t"] if g["log"] else g["id"])
        pts += [pts[-1]] * min(idle, 14)
        if len(pts) >= 2:
            card.add_widget(Graph(points=pts, target=target, size_hint_y=None, height=dp(110),
                                  line_color=self.col("muted")))
            legend = self.label(
                f"[color={UP}]Green: saved[/color]  [color={DOWN}]Red: withdrawn[/color]"
                f"  [color={FLAT}]Orange: no update[/color]", 10)
            legend.markup = True
            card.add_widget(legend)
        else:
            card.add_widget(self.label("Make a deposit to start your graph.", 11))

        fields = BoxLayout(size_hint_y=None, height=dp(42), spacing=dp(6))
        amount_in = self.entry("Amount")
        amount_in.size_hint_x = 0.4
        note_in = self.entry("Note (optional)", numeric=False)
        note_in.size_hint_x = 0.6
        fields.add_widget(amount_in)
        fields.add_widget(note_in)
        card.add_widget(fields)

        buttons = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(6))
        buttons.add_widget(self.button(
            "DEPOSIT", lambda _b: self.transact(g, "deposit", amount_in.text, note_in.text)))
        buttons.add_widget(self.button(
            "WITHDRAW", lambda _b: self.transact(g, "withdraw", amount_in.text, note_in.text),
            filled=False))
        card.add_widget(buttons)

        for x in reversed(g["log"][-5:]):
            is_dep = x["type"] == "deposit"
            note = x["note"] or ("Deposit" if is_dep else "Withdrawal")
            when = time.strftime("%d %b", time.localtime(x["t"]))
            line = self.label(f"{when}  {'+' if is_dep else '-'}{money(x['amt'])}  {note}  ({money(x['bal'])})",
                              10, False, "muted", dp(20))
            line.color = color_from_hex(UP if is_dep else DOWN)
            card.add_widget(line)

        delete = self.button("DELETE GOAL", lambda _b: self.confirm_delete(g), filled=False, height=dp(32))
        delete.color = self.col("muted")
        card.add_widget(delete)
        return card


if __name__ == "__main__":
    SavingsApp().run()
