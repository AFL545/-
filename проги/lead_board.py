import csv, json, math, os, sys, threading, time, tkinter as tk, webbrowser
from tkinter import filedialog, messagebox

import requests
from bs4 import BeautifulSoup

BG, BG_HEADER, BG_COL, BG_CARD = "#0b0e15", "#11151f", "#151a26", "#1c2331"
BG_CARD_SH, BG_HOVER, BG_FIELD = "#0a0d15", "#273246", "#1b2232"
GOLD, GOLD_DIM, GOLD_GLOW = "#d8a94e", "#a8843c", "#f4d488"
GREEN, RED, BLUE = "#5cb85c", "#d64541", "#4f8cff"
TEXT, TEXT_DIM, BORDER = "#e3e6ee", "#828a9c", "#2a3244"
FONT, FONT_BOLD = "Segoe UI", "Segoe UI Semibold"

STATUSES = [
    ("Новый", "#8a91a0", "🆕 НОВЫЙ"),
    ("Позвонил", GOLD, "📞 ЗВОНИЛ"),
    ("Переговоры", BLUE, "💬 ПЕРЕГОВОРЫ"),
    ("Согласился", GREEN, "🤝 СОГЛАСИЛСЯ"),
    ("Отказ", RED, "🚫 ОТКАЗ"),
]
STATUS_NAMES = [s[0] for s in STATUSES]
STATUS_COLORS = {s[0]: s[1] for s in STATUSES}

DATA_FILE = os.path.join(os.path.dirname(os.path.abspath(sys.argv[0])), "deals.json")
HEADERS_HTTP = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml",
}


def hex_to_rgb(c):
    c = c.lstrip("#")
    return tuple(int(c[i:i+2], 16) for i in (0, 2, 4))


def mix(c1, c2, t):
    a, b = hex_to_rgb(c1), hex_to_rgb(c2)
    return "#%02x%02x%02x" % tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def round_rect(canvas, x1, y1, x2, y2, r, **kw):
    pts = [x1+r, y1, x2-r, y1, x2, y1, x2, y1+r, x2, y2-r, x2, y2,
           x2-r, y2, x1+r, y2, x1, y2, x1, y2-r, x1, y1+r, x1, y1]
    return canvas.create_polygon(pts, smooth=True, **kw)


def gradient_rect(canvas, x1, y1, x2, y2, c1, c2, steps=40):
    canvas.delete("grad")
    for i in range(steps):
        t = i / steps
        y = y1 + (y2 - y1) * t
        canvas.create_rectangle(x1, y, x2, y + (y2 - y1) / steps + 2,
                                fill=mix(c1, c2, t), outline="", width=0, tags="grad")


def hover_button(btn, normal_bg, hover_bg, normal_fg="#ffffff"):
    btn.config(bg=normal_bg, fg=normal_fg, relief="flat", bd=0, cursor="hand2")
    btn.bind("<Enter>", lambda e: btn.config(bg=hover_bg))
    btn.bind("<Leave>", lambda e: btn.config(bg=normal_bg))
    return btn


def fetch_org_name(url):
    try:
        r = requests.get(url, headers=HEADERS_HTTP, timeout=8)
        soup = BeautifulSoup(r.text[:200_000], "html.parser")
        for tag in soup.find_all("meta", attrs={"property": "og:title"}):
            if tag.get("content", "").strip():
                return tag["content"].strip()[:80]
        t = soup.find("title")
        if t:
            name = t.get_text(strip=True)
            for sep in (" — 2ГИС", "— 2GIS", " | 2ГИС", " | 2GIS"):
                name = name.replace(sep, "")
            return name[:80]
    except Exception:
        pass
    return ""


