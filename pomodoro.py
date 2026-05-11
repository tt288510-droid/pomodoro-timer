import tkinter as tk
from tkinter import ttk, messagebox
import time
import math
import json
import os
from pathlib import Path
import platform
import winsound

CONFIG_FILE = Path.home() / ".pomodoro_config.json"

class Settings:
    def __init__(self):
        self.work_min = 25
        self.break_min = 5
        self.long_break_min = 15
        self.sessions_before_long_break = 4
        self.always_on_top = True
        self.load()

    def load(self):
        if CONFIG_FILE.exists():
            try:
                data = json.loads(CONFIG_FILE.read_text())
                for k, v in data.items():
                    if hasattr(self, k):
                        setattr(self, k, v)
            except Exception:
                pass

    def save(self):
        CONFIG_FILE.write_text(json.dumps({
            "work_min": self.work_min,
            "break_min": self.break_min,
            "long_break_min": self.long_break_min,
            "sessions_before_long_break": self.sessions_before_long_break,
            "always_on_top": self.always_on_top,
        }, indent=2))


class CircularTimer(tk.Canvas):
    def __init__(self, parent, size=280, **kw):
        super().__init__(parent, width=size, height=size, **kw)
        self.size = size
        self.center = size // 2
        self.radius = size // 2 - 20
        self.angle = 0
        self.configure(bg="#1a1a2e", highlightthickness=0)
        self.draw_static()

    def draw_static(self):
        self.delete("all")
        cx, cy, r = self.center, self.center, self.radius
        self.create_oval(cx - r, cy - r, cx + r, cy + r,
                         outline="#2d2d5e", width=6, tags="bg")
        self.create_oval(cx - r + 12, cy - r + 12, cx + r - 12, cy + r - 12,
                         outline="#2d2d5e", width=2, tags="bg_inner")
        self.create_text(cx, cy - 8, text="25:00",
                         font=("Helvetica", 52, "bold"),
                         fill="#e94560", tags="time")
        self.create_text(cx, cy + 42, text="WORK",
                         font=("Helvetica", 14, "bold"),
                         fill="#7b7b9e", tags="mode")
        self.create_text(cx, cy + 66, text="Session #1",
                         font=("Helvetica", 11),
                         fill="#5a5a7a", tags="session")

    def update_display(self, time_str, mode, session, progress):
        self.delete("arc", "time", "mode", "session", "glow")
        cx, cy, r = self.center, self.center, self.radius

        if progress > 0:
            self.create_oval(cx - r, cy - r, cx + r, cy + r,
                             outline="#16213e", width=6, tags="arc")
            color = "#e94560" if mode == "WORK" else "#0f3460"
            ext = 360 * progress
            self.create_arc(cx - r, cy - r, cx + r, cy + r,
                            start=90, extent=-ext,
                            outline=color, width=6,
                            style="arc", tags="arc")

        self.create_text(cx, cy - 8, text=time_str,
                         font=("Helvetica", 52, "bold"),
                         fill="#e94560" if mode == "WORK" else "#53d769",
                         tags="time")
        self.create_text(cx, cy + 42, text=mode,
                         font=("Helvetica", 14, "bold"),
                         fill="#e94560" if mode == "WORK" else "#53d769",
                         tags="mode")
        self.create_text(cx, cy + 66, text=f"Session #{session}",
                         font=("Helvetica", 11),
                         fill="#5a5a7a", tags="session")


