import tkinter as tk
from tkinter import ttk
import time
import threading
import json
import os
from pathlib import Path

SETTINGS_FILE = Path(__file__).parent / "pomodoro_settings.json"

DEFAULT_SETTINGS = {
    "focus_minutes": 25,
    "short_break_minutes": 5,
    "long_break_minutes": 15,
    "cycles_before_long_break": 4,
    "always_on_top": True,
    "auto_start_break": False,
    "auto_start_focus": False,
    "sound_enabled": True,
}

COLORS = {
    "focus": {"accent": "#E74C3C", "progress": "#E74C3C"},
    "short_break": {"accent": "#27AE60", "progress": "#27AE60"},
    "long_break": {"accent": "#2980B9", "progress": "#2980B9"},
}

MODE_CONFIG = {
    "focus": {"tab_label": "专注", "mode_label": "学习时间", "seconds_attr": "focus_seconds"},
    "short_break": {"tab_label": "短休息", "mode_label": "休息一下", "seconds_attr": "short_break_seconds"},
    "long_break": {"tab_label": "长休息", "mode_label": "长休息", "seconds_attr": "long_break_seconds"},
}

MODE_ORDER = ["focus", "short_break", "long_break"]


class PomodoroTimer:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("番茄钟")
        self.root.geometry("360x500")
        self.root.resizable(False, False)

        self.settings = self.load_settings()
        self.focus_seconds = self.settings["focus_minutes"] * 60
        self.short_break_seconds = self.settings["short_break_minutes"] * 60
        self.long_break_seconds = self.settings["long_break_minutes"] * 60

        self.state = "idle"
        self.mode = "focus"
        self.time_left = self.focus_seconds
        self.total_time = self.focus_seconds
        self.completed_cycles = 0
        self.completed_focus_sessions = 0
        self.running = True
        self._last_tick = 0.0
        self.notification_shown = False
        self._prev_mode_text = ""
        self._prev_session_text = ""

        self.apply_always_on_top()
        self.build_ui()

        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.update_clock()

    def load_settings(self):
        if SETTINGS_FILE.exists():
            try:
                with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
                    saved = json.load(f)
                    merged = DEFAULT_SETTINGS.copy()
                    merged.update(saved)
                    return merged
            except Exception:
                return DEFAULT_SETTINGS.copy()
        return DEFAULT_SETTINGS.copy()

    def save_settings(self):
        with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
            json.dump(self.settings, f, indent=2, ensure_ascii=False)

    def apply_always_on_top(self):
        self.root.attributes("-topmost", self.settings["always_on_top"])

    def build_ui(self):
        self.root.configure(bg="#2C2C2C")

        self.tab_frame = tk.Frame(self.root, bg="#2C2C2C")
        self.tab_frame.pack(fill="x", padx=20, pady=(20, 0))

        self.tab_labels = {}
        for i, mode in enumerate(MODE_ORDER):
            padx = (0, 15) if i == 0 else 15
            lb = tk.Label(self.tab_frame, text=MODE_CONFIG[mode]["tab_label"],
                          font=("Segoe UI", 11), fg="#888888", bg="#2C2C2C", cursor="hand2")
            lb.pack(side="left", padx=padx)
            lb.bind("<Button-1>", lambda e, m=mode: self.switch_mode(m))
            self.tab_labels[mode] = lb

        self.canvas = tk.Canvas(self.root, width=280, height=280, bg="#2C2C2C",
                                highlightthickness=0)
        self.canvas.pack(pady=(25, 0))

        self.progress_arc = self.canvas.create_arc(10, 10, 270, 270, start=90, extent=360,
                                                    width=8, style="arc", outline="#3A3A3A")
        self.progress_indicator = self.canvas.create_arc(10, 10, 270, 270, start=90, extent=0,
                                                          width=8, style="arc",
                                                          outline=COLORS["focus"]["progress"])

        self.timer_text = self.canvas.create_text(140, 140, text=self.format_time(self.time_left),
                                                   font=("Segoe UI", 48, "bold"),
                                                   fill="#FFFFFF", anchor="center")
        self.mode_label = self.canvas.create_text(140, 195, text=MODE_CONFIG["focus"]["mode_label"],
                                                   font=("Segoe UI", 11),
                                                   fill="#999999", anchor="center")

        self.session_label = tk.Label(self.root, text="今日已完成 0 个番茄",
                                       font=("Segoe UI", 10), fg="#888888", bg="#2C2C2C")
        self.session_label.pack(pady=(5, 0))

        self.btn_frame = tk.Frame(self.root, bg="#2C2C2C")
        self.btn_frame.pack(pady=(15, 0))

        self.start_btn = self.create_button(self.btn_frame, "开始", self.toggle_start,
                                            "#E74C3C", width=10, hover_color=self.lighten("#E74C3C"))
        self.start_btn.pack(side="left", padx=5)

        self.reset_btn = self.create_button(self.btn_frame, "重置", self.reset_timer,
                                            "#555555", width=10, hover_color=self.lighten("#555555"))
        self.reset_btn.pack(side="left", padx=5)

        self.settings_btn = tk.Label(self.root, text="⚙ 设置", font=("Segoe UI", 9),
                                     fg="#666666", bg="#2C2C2C", cursor="hand2")
        self.settings_btn.pack(pady=(15, 0))
        self.settings_btn.bind("<Button-1>", lambda e: self.open_settings())

    def create_button(self, parent, text, command, color, width=8, hover_color=None):
        if hover_color is None:
            hover_color = self.lighten(color)
        btn = tk.Button(parent, text=text, command=command,
                        font=("Segoe UI", 11, "bold"),
                        bg=color, fg="white", width=width, height=1,
                        relief="flat", bd=0, cursor="hand2",
                        activebackground=hover_color,
                        activeforeground="white")
        btn.bind("<Enter>", lambda e: btn.configure(bg=hover_color))
        btn.bind("<Leave>", lambda e: btn.configure(bg=color))
        return btn

    @staticmethod
    def lighten(color):
        r = min(255, int(color[1:3], 16) + 30)
        g = min(255, int(color[3:5], 16) + 30)
        b = min(255, int(color[5:7], 16) + 30)
        return f"#{r:02x}{g:02x}{b:02x}"

    @staticmethod
    def format_time(seconds):
        m, s = divmod(int(seconds), 60)
        return f"{m:02d}:{s:02d}"

    def switch_mode(self, mode):
        if self.state == "running":
            return

        self.mode = mode
        cfg = MODE_CONFIG[mode]
        self.time_left = getattr(self, cfg["seconds_attr"])
        self.total_time = self.time_left

        for m in MODE_ORDER:
            is_active = m == mode
            self.tab_labels[m].configure(
                fg=COLORS[m]["accent"] if is_active else "#888888",
                font=("Segoe UI", 11, "bold" if is_active else ""))

        self.state = "idle"
        self.notification_shown = False
        self.start_btn.configure(text="开始")
        self.update_display()

    def toggle_start(self):
        if self.state == "idle":
            self.state = "running"
            self._last_tick = time.monotonic()
            self.start_btn.configure(text="暂停")
        elif self.state == "running":
            self.state = "paused"
            self.start_btn.configure(text="继续")
        else:
            self.state = "running"
            self._last_tick = time.monotonic()
            self.start_btn.configure(text="暂停")

    def reset_timer(self):
        self.state = "idle"
        self.notification_shown = False
        self.start_btn.configure(text="开始")
        cfg = MODE_CONFIG[self.mode]
        self.time_left = getattr(self, cfg["seconds_attr"])
        self.total_time = self.time_left
        self.update_display()

    def update_clock(self):
        if not self.running:
            return

        if self.state == "running":
            now = time.monotonic()
            elapsed = now - self._last_tick
            self._last_tick = now
            self.time_left = max(0, self.time_left - elapsed)

            self.update_display()

            if self.time_left <= 0 and not self.notification_shown:
                self.notification_shown = True
                self.on_timer_complete()

        delay = 200 if self.state == "running" else 1000
        self.root.after(delay, self.update_clock)

    def update_display(self):
        self.canvas.itemconfigure(self.timer_text, text=self.format_time(self.time_left))

        if self.total_time > 0:
            extent = -(self.time_left / self.total_time) * 360
            self.canvas.itemconfigure(self.progress_indicator, extent=extent)

        accent = COLORS[self.mode]["progress"]
        self.canvas.itemconfigure(self.progress_indicator, outline=accent)

        current_mode_text = MODE_CONFIG[self.mode]["mode_label"]
        if current_mode_text != self._prev_mode_text:
            self.canvas.itemconfigure(self.mode_label, text=current_mode_text)
            self._prev_mode_text = current_mode_text

        current_session_text = f"今日已完成 {self.completed_focus_sessions} 个番茄"
        if current_session_text != self._prev_session_text:
            self.session_label.configure(text=current_session_text)
            self._prev_session_text = current_session_text

    def on_timer_complete(self):
        self.state = "idle"
        self.start_btn.configure(text="开始")

        if self.mode == "focus":
            self.completed_focus_sessions += 1
            self.completed_cycles += 1

            if self.completed_cycles >= self.settings["cycles_before_long_break"]:
                next_mode = "long_break"
                self.completed_cycles = 0
            else:
                next_mode = "short_break"

            self.show_notification("番茄钟", "专注时间结束！该休息了 🎉")
            if self.settings["sound_enabled"]:
                self.play_sound()

            self.switch_mode(next_mode)

            if self.settings["auto_start_break"]:
                self.state = "running"
                self._last_tick = time.monotonic()
                self.start_btn.configure(text="暂停")

        else:
            self.show_notification("番茄钟", "休息结束！该专注了 💪")
            if self.settings["sound_enabled"]:
                self.play_sound()

            self.switch_mode("focus")

            if self.settings["auto_start_focus"]:
                self.state = "running"
                self._last_tick = time.monotonic()
                self.start_btn.configure(text="暂停")

    def show_notification(self, title, message):
        try:
            from plyer import notification
            notification.notify(title=title, message=message, timeout=5)
        except Exception:
            try:
                import subprocess
                cmd = [
                    "powershell",
                    "-Command",
                    f'Write-Host "{title}: {message}"'
                ]
                subprocess.Popen(cmd, creationflags=subprocess.CREATE_NO_WINDOW)
            except Exception:
                pass
            self.flash_window(title, message)

    def flash_window(self, title, message):
        original = self.root.title()
        self.root.title(f"⏰ {title} - {message}")
        self.root.deiconify()
        self.root.lift()
        self.root.attributes("-topmost", True)
        self.root.after(3000, lambda: self.root.attributes("-topmost", self.settings["always_on_top"]))
        self.root.after(5000, lambda: self.root.title(original))

    def play_sound(self):
        def _play():
            try:
                import winsound
                winsound.Beep(800, 500)
                time.sleep(0.1)
                winsound.Beep(800, 500)
            except Exception:
                pass
        threading.Thread(target=_play, daemon=True).start()

    def open_settings(self):
        win = tk.Toplevel(self.root)
        win.title("设置")
        win.geometry("360x380")
        win.configure(bg="#2C2C2C")
        win.resizable(False, False)
        win.transient(self.root)
        win.grab_set()
        win.attributes("-topmost", True)

        entries = {}

        ttk.Separator(win, orient="horizontal").pack(fill="x", padx=20, pady=(15, 5))

        fields = [
            ("focus_minutes", "专注时长 (分钟)", 1, 120),
            ("short_break_minutes", "短休息时长 (分钟)", 1, 30),
            ("long_break_minutes", "长休息时长 (分钟)", 1, 60),
            ("cycles_before_long_break", "长休息间隔 (番茄数)", 1, 20),
        ]

        for key, label, minv, maxv in fields:
            frame = tk.Frame(win, bg="#2C2C2C")
            frame.pack(fill="x", padx=25, pady=6)
            tk.Label(frame, text=label, font=("Segoe UI", 10),
                     fg="#CCCCCC", bg="#2C2C2C").pack(side="left")

            var = tk.StringVar(value=str(self.settings.get(key, DEFAULT_SETTINGS[key])))
            sp = tk.Spinbox(frame, from_=minv, to=maxv, textvariable=var,
                            width=5, font=("Segoe UI", 10),
                            bg="#3A3A3A", fg="white", relief="flat", bd=3,
                            buttonbackground="#555555")
            sp.pack(side="right")
            entries[key] = var

        ttk.Separator(win, orient="horizontal").pack(fill="x", padx=20, pady=(10, 5))

        checks = {}
        check_fields = [
            ("always_on_top", "窗口置顶"),
            ("auto_start_break", "自动开始休息"),
            ("auto_start_focus", "自动开始专注"),
            ("sound_enabled", "启用提示音"),
        ]

        for key, label in check_fields:
            var = tk.BooleanVar(value=self.settings.get(key, DEFAULT_SETTINGS[key]))
            cb = tk.Checkbutton(win, text=label, variable=var,
                                font=("Segoe UI", 10), fg="#CCCCCC", bg="#2C2C2C",
                                selectcolor="#3A3A3A", activebackground="#2C2C2C",
                                activeforeground="white")
            cb.pack(anchor="w", padx=25, pady=2)
            checks[key] = var

        def save_settings_ui():
            for key, var in entries.items():
                try:
                    val = int(var.get())
                    self.settings[key] = max(1, val)
                except Exception:
                    pass
            for key, var in checks.items():
                self.settings[key] = var.get()

            self.focus_seconds = self.settings["focus_minutes"] * 60
            self.short_break_seconds = self.settings["short_break_minutes"] * 60
            self.long_break_seconds = self.settings["long_break_minutes"] * 60

            if self.state == "idle":
                self.switch_mode(self.mode)

            self.apply_always_on_top()
            self.save_settings()
            win.destroy()

        btn_frame = tk.Frame(win, bg="#2C2C2C")
        btn_frame.pack(pady=(15, 0))

        self.create_button(btn_frame, "保存", save_settings_ui,
                           "#27AE60", width=10).pack(side="left", padx=5)
        self.create_button(btn_frame, "取消", win.destroy,
                           "#555555", width=10).pack(side="left", padx=5)

    def on_close(self):
        self.running = False
        self.save_settings()
        self.root.destroy()

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    app = PomodoroTimer()
    app.run()