class RoundEntry(tk.Canvas):
    def __init__(self, master, placeholder, width=None, var=None, font_size=10):
        super().__init__(master, bg=BG, highlightthickness=0, height=42)
        if width:
            self.config(width=width)
        self.entry = tk.Entry(self, bg=BG_FIELD, fg=TEXT, relief="flat", bd=0,
                              insertbackground=GOLD, font=(FONT, font_size))
        if var:
            self.entry.config(textvariable=var)
        self._ew = self.create_window((16, 21), window=self.entry, anchor="w")
        self._ph = self.create_text(18, 21, text=placeholder, anchor="w",
                                    fill=TEXT_DIM, font=(FONT, font_size))
        self.bind("<Configure>", self._on_conf)
        self.entry.bind("<FocusIn>", self._on_focus)
        self.entry.bind("<FocusOut>", self._on_blur)
        self.bind("<Button-1>", lambda e: self.entry.focus_set())

    def _on_conf(self, e):
        self.delete("bg")
        round_rect(self, 1, 1, e.width - 1, 41, 12,
                   fill=BG_FIELD, outline=BORDER, width=1.2, tags="bg")
        self.tag_lower("bg")
        self.itemconfig(self._ew, width=max(e.width - 34, 40))

    def _on_focus(self, _e):
        self.itemconfig(self._ph, state="hidden")
        for item in self.find_withtag("bg"):
            self.itemconfig(item, outline=GOLD_DIM, width=1.6)

    def _on_blur(self, _e):
        if not self.entry.get():
            self.itemconfig(self._ph, state="normal")
        for item in self.find_withtag("bg"):
            self.itemconfig(item, outline=BORDER, width=1.2)

    def get(self):
        return self.entry.get()

    def clear(self):
        self.entry.delete(0, "end")
        self.itemconfig(self._ph, state="normal")


class ScrollColumn(tk.Frame):
    def __init__(self, master):
        super().__init__(master, bg=BG)
        self.status_name = None
        self.canvas = tk.Canvas(self, bg=BG, highlightthickness=0, bd=0)
        self.inner = tk.Frame(self.canvas, bg=BG_COL)
        self.inner.bind("<Configure>", lambda e: self.canvas.configure(
            scrollregion=self.canvas.bbox("all")))
        self._win = self.canvas.create_window((7, 7), window=self.inner, anchor="nw")
        self.canvas.bind("<Configure>", self._on_conf)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Enter>", lambda e: self.canvas.bind_all("<MouseWheel>", self._wheel))
        self.canvas.bind("<Leave>", lambda e: self.canvas.unbind_all("<MouseWheel>"))

    def _on_conf(self, e):
        self.canvas.delete("bg")
        round_rect(self.canvas, 3, 5, e.width - 1, e.height - 3, 14,
                   fill=BG_CARD_SH, outline="", width=0, tags="bg")
        round_rect(self.canvas, 1, 1, e.width - 3, e.height - 5, 14,
                   fill=BG_COL, outline=BORDER, width=1, tags="colbg")
        self.canvas.tag_lower("bg")
        self.canvas.itemconfig(self._win, width=max(e.width - 18, 60))

    def _wheel(self, event):
        self.canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

    def flash(self, color, step=0):
        if step > 8:
            self.canvas.itemconfig("colbg", outline=BORDER, width=1)
            return
        k = math.sin(step / 8 * math.pi)
        self.canvas.itemconfig("colbg", outline=mix(BORDER, color, k), width=1 + 1.4 * k)
        self.after(45, lambda: self.flash(color, step + 1))

    def sparkle_burst(self, color=GOLD):
        self.update_idletasks()
        w, h = self.winfo_width(), min(self.winfo_height(), 320)
        if w < 30:
            return
        win = tk.Toplevel(self)
        win.overrideredirect(True)
        win.attributes("-topmost", True)
        try:
            win.attributes("-transparentcolor", BG)
        except Exception:
            pass
        win.geometry(f"{w}x{h}+{self.winfo_rootx()}+{self.winfo_rooty()}")
        c = tk.Canvas(win, bg=BG, highlightthickness=0, bd=0)
        c.pack(fill="both", expand=True)
        parts = [c.create_oval(8 + (i * 53) % max(w - 16, 40), 24 + (i * 29) % max(h - 48, 40),
                               10 + (i * 53) % max(w - 16, 40) + (i % 3),
                               26 + (i * 29) % max(h - 48, 40) + (i % 3),
                               fill=color, outline="", width=0) for i in range(16)]
        self._animate_burst(win, c, parts, 0)

    def _animate_burst(self, win, canvas, parts, step):
        if step >= 16 or not win.winfo_exists():
            if win.winfo_exists():
                win.destroy()
            return
        t = step / 16
        for i, p in enumerate(parts):
            canvas.move(p, (i % 3) - 1, -4)
            canvas.itemconfig(p, fill=mix(GOLD, BG, t))
        win.after(40, lambda: self._animate_burst(win, canvas, parts, step + 1))