class PomodoroApp:
    def __init__(self):
        self.settings = Settings()
        self.root = tk.Tk()
        self.root.title("🍅 Pomodoro")
        x = (self.root.winfo_screenwidth() - 340) // 2
        y = (self.root.winfo_screenheight() - 520) // 2
        self.root.geometry(f"340x520+{x}+{y}")
        self.root.configure(bg="#1a1a2e")
        self.root.resizable(False, False)
        self.root.attributes("-topmost", self.settings.always_on_top)

        self.mode = "WORK"  # WORK | BREAK | LONG_BREAK
        self.time_left = self.settings.work_min * 60
        self.total_time = self.time_left
        self.session_count = 1
        self.running = False
        self.paused = False
        self.timer_job = None

        self._build_ui()
        self._setup_keyboard()
        self._update_display()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_ui(self):
        self.root.columnconfigure(0, weight=1)
        bg = "#1a1a2e"

        # Title bar
        title_frame = tk.Frame(self.root, bg=bg)
        title_frame.grid(row=0, column=0, pady=(15, 0))
        tk.Label(title_frame, text="🍅  Pomodoro Timer",
                 font=("Helvetica", 16, "bold"),
                 fg="#e94560", bg=bg).pack()

        # Timer canvas
        self.canvas = CircularTimer(self.root, size=280)
        self.canvas.grid(row=1, column=0, pady=10)

        # Control buttons
        btn_frame = tk.Frame(self.root, bg=bg)
        btn_frame.grid(row=2, column=0, pady=(5, 0))

        self.start_btn = self._btn(btn_frame, "▶  Start", self._toggle, "#53d769")
        self.start_btn.pack(side=tk.LEFT, padx=4)

        self.reset_btn = self._btn(btn_frame, "↺  Reset", self._reset, "#e9c46a")
        self.reset_btn.pack(side=tk.LEFT, padx=4)

        self.skip_btn = self._btn(btn_frame, "⏭  Skip", self._skip, "#e76f51")
        self.skip_btn.pack(side=tk.LEFT, padx=4)

        # Settings button
        self.settings_btn = self._btn(btn_frame, "⚙", self._open_settings, "#7b7b9e", w=40)
        self.settings_btn.pack(side=tk.LEFT, padx=4)

        # Status bar
        self.status_bar = tk.Label(self.root, text="Ready to focus",
                                    font=("Helvetica", 10),
                                    fg="#5a5a7a", bg=bg)
        self.status_bar.grid(row=3, column=0, pady=(8, 15))

    def _btn(self, parent, text, cmd, color, w=90):
        return tk.Button(parent, text=text, command=cmd,
                         font=("Helvetica", 11, "bold"),
                         bg="#16213e", fg=color,
                         activebackground="#0f3460", activeforeground=color,
                         bd=0, padx=8, pady=6, width=w // 10,
                         cursor="hand2")

    def _setup_keyboard(self):
        self.root.bind("<space>", lambda e: self._toggle())
        self.root.bind("<r>", lambda e: self._reset())
        self.root.bind("<Escape>", lambda e: self.root.destroy())

    def _format_time(self, seconds):
        m, s = divmod(int(seconds), 60)
        return f"{m:02d}:{s:02d}"

    def _update_display(self):
        progress = 1 - (self.time_left / self.total_time) if self.total_time > 0 else 0
        mode_label = {"WORK": "WORK", "BREAK": "BREAK", "LONG_BREAK": "LONG BREAK"}[self.mode]
        self.canvas.update_display(
            self._format_time(self.time_left),
            mode_label,
            self.session_count,
            progress
        )
        self.root.title(f"{'▶ ' if self.running and not self.paused else '⏸ ' if self.paused else ''}"
                        f"{self._format_time(self.time_left)} - 🍅 Pomodoro")

    def _toggle(self):
        if not self.running:
            self.running = True
            self.paused = False
            self.start_btn.config(text="⏸  Pause", fg="#e9c46a")
            self.status_bar.config(text="Focus time! 🎯")
            self._tick()
        elif self.paused:
            self.paused = False
            self.start_btn.config(text="⏸  Pause", fg="#e9c46a")
            self.status_bar.config(text="Resumed 💪")
            self._tick()
        else:
            self.paused = True
            self.start_btn.config(text="▶  Resume", fg="#53d769")
            self.status_bar.config(text="Paused ⏸")
            if self.timer_job:
                self.root.after_cancel(self.timer_job)
                self.timer_job = None

    def _tick(self):
        if not self.running or self.paused:
            return
        if self.time_left <= 0:
            self._timer_complete()
            return

        self.time_left -= 1
        self._update_display()
        self.timer_job = self.root.after(1000, self._tick)

    def _timer_complete(self):
        self.running = False
        self.paused = False
        self.start_btn.config(text="▶  Start", fg="#53d769")
        try:
            winsound.PlaySound("SystemExclamation", winsound.SND_ALIAS | winsound.SND_ASYNC)
        except Exception:
            pass

        if self.mode == "WORK":
            self._notify("Work session complete! 🎉", "Time for a break!")
            self.session_count += 1
            if (self.session_count - 1) % self.settings.sessions_before_long_break == 0:
                self.mode = "LONG_BREAK"
                minutes = self.settings.long_break_min
            else:
                self.mode = "BREAK"
                minutes = self.settings.break_min
        else:
            self._notify("Break over! ⏰", "Time to focus!")
            self.mode = "WORK"
            minutes = self.settings.work_min

        self.time_left = minutes * 60
        self.total_time = self.time_left
        self._update_display()
        self.status_bar.config(
            text=f"{'Long break' if self.mode == 'LONG_BREAK' else self.mode.title()} - {minutes} min"
        )

    def _reset(self):
        if self.timer_job:
            self.root.after_cancel(self.timer_job)
            self.timer_job = None
        self.running = False
        self.paused = False
        self.start_btn.config(text="▶  Start", fg="#53d769")
        self.mode = "WORK"
        self.time_left = self.settings.work_min * 60
        self.total_time = self.time_left
        self.session_count = 1
        self._update_display()
        self.status_bar.config(text="Reset 🔄")

    def _skip(self):
        if messagebox.askyesno("Skip", f"Skip current {self.mode.lower()} session?"):
            self.time_left = 0
            if self.timer_job:
                self.root.after_cancel(self.timer_job)
                self.timer_job = None
            self._timer_complete()

    def _notify(self, title, message):
        system = platform.system()
        try:
            if system == "Windows":
                from plyer import notification
                notification.notify(title=title, message=message, timeout=5)
            elif system == "Darwin":
                import subprocess
                subprocess.run(["osascript", "-e",
                    f'display notification "{message}" with title "{title}"'])
            else:
                import subprocess
                subprocess.run(["notify-send", title, message])
        except Exception:
            self._flash_window(title)

    def _flash_window(self, text):
        self.status_bar.config(text=f"⚠ {text}")
        self.root.lift()
        self.root.attributes("-topmost", True)
        self.root.after(2000, lambda: self.root.attributes("-topmost",
                                                           self.settings.always_on_top))

    def _open_settings(self):
        SettingsDialog(self.root, self.settings, self._apply_settings)

    def _apply_settings(self):
        if not self.running:
            self.mode = "WORK"
            self.time_left = self.settings.work_min * 60
            self.total_time = self.time_left
            self.session_count = 1
            self._update_display()
            self.status_bar.config(text="Settings updated")
        self.root.attributes("-topmost", self.settings.always_on_top)

    def _on_close(self):
        if self.running:
            if not messagebox.askokcancel("Quit", "Timer is running. Quit anyway?"):
                return
        if self.timer_job:
            self.root.after_cancel(self.timer_job)
        self.root.destroy()

    def run(self):
        self.root.mainloop()


