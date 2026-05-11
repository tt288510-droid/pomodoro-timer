"""
桌面番茄钟 - Desktop Pomodoro Timer
"""
import tkinter as tk
from tkinter import ttk, messagebox
import time
import threading
import json
import os
from datetime import datetime, timedelta
import winsound
from dataclasses import dataclass, asdict
from typing import Optional


@dataclass
class Settings:
    work_minutes: int = 25
    short_break_minutes: int = 5
    long_break_minutes: int = 15
    long_break_interval: int = 4  # every N pomodoros
    auto_start_break: bool = True
    auto_start_work: bool = False
    sound_enabled: bool = True


@dataclass
class DayStats:
    date: str
    pomodoros: int = 0
    total_focus_minutes: int = 0


class PomodoroTimer:
    COLORS = {
        "work": "#e74c3c",
        "short_break": "#2ecc71",
        "long_break": "#3498db",
        "bg": "#f5f5f5",
        "card": "#ffffff",
        "text": "#2c3e50",
        "text_secondary": "#7f8c8d",
        "accent": "#e67e22",
    }

    def __init__(self):
        self.root = tk.Tk()
        self.root.title("番茄钟 - Pomodoro Timer")
        self.root.geometry("480x620")
        self.root.configure(bg=self.COLORS["bg"])
        self.root.resizable(False, False)

        # center window
        self.root.update_idletasks()
        w, h = 480, 620
        screen_w = self.root.winfo_screenwidth()
        screen_h = self.root.winfo_screenheight()
        x = (screen_w - w) // 2
        y = (screen_h - h) // 2
        self.root.geometry(f"{w}x{h}+{x}+{y}")

        self.settings = self.load_settings()
        self.stats = self.load_stats()

        self.state = "idle"  # idle | work | short_break | long_break
        self.time_left = self.settings.work_minutes * 60
        self.pomodoro_count = 0
        self.running = False
        self.paused = False

        self._build_ui()
        self.update_display()
        self.root.mainloop()

    # ── persistence ──────────────────────────────────────────────

    def get_data_dir(self):
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".pomodoro_data")
        os.makedirs(path, exist_ok=True)
        return path

    def load_settings(self):
        fp = os.path.join(self.get_data_dir(), "settings.json")
        if os.path.exists(fp):
            try:
                d = json.load(open(fp, encoding="utf-8"))
                return Settings(**d)
            except Exception:
                pass
        return Settings()

    def save_settings(self):
        fp = os.path.join(self.get_data_dir(), "settings.json")
        json.dump(asdict(self.settings), open(fp, "w", encoding="utf-8"), indent=2)

    def load_stats(self):
        fp = os.path.join(self.get_data_dir(), "stats.json")
        if os.path.exists(fp):
            try:
                data = json.load(open(fp, encoding="utf-8"))
                return [DayStats(**d) for d in data]
            except Exception:
                pass
        return []

    def save_stats(self):
        fp = os.path.join(self.get_data_dir(), "stats.json")
        json.dump(
            [asdict(s) for s in self.stats],
            open(fp, "w", encoding="utf-8"),
            indent=2,
        )

    def _today_stat(self):
        today = datetime.now().strftime("%Y-%m-%d")
        for s in self.stats:
            if s.date == today:
                return s
        s = DayStats(date=today)
        self.stats.append(s)
        return s

    # ── UI ───────────────────────────────────────────────────────

    def _build_ui(self):
        # header
        header = tk.Frame(self.root, bg=self.COLORS["work"], height=120)
        header.pack(fill="x")
        header.pack_propagate(False)

        tk.Label(
            header,
            text="🍅 番茄钟",
            font=("Segoe UI", 22, "bold"),
            bg=self.COLORS["work"],
            fg="white",
        ).pack(pady=(20, 0))

        self.status_label = tk.Label(
            header,
            text="点击开始专注",
            font=("Segoe UI", 11),
            bg=self.COLORS["work"],
            fg="white",
        )
        self.status_label.pack()

        # timer display
        self.timer_canvas = tk.Canvas(
            self.root, width=260, height=260, bg=self.COLORS["bg"], highlightthickness=0
        )
        self.timer_canvas.pack(pady=(30, 0))

        self.time_text = self.timer_canvas.create_text(
            130, 120, text="25:00", font=("Segoe UI", 48, "bold"), fill=self.COLORS["text"]
        )
        self.state_text = self.timer_canvas.create_text(
            130, 160, text="", font=("Segoe UI", 12), fill=self.COLORS["text_secondary"]
        )

        # progress arc ring (drawn in update_display)
        self.arc_id = None

        # controls
        controls = tk.Frame(self.root, bg=self.COLORS["bg"])
        controls.pack(pady=20)

        btn_style = {"font": ("Segoe UI", 11), "bd": 0, "cursor": "hand2", "width": 8, "pady": 6}

        self.start_btn = tk.Button(
            controls, text="▶ 开始", bg=self.COLORS["accent"], fg="white",
            command=self.toggle_start, **btn_style
        )
        self.start_btn.pack(side="left", padx=4)

        self.pause_btn = tk.Button(
            controls, text="⏸ 暂停", bg="#95a5a6", fg="white",
            command=self.toggle_pause, state="disabled", **btn_style
        )
        self.pause_btn.pack(side="left", padx=4)

        self.reset_btn = tk.Button(
            controls, text="⏹ 重置", bg="#95a5a6", fg="white",
            command=self.reset, state="disabled", **btn_style
        )
        self.reset_btn.pack(side="left", padx=4)

        # session count
        self.count_frame = tk.Frame(self.root, bg=self.COLORS["bg"])
        self.count_frame.pack()

        self.count_label = tk.Label(
            self.count_frame,
            text="今日已完成: 0 个番茄",
            font=("Segoe UI", 11),
            bg=self.COLORS["bg"],
            fg=self.COLORS["text"],
        )
        self.count_label.pack()

        self.minutes_label = tk.Label(
            self.count_frame,
            text="专注时长: 0 分钟",
            font=("Segoe UI", 10),
            bg=self.COLORS["bg"],
            fg=self.COLORS["text_secondary"],
        )
        self.minutes_label.pack()

        # settings button
        self.settings_btn = tk.Button(
            self.root,
            text="⚙ 设置",
            font=("Segoe UI", 10),
            bg=self.COLORS["card"],
            fg=self.COLORS["text"],
            bd=0,
            cursor="hand2",
            command=self.open_settings,
            pady=4,
        )
        self.settings_btn.pack(pady=5)

    # ── drawing ──────────────────────────────────────────────────

    def _draw_progress_arc(self, pct):
        """Draw a circular progress arc.  pct: 0.0 ~ 1.0 """
        self.timer_canvas.delete("arc")
        w, h = 260, 260
        cx, cy, r = 130, 118, 100

        color = self.COLORS.get(
            self.state.replace(" ", "_") if self.state in ("short_break", "long_break") else self.state,
            self.COLORS["work"],
        )

        if pct >= 1:
            self.timer_canvas.create_oval(
                cx - r, cy - r, cx + r, cy + r,
                outline=color, width=6, tags="arc",
            )
            return

        # draw partial arc
        x0, y0 = cx - r, cy - r
        x1, y1 = cx + r, cy + r

        angle = int(360 * pct)
        self.timer_canvas.create_arc(
            x0, y0, x1, y1,
            start=90, extent=-angle,
            outline=color, width=6, style="arc", tags="arc",
        )

    # ── core logic ───────────────────────────────────────────────

    def update_display(self):
        m, s = divmod(self.time_left, 60)
        self.timer_canvas.itemconfig(self.time_text, text=f"{m:02d}:{s:02d}")

        state_map = {
            "idle": "准备就绪",
            "work": "专注中",
            "short_break": "短休息",
            "long_break": "长休息",
        }
        self.timer_canvas.itemconfig(
            self.state_text, text=state_map.get(self.state, "")
        )

        total = self._current_total_time()
        pct = 1 - (self.time_left / total) if total > 0 else 0
        self._draw_progress_arc(pct)

    def _current_total_time(self):
        if self.state == "work":
            return self.settings.work_minutes * 60
        elif self.state == "short_break":
            return self.settings.short_break_minutes * 60
        elif self.state == "long_break":
            return self.settings.long_break_minutes * 60
        return 1

    def toggle_start(self):
        if self.state == "idle":
            self.start_work()
        elif self.state in ("short_break", "long_break"):
            if not self.running:
                self.running = True
                self.paused = False
                self.pause_btn.config(text="⏸ 暂停", state="normal")
                self.reset_btn.config(state="normal")
                self.start_btn.config(state="disabled")
                self._tick()
        else:
            self.start_work()

    def start_work(self):
        self.state = "work"
        self.time_left = self.settings.work_minutes * 60
        self.running = True
        self.paused = False
        self.pause_btn.config(text="⏸ 暂停", state="normal")
        self.reset_btn.config(state="normal")
        self.start_btn.config(state="disabled")
        self._update_header_color("work")
        self.status_label.config(text="保持专注！")
        self._tick()

    def toggle_pause(self):
        if not self.running:
            return
        self.paused = not self.paused
        self.pause_btn.config(text="▶ 继续" if self.paused else "⏸ 暂停")
        if not self.paused:
            self._tick()

    def reset(self):
        self.running = False
        self.paused = False
        self.state = "idle"
        self.time_left = self.settings.work_minutes * 60
        self.pause_btn.config(text="⏸ 暂停", state="disabled")
        self.reset_btn.config(state="disabled")
        self.start_btn.config(state="normal", text="▶ 开始")
        self._update_header_color("work")
        self.status_label.config(text="点击开始专注")
        self.update_display()

    def _tick(self):
        if not self.running or self.paused:
            return

        if self.time_left > 0:
            self.time_left -= 1
            self.update_display()
            self.root.after(1000, self._tick)
        else:
            self._on_timer_complete()

    def _on_timer_complete(self):
        self.running = False

        if self.settings.sound_enabled:
            self._play_sound()

        if self.state == "work":
            self.pomodoro_count += 1
            stat = self._today_stat()
            stat.pomodoros += 1
            stat.total_focus_minutes += self.settings.work_minutes
            self.save_stats()
            self._update_stats_display()

            self._show_notification("🎉 专注完成！", f"已完成 {self.pomodoro_count} 个番茄")

            if self.pomodoro_count % self.settings.long_break_interval == 0:
                self.state = "long_break"
                self.time_left = self.settings.long_break_minutes * 60
                self._update_header_color("long_break")
                self.status_label.config(text="长休息时间 ☕")
                self._show_notification("☕ 长休息", f"休息 {self.settings.long_break_minutes} 分钟")
            else:
                self.state = "short_break"
                self.time_left = self.settings.short_break_minutes * 60
                self._update_header_color("short_break")
                self.status_label.config(text="短休息时间 🍃")
                self._show_notification("🍃 短休息", f"休息 {self.settings.short_break_minutes} 分钟")

            if self.settings.auto_start_break:
                self.running = True
                self.paused = False
                self.pause_btn.config(state="normal")
                self.reset_btn.config(state="normal")
                self.root.after(1000, self._tick)
            else:
                self.pause_btn.config(state="disabled")
                self.reset_btn.config(state="normal")
                self.start_btn.config(state="normal", text="▶ 开始休息")

        elif self.state in ("short_break", "long_break"):
            self._show_notification("⏰ 休息结束", "该开始下一个番茄了！")
            self.status_label.config(text="休息结束")

            if self.settings.auto_start_work:
                self.start_work()
            else:
                self.state = "idle"
                self.time_left = self.settings.work_minutes * 60
                self._update_header_color("work")
                self.pause_btn.config(state="disabled")
                self.reset_btn.config(state="normal")
                self.start_btn.config(state="normal", text="▶ 开始专注")
                self.status_label.config(text="点击开始下一个番茄")

        self.update_display()

    def _play_sound(self):
        def _beep():
            freq, dur = 880, 300
            for _ in range(3):
                winsound.Beep(freq, dur)
                time.sleep(0.15)
        threading.Thread(target=_beep, daemon=True).start()

    def _show_notification(self, title, msg):
        try:
            from plyer import notification
            notification.notify(title=title, message=msg, app_name="番茄钟", timeout=5)
        except Exception:
            pass  # plyer not installed, silently skip

    def _update_header_color(self, state_key):
        color_map = {
            "work": self.COLORS["work"],
            "short_break": self.COLORS["short_break"],
            "long_break": self.COLORS["long_break"],
        }
        color = color_map.get(state_key, self.COLORS["work"])
        for w in self.root.winfo_children():
            if isinstance(w, tk.Frame):
                bg = w.cget("bg")
                if bg in (self.COLORS["work"], self.COLORS["short_break"], self.COLORS["long_break"]):
                    w.configure(bg=color)
                    for child in w.winfo_children():
                        try:
                            child.configure(bg=color)
                        except tk.TclError:
                            pass

    def _update_stats_display(self):
        stat = self._today_stat()
        self.count_label.config(text=f"今日已完成: {stat.pomodoros} 个番茄")
        self.minutes_label.config(text=f"专注时长: {stat.total_focus_minutes} 分钟")

    # ── settings dialog ──────────────────────────────────────────

    def open_settings(self):
        if self.running:
            messagebox.showwarning("提示", "请先暂停计时器再修改设置")
            return

        win = tk.Toplevel(self.root)
        win.title("设置")
        win.geometry("340x380")
        win.configure(bg=self.COLORS["bg"])
        win.resizable(False, False)
        win.transient(self.root)
        win.grab_set()

        # center
        win.update_idletasks()
        x = self.root.winfo_x() + (self.root.winfo_width() - 340) // 2
        y = self.root.winfo_y() + (self.root.winfo_height() - 380) // 2
        win.geometry(f"+{x}+{y}")

        fields = [
            ("专注时长 (分钟):", "work_minutes", 1, 120),
            ("短休息 (分钟):", "short_break_minutes", 1, 30),
            ("长休息 (分钟):", "long_break_minutes", 1, 60),
            ("长休息间隔 (番茄数):", "long_break_interval", 1, 10),
        ]

        vars_ = {}
        row = 0
        for label, key, min_v, max_v in fields:
            tk.Label(
                win, text=label, font=("Segoe UI", 10),
                bg=self.COLORS["bg"], fg=self.COLORS["text"],
            ).grid(row=row, column=0, sticky="w", padx=20, pady=(15 if row == 0 else 8))

            var = tk.IntVar(value=getattr(self.settings, key))
            vars_[key] = var
            tk.Spinbox(
                win, from_=min_v, to=max_v, textvariable=var,
                width=6, font=("Segoe UI", 10),
            ).grid(row=row, column=1, padx=10, pady=(15 if row == 0 else 8))
            row += 1

        # checkboxes
        auto_break_var = tk.BooleanVar(value=self.settings.auto_start_break)
        auto_work_var = tk.BooleanVar(value=self.settings.auto_start_work)
        sound_var = tk.BooleanVar(value=self.settings.sound_enabled)

        tk.Checkbutton(
            win, text="自动开始休息", variable=auto_break_var,
            bg=self.COLORS["bg"], font=("Segoe UI", 10),
        ).grid(row=row, column=0, columnspan=2, sticky="w", padx=20, pady=5)
        row += 1

        tk.Checkbutton(
            win, text="自动开始专注", variable=auto_work_var,
            bg=self.COLORS["bg"], font=("Segoe UI", 10),
        ).grid(row=row, column=0, columnspan=2, sticky="w", padx=20, pady=5)
        row += 1

        tk.Checkbutton(
            win, text="启用提示音", variable=sound_var,
            bg=self.COLORS["bg"], font=("Segoe UI", 10),
        ).grid(row=row, column=0, columnspan=2, sticky="w", padx=20, pady=5)
        row += 1

        def save():
            for key, var in vars_.items():
                setattr(self.settings, key, var.get())
            self.settings.auto_start_break = auto_break_var.get()
            self.settings.auto_start_work = auto_work_var.get()
            self.settings.sound_enabled = sound_var.get()
            self.save_settings()
            if self.state == "idle":
                self.time_left = self.settings.work_minutes * 60
                self.update_display()
            win.destroy()

        tk.Button(
            win, text="保存", command=save,
            bg=self.COLORS["accent"], fg="white",
            font=("Segoe UI", 11), bd=0, cursor="hand2",
            pady=4, width=12,
        ).grid(row=row, column=0, columnspan=2, pady=20)


if __name__ == "__main__":
    PomodoroTimer()