class Card(tk.Canvas):
    def __init__(self, master, lead, app, w=208, h=108):
        super().__init__(master, width=w, height=h, bg=BG_COL, highlightthickness=0)
        self.lead, self.app = lead, app
        color = STATUS_COLORS[lead["status"]]
        self._dragging, self._moved, self._ghost = False, False, None
        self._drag_start = (0, 0)

        self.shadow = round_rect(self, 5, 6, w - 1, h + 2, 12, fill=BG_CARD_SH, outline="", width=0)
        self.rect = round_rect(self, 2, 2, w - 2, h - 2, 12, fill=BG_CARD, outline=BORDER, width=1.2)
        self.tag_lower(self.shadow)
        round_rect(self, 4, 8, 9, h - 8, 3, fill=color, outline="", width=0)

        cx = 18
        self.create_text(cx, 12, anchor="nw", text=lead["name"], fill=TEXT,
                         font=(FONT_BOLD, 9), width=w - 34, tags="cardbody")
        y = 42
        url = lead.get("url", "")
        if url:
            self.create_text(cx, y, anchor="nw", text=url.replace("https://", "").replace("http://", "")[:34],
                             fill=GOLD_DIM, font=(FONT, 7), tags="cardbody")
            y += 13
        info = []
        if lead.get("phone"):
            info.append("☎ " + lead["phone"])
        if lead.get("price"):
            info.append("💰 " + lead["price"])
        if info:
            self.create_text(cx, y, anchor="nw", text=" · ".join(info),
                             fill=TEXT_DIM, font=(FONT, 7), tags="cardbody")
            y += 13
        if lead.get("notes"):
            self.create_text(cx, y, anchor="nw", text="✎ " + lead["notes"][:64],
                             fill="#9aa3b8", font=(FONT, 7), width=w - 34, tags="cardbody")

        btns = [("✏", lambda: app.edit_lead(lead))]
        if url:
            btns.append(("🌐", lambda: webbrowser.open(url)))
        btns.append(("🗑", lambda: app.delete_lead(lead)))
        x = cx
        for i, (emo, cmd) in enumerate(btns):
            tag = f"btn{i}"
            self.create_text(x, h - 17, anchor="w", text=emo, fill=TEXT_DIM, font=(FONT, 10), tags=tag)
            self.tag_bind(tag, "<Button-1>", lambda e, c=cmd: c())
            self.tag_bind(tag, "<Enter>", lambda e, t=tag: self.itemconfig(t, fill=GOLD))
            self.tag_bind(tag, "<Leave>", lambda e, t=tag: self.itemconfig(t, fill=TEXT_DIM))
            x += 27

        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<Button-1>", self._on_press)
        self.bind("<B1-Motion>", self._on_motion)
        self.bind("<ButtonRelease-1>", self._on_release)
        self.bind("<Double-1>", lambda e: app.edit_lead(lead))

    def animate_in(self, delay=0):
        self.after(delay, self._anim_in)

    def _anim_in(self, step=0):
        t = step / 8
        self.itemconfig(self.rect, outline=mix(GOLD, BORDER, t), width=1.2 + 1.6 * (1 - t))
        self.move("all", 0, -8 if step == 0 else 1)
        if step < 8:
            self.after(35, lambda: self._anim_in(step + 1))
        else:
            self.itemconfig(self.rect, outline=BORDER, width=1.2)
            self.move("all", 0, 1)

    def _on_enter(self, _e):
        if not self._dragging:
            self.itemconfig(self.rect, outline=GOLD, width=1.8)
            self.itemconfig(self.shadow, fill=GOLD_DIM)

    def _on_leave(self, _e):
        if not self._dragging:
            self.itemconfig(self.rect, outline=BORDER, width=1.2)
            self.itemconfig(self.shadow, fill=BG_CARD_SH)

    def _on_press(self, e):
        if any(str(t).startswith("btn") for t in (self.gettags("current") or [])):
            return
        self._dragging, self._moved, self._drag_start = True, False, (e.x_root, e.y_root)

    def _on_motion(self, e):
        if not self._dragging:
            return
        dx, dy = e.x_root - self._drag_start[0], e.y_root - self._drag_start[1]
        if not self._moved and abs(dx) + abs(dy) < 6:
            return
        self._moved = True
        if self._ghost is None:
            self._make_ghost()
        self._ghost.geometry(f"+{e.x_root + 12}+{e.y_root + 12}")

    def _make_ghost(self):
        self._ghost = tk.Toplevel(self)
        self._ghost.overrideredirect(True)
        self._ghost.attributes("-topmost", True)
        frame = tk.Frame(self._ghost, bg=STATUS_COLORS[self.lead["status"]])
        frame.pack(padx=2, pady=2)
        lbl = tk.Label(frame, text=self.lead["name"][:32], bg=BG_CARD, fg=GOLD,
                       font=(FONT_BOLD, 9), padx=12, pady=7)
        lbl.pack(fill="both", expand=True)
        self._pulse_ghost(lbl, 0)
        for it in self.find_withtag("cardbody"):
            self.itemconfig(it, fill="#4a5164")

    def _pulse_ghost(self, lbl, step):
        if self._ghost is None or not self._ghost.winfo_exists():
            return
        k = (math.sin(step * 0.25) + 1) / 2
        lbl.config(fg=mix(GOLD, GOLD_GLOW, k))
        self._ghost.after(50, lambda: self._pulse_ghost(lbl, step + 1))

    def _on_release(self, e):
        if self._ghost is not None:
            self._ghost.destroy()
            self._ghost = None
        if self._dragging and self._moved:
            self._dragging = False
            target = self._column_at(e.x_root, e.y_root)
            if target and target != self.lead["status"]:
                self.app.move_to(self.lead, target)
            else:
                self._restore()
        else:
            self._dragging = False
            self._restore()

    def _restore(self):
        for it in self.find_withtag("cardbody"):
            self.itemconfig(it, fill=None)

    def _column_at(self, x, y):
        w = self.winfo_containing(x, y)
        while w is not None:
            if isinstance(w, ScrollColumn) and w.status_name:
                return w.status_name
            w = getattr(w, "master", None)
        return None