class SettingsDialog:
    def __init__(self, parent, settings, on_apply):
        self.settings = settings
        self.on_apply = on_apply
        self.dialog = tk.Toplevel(parent)
        self.dialog.title("Pomodoro Settings")
        self.dialog.geometry("320+{}+{}".format(
            parent.winfo_x() + 10, parent.winfo_y() + 30
        ))
        self.dialog.configure(bg="#1a1a2e")
        self.dialog.resizable(False, False)
        self.dialog.transient(parent)
        self.dialog.grab_set()

        bg = "#1a1a2e"
        fg_light = "#e0e0e0"
        fg_dim = "#7b7b9e"

        fields = [
            ("Focus (min)", "work_min", 1, 120),
            ("Short Break (min)", "break_min", 1, 60),
            ("Long Break (min)", "long_break_min", 1, 120),
            ("Sessions before long break", "sessions_before_long_break", 1, 20),
        ]

        self.entries = {}
        for i, (label, attr, minv, maxv) in enumerate(fields):
            tk.Label(self.dialog, text=label,
                     font=("Helvetica", 10), fg=fg_light, bg=bg).grid(
                row=i, column=0, sticky="w", padx=15, pady=(12, 0))
            var = tk.StringVar(value=str(getattr(settings, attr)))
            self.entries[attr] = (var, minv, maxv)
            entry = tk.Entry(self.dialog, textvariable=var,
                             font=("Helvetica", 11), width=6,
                             bg="#16213e", fg=fg_light,
                             bd=0, insertbackground=fg_light,
                             justify=tk.CENTER)
            entry.grid(row=i, column=1, padx=15, pady=(12, 0), sticky="e")

        # Always on top
        self.top_var = tk.BooleanVar(value=settings.always_on_top)
        tk.Checkbutton(self.dialog, text="Always on top",
                       variable=self.top_var,
                       font=("Helvetica", 10), fg=fg_light,
                       bg=bg, selectcolor="#16213e",
                       activebackground=bg, activeforeground=fg_light).grid(
            row=len(fields), column=0, columnspan=2, pady=(12, 0))

        # Buttons
        btn_frame = tk.Frame(self.dialog, bg=bg)
        btn_frame.grid(row=len(fields) + 1, column=0, columnspan=2,
                       pady=(15, 12))

        tk.Button(btn_frame, text="Save", command=self._save,
                  font=("Helvetica", 10, "bold"),
                  bg="#e94560", fg="white",
                  activebackground="#c73e54", activeforeground="white",
                  bd=0, padx=20, pady=4, cursor="hand2").pack(
            side=tk.LEFT, padx=5)
        tk.Button(btn_frame, text="Cancel", command=self.dialog.destroy,
                  font=("Helvetica", 10),
                  bg="#16213e", fg=fg_dim,
                  activebackground="#0f3460", activeforeground=fg_dim,
                  bd=0, padx=15, pady=4, cursor="hand2").pack(
            side=tk.LEFT, padx=5)

    def _save(self):
        for attr, (var, minv, maxv) in self.entries.items():
            try:
                val = int(var.get())
                val = max(minv, min(maxv, val))
                setattr(self.settings, attr, val)
            except ValueError:
                pass
        self.settings.always_on_top = self.top_var.get()
        self.settings.save()
        self.on_apply()
        self.dialog.destroy()


def main():
    app = PomodoroApp()
    app.run()


if __name__ == "__main__":
    main()
