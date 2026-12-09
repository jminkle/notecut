#!/usr/bin/env python3
"""Big on-screen interview timer.

Keys:  Space = start / pause    R = reset    T = toggle count-up / count-down
       Up / Down = +/- 1 minute of total time    F = full screen    Esc / Q = quit
The digits scale with the window. Always stays on top.
"""
import time
import tkinter as tk

TOTAL = 15 * 60          # interview length in seconds
WARN = 9 * 60            # elapsed time when the clock turns yellow (start Colbert)
DANGER = 13 * 60 + 30    # elapsed time when it turns red (wrap up)

# (elapsed seconds, label) from the interview plan in questions.md
PLAN = [
    (0, 'Hello / how are you / tired'),
    (90, 'First-plant memory'),
    (180, 'You said you are an AI'),
    (300, 'Plant patience: what AIs do'),
    (390, 'A bunch of yous / party'),
    (510, 'Colbert lead-in'),
    (540, 'COLBERT QUESTIONERT'),
    (810, 'WRAP UP'),
    (900, 'TIME'),
]

BG = '#111111'
COLORS = {'ok': '#e8e8e8', 'warn': '#ffcc33', 'danger': '#ff4040', 'paused': '#777777'}


class BigClock:
    def __init__(self, root):
        self.root = root
        self.total = TOTAL
        self.elapsed = 0.0
        self.started_at = None      # time.monotonic() when last started, None if paused
        self.countdown = True

        root.title('Interview Timer')
        root.configure(bg=BG)
        root.geometry('900x420')
        root.attributes('-topmost', True)

        self.time_lbl = tk.Label(root, text='', bg=BG, fg=COLORS['paused'], font=('Helvetica', 200, 'bold'))
        self.time_lbl.pack(expand=True, fill='both')
        self.seg_lbl = tk.Label(root, text='', bg=BG, fg='#aaaaaa', font=('Helvetica', 36))
        self.seg_lbl.pack(fill='x')
        self.help_lbl = tk.Label(root, text='Space start/pause   R reset   T up/down   ↑↓ ±1 min   F full screen',
                                 bg=BG, fg='#555555', font=('Helvetica', 14))
        self.help_lbl.pack(fill='x', pady=(0, 8))

        root.bind('<space>', lambda e: self.toggle())
        root.bind('<Key-r>', lambda e: self.reset())
        root.bind('<Key-t>', lambda e: self.flip_mode())
        root.bind('<Up>', lambda e: self.adjust(60))
        root.bind('<Down>', lambda e: self.adjust(-60))
        root.bind('<Key-f>', lambda e: root.attributes('-fullscreen', not root.attributes('-fullscreen')))
        root.bind('<Escape>', lambda e: root.destroy())
        root.bind('<Key-q>', lambda e: root.destroy())
        root.bind('<Configure>', lambda e: self.resize())
        self.time_lbl.bind('<Button-1>', lambda e: self.toggle())

        self.tick()

    def now_elapsed(self):
        if self.started_at is None:
            return self.elapsed
        return self.elapsed + time.monotonic() - self.started_at

    def toggle(self):
        if self.started_at is None:
            self.started_at = time.monotonic()
        else:
            self.elapsed = self.now_elapsed()
            self.started_at = None

    def reset(self):
        self.elapsed = 0.0
        self.started_at = None

    def flip_mode(self):
        self.countdown = not self.countdown

    def adjust(self, secs):
        self.total = max(60, self.total + secs)

    def resize(self):
        w = self.root.winfo_width()
        h = self.root.winfo_height()
        size = max(24, min(int(w / 3.3), int(h / 1.9)))
        self.time_lbl.config(font=('Helvetica', size, 'bold'))
        self.seg_lbl.config(font=('Helvetica', max(14, size // 5)))

    def tick(self):
        e = self.now_elapsed()
        shown = self.total - e if self.countdown else e
        neg = shown < 0
        s = int(abs(shown)) if not self.countdown else int(abs(shown) + (0 if neg else 0.999))
        txt = f"{'-' if neg else ''}{s // 60}:{s % 60:02d}"

        if self.started_at is None and e == 0:
            color = COLORS['paused']
        elif e >= DANGER or neg:
            color = COLORS['danger']
        elif e >= WARN:
            color = COLORS['warn']
        else:
            color = COLORS['ok']
        if self.started_at is None and e > 0:
            txt += ' ❚❚'
            color = COLORS['paused']

        # current section and time to the next one
        cur = [p for p in PLAN if p[0] <= e][-1]
        nxt = next((p for p in PLAN if p[0] > e), None)
        seg = cur[1]
        if nxt:
            left = int(nxt[0] - e)
            seg += f'   →  {nxt[1]} in {left // 60}:{left % 60:02d}'

        self.time_lbl.config(text=txt, fg=color)
        self.seg_lbl.config(text=seg)
        self.root.after(100, self.tick)


if __name__ == '__main__':
    root = tk.Tk()
    BigClock(root)
    root.mainloop()