class LeadBoard(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("◆ Lead Board — сделки по продаже сайтов")
        self.geometry("1280x720")
        self.minsize(1200, 660)
        self.configure(bg=BG)
        self.leads, self.filter_text, self._shimmer_pos = [], "", 0.0
        self.load_data()
        self._build_header()
        self._build_addbar()
        self._build_board()
        self._build_footer()
        self.refresh()
        self._animate()

    def load_data(self):
        if os.path.exists(DATA_FILE):
            try:
                with open(DATA_FILE, encoding="utf-8") as f:
                    self.leads = json.load(f)
            except Exception:
                self.leads = []

    def save_data(self):
        with open(DATA_FILE, "w", encoding="utf-8") as f:
            json.dump(self.leads, f, ensure_ascii=False, indent=1)

    def _counts(self):
        return {s: sum(1 for l in self.leads if l["status"] == s) for s in STATUS_NAMES}

    def _button(self, parent, text, command, primary=False, small=False):
        btn = tk.Button(parent, text=text, command=command,
                        font=(FONT, 9 if small else 10),
                        padx=10 if small else 14, pady=3 if small else 7)
        if primary:
            hover_button(btn, GOLD, GOLD_GLOW, normal_fg="#1a1308")
            btn.config(highlightbackground=GOLD_DIM, highlightthickness=1, highlightcolor=GOLD_DIM)
        else:
            hover_button(btn, BG_FIELD, BG_HOVER)
        return btn

    def _build_header(self):
        self.header = tk.Canvas(self, height=74, bg=BG, highlightthickness=0)
        self.header.pack(fill="x")
        self.header.bind("<Configure>", self._draw_header)
        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", lambda *_: self._set_filter())
        RoundEntry(self.header, "🔍 поиск по сделкам", width=260,
                   var=self.search_var, font_size=9).place(relx=1.0, x=-260, rely=0.52, anchor="e")

    def _draw_header(self, _e=None):
        c, w = self.header, self.header.winfo_width()
        gradient_rect(c, 0, 0, w, 74, BG, BG_HEADER, steps=30)
        c.tag_lower("grad")
        c.delete("title")
        c.create_text(26, 18, anchor="nw", text="◆ Lead Board", fill=GOLD,
                      font=(FONT_BOLD, 18), tags="title")
        c.create_text(26, 48, anchor="nw", text="доска сделок · продажа сайтов-визиток",
                      fill=TEXT_DIM, font=(FONT, 9), tags="title")
        c.create_rectangle(0, 73, 120, 75, fill=GOLD_DIM, outline="", width=0, tags="title")
        c.delete("stats")
        total, counts, x = len(self.leads), self._counts(), w - 260
        for name, color, _ in STATUSES:
            seg = 200 * ((counts[name] / total) if total else 0)
            if seg > 1:
                round_rect(c, x, 14, x + seg - 2, 22, 4, fill=color, outline="", width=0, tags="stats")
            x += seg
        conv = (counts["Согласился"] / total * 100) if total else 0
        c.create_text(w - 26, 30, anchor="e", text=f"сделок: {total} · конверсия в 🤝: {conv:.0f}%",
                      fill=TEXT_DIM, font=(FONT, 9), tags="stats")

    def _set_filter(self):
        self.filter_text = self.search_var.get().strip().lower()
        self.refresh()

    def _build_addbar(self):
        bar = tk.Frame(self, bg=BG)
        bar.pack(fill="x", padx=24, pady=(12, 4))
        self.url_entry = RoundEntry(bar, "🔗 вставьте ссылку на организацию 2ГИС")
        self.url_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self.url_entry.entry.bind("<Return>", lambda e: self.add_lead())
        self.name_entry = RoundEntry(bar, "название (можно не заполнять)", width=250)
        self.name_entry.pack(side="left", padx=(0, 8))
        self._button(bar, "＋ Добавить сделку", self.add_lead, primary=True).pack(side="left")

    def _build_board(self):
        self.board = tk.Frame(self, bg=BG)
        self.board.pack(fill="both", expand=True, padx=20, pady=(10, 0))
        self.columns = {}
        for name, color, tag in STATUSES:
            colw = tk.Frame(self.board, bg=BG)
            colw.pack(side="left", fill="both", expand=True, padx=3)
            header = tk.Frame(colw, bg=BG)
            header.pack(fill="x", pady=(0, 2))
            dot = tk.Label(header, text="●", bg=BG, fg=color, font=(FONT, 10))
            dot.pack(side="left", padx=(8, 4))
            tk.Label(header, text=tag, bg=BG, fg=TEXT, font=(FONT_BOLD, 10)).pack(side="left")
            badge = tk.Canvas(header, width=34, height=20, bg=BG, highlightthickness=0)
            badge.pack(side="right", padx=8)
            round_rect(badge, 1, 1, 33, 19, 9, fill=color, outline="", width=0)
            badge.label = badge.create_text(17, 10, text="0", fill="#12151d", font=(FONT_BOLD, 9))
            tk.Frame(colw, height=2, bg=color).pack(fill="x", padx=10, pady=(0, 4))
            col = ScrollColumn(colw)
            col.pack(fill="both", expand=True)
            col.status_name = name
            self.columns[name] = {"col": col, "badge": badge, "color": color, "dot": dot}

    def _build_footer(self):
        foot = tk.Frame(self, bg=BG)
        foot.pack(fill="x", padx=24, pady=(6, 8))
        self._button(foot, "Экспорт в CSV", self.export_csv, small=True).pack(side="left")
        tk.Label(foot, text="перетаскивайте карточки мышкой · двойной клик — редактирование",
                 bg=BG, fg=TEXT_DIM, font=(FONT, 8)).pack(side="right")

    def _animate(self):
        c, w = self.header, max(self.header.winfo_width(), 100)
        self._shimmer_pos = (self._shimmer_pos + 5) % (w + 120)
        x = self._shimmer_pos - 120
        c.delete("shimmer")
        for i in range(30):
            t = i / 30
            c.create_rectangle(x + i * 4, 73, x + i * 4 + 3, 75,
                               fill=mix(BG_HEADER, GOLD, 1 - abs(t - 0.5) * 2),
                               outline="", width=0, tags="shimmer")
        k = (math.sin(self._shimmer_pos / 40) + 1) / 2
        for obj in self.columns.values():
            obj["dot"].config(fg=mix(obj["color"], TEXT_DIM, k * 0.5))
        self.after(40, self._animate)

    def pulse_badge(self, status, times=6):
        obj = self.columns.get(status)
        if not obj or times <= 0:
            return
        badge, base = obj["badge"], obj["color"]
        round_rect(badge, 1, 1, 33, 19, 9,
                   fill=mix(base, GOLD_GLOW, 0.9 if times % 2 == 0 else 0), outline="", width=0)
        badge.tag_lower("all")
        self.after(140, lambda: self.pulse_badge(status, times - 1))

    def refresh(self):
        counts = self._counts()
        for name, obj in self.columns.items():
            obj["badge"].itemconfig(obj["badge"].label, text=str(counts[name]))
            inner = obj["col"].inner
            for w in inner.winfo_children():
                w.destroy()
            leads = [l for l in self.leads
                     if l["status"] == name
                     and (not self.filter_text
                          or self.filter_text in json.dumps(l, ensure_ascii=False).lower())]
            if not leads:
                tk.Label(inner, text="— пусто —", bg=BG_COL, fg=TEXT_DIM, font=(FONT, 8)).pack(pady=16)
            for lead in leads:
                card = Card(inner, lead, self)
                card.pack(fill="x", padx=2, pady=4)
                if lead.pop("_new", False):
                    card.animate_in()
        self._draw_header()

    def add_lead(self):
        raw, name = self.url_entry.get().strip(), self.name_entry.get().strip()
        if not raw and not name:
            return
        url = raw if raw.startswith(("http://", "https://")) else ("https://" + raw if raw else "")
        title = name or (url.replace("https://", "").replace("http://", "") or "Без названия")
        lead = {"id": time.time(), "name": title, "url": url, "phone": "",
                "price": "", "status": "Новый", "notes": "", "_new": True}
        self.leads.append(lead)
        self.save_data()
        self.refresh()
        self.url_entry.clear()
        self.name_entry.clear()
        if url and not name:
            threading.Thread(target=self._autoname, args=(lead,), daemon=True).start()

    def _autoname(self, lead):
        got = fetch_org_name(lead["url"])
        if got:
            lead["name"] = got
            self.save_data()
            self.after(0, self.refresh)

    def move_to(self, lead, status):
        if status == lead["status"]:
            return
        lead["status"] = status
        self.save_data()
        self.refresh()
        obj = self.columns.get(status)
        if obj:
            obj["col"].flash(obj["color"])
            self.pulse_badge(status)
        if status == "Согласился":
            obj["col"].sparkle_burst()

    def delete_lead(self, lead):
        if messagebox.askyesno("Удалить", f"Удалить сделку «{lead['name']}»?"):
            self.leads = [l for l in self.leads if l["id"] != lead["id"]]
            self.save_data()
            self.refresh()

    def edit_lead(self, lead):
        win = tk.Toplevel(self)
        win.title(lead["name"][:40])
        win.geometry("480x560")
        win.configure(bg=BG_HEADER)
        win.transient(self)
        win.grab_set()
        head = tk.Canvas(win, height=46, bg=BG_HEADER, highlightthickness=0)
        head.pack(fill="x")
        head.bind("<Configure>", lambda e: (
            gradient_rect(head, 0, 0, e.width, 46, BG_HEADER, BG, steps=20),
            head.tag_lower("grad")))
        head.create_text(22, 14, anchor="nw", text=lead["name"], fill=GOLD,
                         font=(FONT_BOLD, 13), width=400)
        pill_wrap = tk.Frame(win, bg=BG_HEADER)
        pill_wrap.pack(fill="x", padx=22, pady=(12, 4))
        current, pills = {"status": lead["status"]}, []

        def pick(sel):
            current["status"] = sel
            for p, pname in pills:
                active = pname == sel
                p.config(bg=STATUS_COLORS[pname] if active else BG_FIELD,
                         fg="#12151d" if active else TEXT_DIM)
        for n, (name, color, tag) in enumerate(STATUSES):
            b = tk.Button(pill_wrap, text=tag, command=lambda sel=name: pick(sel),
                          cursor="hand2", relief="flat", bd=0, font=(FONT, 8),
                          padx=6, pady=4, bg=BG_FIELD, fg=TEXT_DIM,
                          activebackground=BG_FIELD, activeforeground=TEXT)
            b.grid(row=n // 3, column=n % 3, sticky="w", padx=(0, 6), pady=3)
            pills.append((b, name))
        pick(lead["status"])

        def field(label):
            tk.Label(win, text=label, bg=BG_HEADER, fg=GOLD_DIM,
                     font=(FONT, 9)).pack(anchor="w", padx=22, pady=(10, 2))

        field("Телефон")
        e_phone = tk.Entry(win, bg=BG_FIELD, fg=TEXT, relief="flat", bd=0,
                           font=(FONT, 11), insertbackground=GOLD)
        e_phone.insert(0, lead["phone"])
        e_phone.pack(fill="x", padx=22, ipady=6)

        field("Сумма сделки (например, 15 000 ₽)")
        e_price = tk.Entry(win, bg=BG_FIELD, fg=TEXT, relief="flat", bd=0,
                           font=(FONT, 11), insertbackground=GOLD)
        e_price.insert(0, lead["price"])
        e_price.pack(fill="x", padx=22, ipady=6)

        field("Заметки")
        t_notes = tk.Text(win, bg=BG_FIELD, fg=TEXT, relief="flat", bd=0,
                          font=(FONT, 10), height=5, insertbackground=GOLD,
                          wrap="word", padx=10, pady=8)
        t_notes.insert("1.0", lead["notes"])
        t_notes.pack(fill="x", padx=22)

        def save_and_close():
            lead["phone"] = e_phone.get().strip()
            lead["price"] = e_price.get().strip()
            lead["notes"] = t_notes.get("1.0", "end").strip()
            lead["status"] = current["status"]
            self.save_data()
            self.refresh()
            win.destroy()

        btns = tk.Frame(win, bg=BG_HEADER)
        btns.pack(fill="x", padx=22, pady=16)
        if lead["url"]:
            self._button(btns, "🌐 Открыть в 2ГИС", lambda: webbrowser.open(lead["url"])).pack(side="left")
        self._button(btns, "🗑 Удалить", lambda: (win.destroy(), self.delete_lead(lead))).pack(side="left", padx=(8, 0))
        self._button(btns, "Сохранить", save_and_close, primary=True).pack(side="right")

    def export_csv(self):
        if not self.leads:
            messagebox.showwarning("Пусто", "Сначала добавьте хотя бы одну сделку.")
            return
        path = filedialog.asksaveasfilename(defaultextension=".csv",
                                            initialfile="deals_export.csv",
                                            filetypes=[("CSV файлы", "*.csv")])
        if not path:
            return
        with open(path, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=["name", "url", "phone", "price", "status", "notes"])
            w.writeheader()
            for l in self.leads:
                w.writerow({k: l.get(k, "") for k in ["name", "url", "phone", "price", "status", "notes"]})
        messagebox.showinfo("Готово", f"Экспортировано в:\n{path}")


if __name__ == "__main__":
    LeadBoard().mainloop()