"""
SNACK-O-MATIC 3000  -  an interactive vending machine simulation.

Pure standard-library Python (Tkinter). No installs. Just run:
    python vending_machine.py

Features:
    - 9 stocked products with codes, prices, live stock counts, SOLD OUT states
    - Click a product OR punch its code on the keypad to select
    - Pay with CASH (insert denominations, get change) or CARD (PIN pad + auth)
    - Animated dispense into the collection tray
    - Change calculated and broken down into notes/coins
    - Cancel/refund returns inserted money
    - LCD status screen, sound effects (Windows), running sales total
    - Hidden admin panel (gear button) to restock and view takings
"""

import tkinter as tk
from tkinter import font as tkfont
import threading

# Sound is Windows-only via winsound; degrade gracefully everywhere else.
try:
    import winsound
    _HAS_SOUND = True
except ImportError:
    _HAS_SOUND = False

SOUND_ON = True

# ----------------------------------------------------------------------------
# Theme
# ----------------------------------------------------------------------------
BG        = "#0d0f14"   # window background
PANEL     = "#161a22"   # side panel
CARD      = "#1e2430"   # product card
CARD_HOV  = "#2a3242"   # product card hover
BORDER    = "#2b3342"
TEXT      = "#e7ecf5"
MUTED     = "#8a94a6"
CYAN      = "#22d3ee"
MINT      = "#34e5b8"
PINK      = "#f472b6"
AMBER     = "#ffcf5c"
RED       = "#ff5c72"
GREEN     = "#39d98a"
LCD_BG    = "#05221d"
LCD_TXT   = "#39f0c0"
KEY_BG    = "#232b39"
KEY_HOV   = "#313b4d"

CURRENCY = "₹"  # Rupee

# The card's PIN. Change this string to set a different PIN (4 digits).
CARD_PIN = "1234"
MAX_PIN_ATTEMPTS = 3   # card blocks after this many wrong tries

# Denominations available for insertion / change (descending)
DENOMS = [500, 200, 100, 50, 20, 10, 5]


def money(n):
    return f"{CURRENCY}{n}"


# ----------------------------------------------------------------------------
# Sound helpers (non-blocking so the UI never freezes)
# ----------------------------------------------------------------------------
def _play(sequence):
    if not (_HAS_SOUND and SOUND_ON):
        return

    def run():
        for freq, dur in sequence:
            try:
                winsound.Beep(int(freq), int(dur))
            except Exception:
                break

    threading.Thread(target=run, daemon=True).start()


SFX = {
    "click":    [(880, 35)],
    "select":   [(1180, 55)],
    "coin":     [(1500, 45), (1850, 45)],
    "dispense": [(660, 80), (880, 80), (1046, 140)],
    "error":    [(220, 180)],
    "approved": [(1046, 80), (1318, 130)],
    "declined": [(320, 150), (200, 200)],
    "refund":   [(1046, 60), (784, 60), (523, 90)],
}


def sfx(name):
    _play(SFX.get(name, []))


# ----------------------------------------------------------------------------
# Product model
# ----------------------------------------------------------------------------
class Product:
    def __init__(self, code, emoji, name, price, stock):
        self.code = code
        self.emoji = emoji
        self.name = name
        self.price = price
        self.stock = stock
        self.start_stock = stock

    @property
    def sold_out(self):
        return self.stock <= 0


def build_products():
    return [
        Product("11", "\U0001F964", "Cola",      40, 6),
        Product("12", "\U0001F4A7", "Water",      20, 8),
        Product("13", "\U0001F9C3", "Juice",      35, 4),
        Product("21", "\U0001F36B", "Chocolate",  30, 5),
        Product("22", "\U0001F36A", "Cookies",    25, 3),
        Product("23", "\U0001F36C", "Candy",      15, 0),   # starts SOLD OUT
        Product("31", "\U0001F37F", "Popcorn",    45, 4),
        Product("32", "\U0001F968", "Pretzel",    35, 2),
        Product("33", "☕",     "Coffee",     50, 5),
    ]


# ----------------------------------------------------------------------------
# Main application
# ----------------------------------------------------------------------------
class VendingMachine:
    def __init__(self, root):
        self.root = root
        self.products = {p.code: p for p in build_products()}
        self.credit = 0            # money currently inserted (cash)
        self.selected = None       # currently selected Product
        self.code_buffer = ""      # keypad entry
        self.sales_total = 0
        self.busy = False          # locked during dispense animations
        self.card_dialog = None
        self._admin_open = False

        self._fonts()
        root.title("SNACK-O-MATIC 3000")
        root.configure(bg=BG)
        root.geometry("1010x710")
        root.minsize(1010, 710)

        self.cards = {}   # code -> dict of widgets for updating

        self._build_layout()
        self._refresh_products()
        self.status("WELCOME  •  SELECT AN ITEM", CYAN)
        self._update_credit()

        root.bind("<Key>", self._on_key)

    # -- fonts -----------------------------------------------------------
    def _fonts(self):
        self.f_title  = tkfont.Font(family="Segoe UI Black", size=22, weight="bold")
        self.f_sub    = tkfont.Font(family="Segoe UI", size=9)
        self.f_emoji  = tkfont.Font(family="Segoe UI Emoji", size=34)
        self.f_name   = tkfont.Font(family="Segoe UI Semibold", size=12, weight="bold")
        self.f_price  = tkfont.Font(family="Segoe UI", size=11, weight="bold")
        self.f_badge  = tkfont.Font(family="Consolas", size=10, weight="bold")
        self.f_lcd_b  = tkfont.Font(family="Consolas", size=17, weight="bold")
        self.f_lcd_s  = tkfont.Font(family="Consolas", size=11, weight="bold")
        self.f_key    = tkfont.Font(family="Segoe UI Semibold", size=14, weight="bold")
        self.f_btn    = tkfont.Font(family="Segoe UI Semibold", size=11, weight="bold")
        self.f_small  = tkfont.Font(family="Segoe UI", size=9)
        self.f_tray   = tkfont.Font(family="Segoe UI Emoji", size=30)

    # -- layout ----------------------------------------------------------
    def _build_layout(self):
        left = tk.Frame(self.root, bg=BG)
        left.pack(side="left", fill="both", expand=True)

        right = tk.Frame(self.root, bg=PANEL, width=380)
        right.pack(side="right", fill="y")
        right.pack_propagate(False)

        self._build_header(left)
        self._build_grid(left)
        self._build_panel(right)

    def _build_header(self, parent):
        c = tk.Canvas(parent, height=78, bg=BG, highlightthickness=0)
        c.pack(fill="x", padx=16, pady=(14, 6))
        # faux gradient bar
        w = 1000
        for i in range(w):
            t = i / w
            r = int(0x22 + (0xf4 - 0x22) * t)
            g = int(0xd3 + (0x72 - 0xd3) * t)
            b = int(0xee + (0xb6 - 0xee) * t)
            c.create_line(i, 0, i, 6, fill=f"#{r:02x}{g:02x}{b:02x}")
        c.create_text(4, 40, anchor="w", text="SNACK-O-MATIC",
                      font=self.f_title, fill=TEXT)
        c.create_text(300, 46, anchor="w", text="3000",
                      font=self.f_title, fill=CYAN)
        c.create_text(6, 68, anchor="w",
                      text="INSERT CASH OR TAP CARD  •  PICK YOUR POISON",
                      font=self.f_sub, fill=MUTED)

    def _build_grid(self, parent):
        wrap = tk.Frame(parent, bg=BG)
        wrap.pack(fill="both", expand=True, padx=16, pady=(0, 16))
        for r in range(3):
            wrap.rowconfigure(r, weight=1)
        for col in range(3):
            wrap.columnconfigure(col, weight=1)

        codes = ["11", "12", "13", "21", "22", "23", "31", "32", "33"]
        for idx, code in enumerate(codes):
            r, col = divmod(idx, 3)
            self._make_card(wrap, code, r, col)

    def _make_card(self, parent, code, r, col):
        p = self.products[code]
        card = tk.Frame(parent, bg=CARD, highlightbackground=BORDER,
                        highlightthickness=1, cursor="hand2")
        card.grid(row=r, column=col, padx=7, pady=7, sticky="nsew")

        badge = tk.Label(card, text=code, font=self.f_badge,
                         bg=BORDER, fg=CYAN, padx=6, pady=1)
        badge.place(x=8, y=8)

        stock_lbl = tk.Label(card, text="", font=self.f_small, bg=CARD, fg=MUTED)
        stock_lbl.place(relx=1.0, x=-10, y=9, anchor="ne")

        emoji = tk.Label(card, text=p.emoji, font=self.f_emoji, bg=CARD, fg=TEXT)
        emoji.pack(pady=(30, 2))

        name = tk.Label(card, text=p.name, font=self.f_name, bg=CARD, fg=TEXT)
        name.pack()

        price = tk.Label(card, text=money(p.price), font=self.f_price,
                         bg=CARD, fg=MINT)
        price.pack(pady=(1, 10))

        self.cards[code] = {
            "frame": card, "emoji": emoji, "name": name,
            "price": price, "stock": stock_lbl, "badge": badge,
        }

        widgets = [card, emoji, name, price, badge, stock_lbl]
        for wdg in widgets:
            wdg.bind("<Button-1>", lambda e, c=code: self.select_product(c))
            wdg.bind("<Enter>", lambda e, c=code: self._hover_card(c, True))
            wdg.bind("<Leave>", lambda e, c=code: self._hover_card(c, False))

    def _hover_card(self, code, on):
        p = self.products[code]
        if p.sold_out:
            return
        widgets = self.cards[code]
        bg = CARD_HOV if on else CARD
        for key in ("frame", "emoji", "name", "price"):
            widgets[key].configure(bg=bg)
        widgets["frame"].configure(
            highlightbackground=CYAN if on else BORDER)

    # -- right control panel --------------------------------------------
    def _build_panel(self, parent):
        pad = tk.Frame(parent, bg=PANEL)
        pad.pack(fill="both", expand=True, padx=18, pady=16)

        # LCD screen -----------------------------------------------------
        self.lcd = tk.Canvas(pad, height=92, bg=LCD_BG, highlightthickness=2,
                             highlightbackground="#0c3a31")
        self.lcd.pack(fill="x")
        self.lcd_line1 = self.lcd.create_text(
            16, 30, anchor="w", text="", font=self.f_lcd_b, fill=LCD_TXT)
        self.lcd_line2 = self.lcd.create_text(
            16, 62, anchor="w", text="", font=self.f_lcd_s, fill=LCD_TXT)

        # Credit + selection row ----------------------------------------
        row = tk.Frame(pad, bg=PANEL)
        row.pack(fill="x", pady=(12, 6))
        self.credit_lbl = tk.Label(row, text="", font=self.f_btn,
                                   bg=PANEL, fg=AMBER)
        self.credit_lbl.pack(side="left")
        self.sales_lbl = tk.Label(row, text="", font=self.f_small,
                                  bg=PANEL, fg=MUTED)
        self.sales_lbl.pack(side="right")

        # Keypad ---------------------------------------------------------
        kp = tk.Frame(pad, bg=PANEL)
        kp.pack(fill="x", pady=(4, 8))
        keys = [["1", "2", "3"], ["4", "5", "6"],
                ["7", "8", "9"], ["CLR", "0", "OK"]]
        for r, rowk in enumerate(keys):
            kp.rowconfigure(r, weight=1)
            for col, k in enumerate(rowk):
                kp.columnconfigure(col, weight=1)
                accent = {"CLR": RED, "OK": GREEN}.get(k, TEXT)
                b = self._flat_button(kp, k, lambda kk=k: self._keypad(kk),
                                      fg=accent, font=self.f_key, height=2)
                b.grid(row=r, column=col, padx=4, pady=4, sticky="nsew")

        # Cash insert ----------------------------------------------------
        tk.Label(pad, text="INSERT CASH", font=self.f_small, bg=PANEL,
                 fg=MUTED).pack(anchor="w", pady=(2, 4))
        cash = tk.Frame(pad, bg=PANEL)
        cash.pack(fill="x")
        for i, d in enumerate(DENOMS):
            cash.columnconfigure(i % 4, weight=1)
            b = self._flat_button(cash, money(d),
                                  lambda dd=d: self.insert_cash(dd),
                                  fg=MINT, font=self.f_small, height=1)
            b.grid(row=i // 4, column=i % 4, padx=3, pady=3, sticky="nsew")

        # Card + actions -------------------------------------------------
        self.card_btn = self._flat_button(
            pad, "\U0001F4B3  PAY BY CARD", self.pay_card,
            bg="#243044", fg=CYAN, font=self.f_btn, height=2)
        self.card_btn.pack(fill="x", pady=(12, 6))

        act = tk.Frame(pad, bg=PANEL)
        act.pack(fill="x")
        act.columnconfigure(0, weight=1)
        act.columnconfigure(1, weight=1)
        self._flat_button(act, "↺ REFUND", self.cancel,
                          bg="#3a2430", fg=PINK, font=self.f_btn, height=2
                          ).grid(row=0, column=0, padx=(0, 4), sticky="nsew")
        self._flat_button(act, "⚙ ADMIN", self.admin,
                          bg="#2a2f3c", fg=MUTED, font=self.f_btn, height=2
                          ).grid(row=0, column=1, padx=(4, 0), sticky="nsew")

        # Collection tray ------------------------------------------------
        tk.Label(pad, text="COLLECT HERE", font=self.f_small, bg=PANEL,
                 fg=MUTED).pack(anchor="w", pady=(12, 2))
        self.tray = tk.Canvas(pad, height=90, bg="#0a0d13",
                              highlightthickness=1, highlightbackground=BORDER)
        self.tray.pack(fill="x")
        self.tray.create_rectangle(0, 0, 2000, 6, fill="#05070b", outline="")

    def _flat_button(self, parent, text, cmd, bg=KEY_BG, fg=TEXT,
                     font=None, height=1):
        b = tk.Button(parent, text=text, command=cmd, font=font or self.f_btn,
                      bg=bg, fg=fg, activebackground=KEY_HOV,
                      activeforeground=fg, relief="flat", bd=0,
                      height=height, cursor="hand2",
                      highlightthickness=0)
        b.bind("<Enter>", lambda e: b.configure(bg=KEY_HOV))
        b.bind("<Leave>", lambda e: b.configure(bg=bg))
        return b

    # -- LCD / display ---------------------------------------------------
    def status(self, line1, color=LCD_TXT, line2=None):
        self.lcd.itemconfigure(self.lcd_line1, text=line1, fill=color)
        if line2 is not None:
            self.lcd.itemconfigure(self.lcd_line2, text=line2, fill=color)

    def _update_credit(self):
        self.credit_lbl.configure(text=f"CREDIT  {money(self.credit)}")
        self.sales_lbl.configure(text=f"SALES {money(self.sales_total)}")
        sel = f"SELECTED: {self.selected.name} ({money(self.selected.price)})" \
            if self.selected else "SELECTED: --"
        self.lcd.itemconfigure(self.lcd_line2, text=sel)

    def _refresh_products(self):
        for code, p in self.products.items():
            w = self.cards[code]
            if p.sold_out:
                w["frame"].configure(bg="#141821", highlightbackground=BORDER)
                for key in ("emoji", "name", "price"):
                    w[key].configure(bg="#141821", fg="#4a5464")
                w["stock"].configure(text="SOLD OUT", fg=RED, bg="#141821")
                w["frame"].configure(cursor="arrow")
            else:
                w["frame"].configure(bg=CARD)
                w["emoji"].configure(bg=CARD, fg=TEXT)
                w["name"].configure(bg=CARD, fg=TEXT)
                w["price"].configure(bg=CARD, fg=MINT)
                low = p.stock <= 2
                w["stock"].configure(text=f"x{p.stock}", bg=CARD,
                                     fg=AMBER if low else MUTED)
                w["frame"].configure(cursor="hand2")

    def _highlight_selected(self):
        for code, w in self.cards.items():
            p = self.products[code]
            if p.sold_out:
                continue
            if self.selected and self.selected.code == code:
                w["frame"].configure(highlightbackground=AMBER,
                                     highlightthickness=2)
            else:
                w["frame"].configure(highlightbackground=BORDER,
                                     highlightthickness=1)

    # -- keypad ----------------------------------------------------------
    def _keypad(self, key):
        sfx("click")
        if key == "CLR":
            self.code_buffer = ""
            self.status("ENTER CODE", CYAN)
        elif key == "OK":
            if self.code_buffer in self.products:
                self.select_product(self.code_buffer)
            else:
                self.status("INVALID CODE", RED)
                sfx("error")
            self.code_buffer = ""
        else:
            self.code_buffer = (self.code_buffer + key)[-2:]
            self.status(f"CODE: {self.code_buffer}_", CYAN)

    def _on_key(self, event):
        ch = event.char
        if ch in "0123456789":
            self._keypad(ch)
        elif event.keysym in ("Return", "KP_Enter"):
            self._keypad("OK")
        elif event.keysym in ("BackSpace", "Escape"):
            self._keypad("CLR")

    # -- core actions ----------------------------------------------------
    def select_product(self, code):
        if self.busy:
            return
        p = self.products[code]
        if p.sold_out:
            self.status(f"{p.name.upper()} SOLD OUT", RED)
            sfx("error")
            return
        self.selected = p
        sfx("select")
        self._highlight_selected()
        self._update_credit()
        if self.credit >= p.price:
            self._try_vend()
        else:
            need = p.price - self.credit
            self.status(f"{p.name.upper()}  {money(p.price)}",
                        AMBER, line2=f"INSERT {money(need)} MORE OR TAP CARD")

    def insert_cash(self, amount):
        if self.busy:
            return
        self.credit += amount
        sfx("coin")
        self._update_credit()
        if self.selected:
            if self.credit >= self.selected.price:
                self._try_vend()
            else:
                need = self.selected.price - self.credit
                self.status(f"CREDIT {money(self.credit)}", MINT,
                            line2=f"NEED {money(need)} MORE")
        else:
            self.status(f"CREDIT {money(self.credit)}", MINT,
                        line2="SELECT AN ITEM")

    def _try_vend(self):
        p = self.selected
        if p is None or self.credit < p.price:
            return
        change = self.credit - p.price
        self.credit = 0
        self._dispense(p, change_amount=change, paid="cash")

    def pay_card(self):
        if self.busy:
            return
        if self.selected is None:
            self.status("SELECT AN ITEM FIRST", RED)
            sfx("error")
            return
        if self.card_dialog is not None:
            return
        sfx("click")
        self.card_dialog = CardDialog(
            self.root, self.selected, on_close=self._card_closed,
            on_approve=self._card_approved)

    def _card_closed(self):
        self.card_dialog = None

    def _card_approved(self, product):
        self.card_dialog = None
        # Card pays exact price; any inserted cash is returned as change.
        change = self.credit
        self.credit = 0
        self._dispense(product, change_amount=change, paid="card")

    def cancel(self):
        if self.busy:
            return
        sfx("click")
        if self.credit > 0:
            refunded = self.credit
            self.credit = 0
            self.selected = None
            self._highlight_selected()
            self._update_credit()
            self._return_money(refunded, label="REFUNDED")
            sfx("refund")
            self.status(f"REFUNDED {money(refunded)}", PINK)
        else:
            self.selected = None
            self._highlight_selected()
            self._update_credit()
            self.status("CANCELLED  •  SELECT AN ITEM", CYAN)

    # -- dispensing ------------------------------------------------------
    def _dispense(self, product, change_amount, paid):
        self.busy = True
        product.stock -= 1
        self.sales_total += product.price
        self.selected = None
        self._highlight_selected()
        self._refresh_products()
        self._update_credit()
        self.status("DISPENSING...", GREEN,
                    line2=f"{product.name.upper()}  ({paid.upper()})")
        sfx("dispense")

        # animate the item dropping into the tray
        width = self.tray.winfo_width()
        cx = width // 2 if width > 1 else 170
        item = self.tray.create_text(cx, -10, text=product.emoji,
                                     font=self.f_tray, fill=TEXT)
        self._drop(item, y=-10, target=46, change_amount=change_amount)

    def _drop(self, item, y, target, change_amount):
        if y < target:
            self.tray.move(item, 0, 6)
            self.root.after(18, lambda: self._drop(
                item, y + 6, target, change_amount))
        else:
            if change_amount > 0:
                self._return_money(change_amount, label="CHANGE")
                self.status(f"ENJOY! CHANGE {money(change_amount)}", GREEN,
                            line2="TAKE ITEM FROM TRAY")
            else:
                self.status("ENJOY YOUR SNACK!", GREEN,
                            line2="TAKE ITEM FROM TRAY")
            self.root.after(2600, lambda: self._clear_tray(item))

    def _clear_tray(self, item):
        try:
            self.tray.delete("all")
            self.tray.create_rectangle(0, 0, 2000, 6, fill="#05070b",
                                       outline="")
        except Exception:
            pass
        self.busy = False
        if not any(not p.sold_out for p in self.products.values()):
            self.status("ALL SOLD OUT • SEE ADMIN", RED)
        else:
            self.status("SELECT AN ITEM", CYAN)
        self._update_credit()

    def _return_money(self, amount, label="CHANGE"):
        # break amount into denominations for a realistic coin return
        parts = []
        remaining = amount
        for d in DENOMS:
            n, remaining = divmod(remaining, d)
            if n:
                parts.append(f"{n}x{money(d)}")
        breakdown = "  ".join(parts) if parts else money(0)
        width = self.tray.winfo_width()
        cx = width // 2 if width > 1 else 170
        self.tray.create_text(
            cx, 78, text=f"{label} {money(amount)}:  {breakdown}",
            font=self.f_small, fill=AMBER)

    # -- admin -----------------------------------------------------------
    def admin(self):
        if self.busy or self._admin_open:
            return
        sfx("click")
        AdminDialog(self.root, self, on_close=self._admin_closed)
        self._admin_open = True

    def _admin_closed(self):
        self._admin_open = False


# ----------------------------------------------------------------------------
# Card payment dialog
# ----------------------------------------------------------------------------
class CardDialog:
    def __init__(self, root, product, on_close, on_approve):
        self.product = product
        self.on_close = on_close
        self.on_approve = on_approve
        self.pin = ""
        self.attempts = 0
        self.stage = "insert"  # insert -> pin -> processing -> done

        self.top = tk.Toplevel(root, bg=PANEL)
        self.top.title("Card Terminal")
        self.top.configure(bg=PANEL)
        self.top.resizable(False, True)
        self.top.transient(root)
        self.top.grab_set()
        self._center(root, 360, 640)
        self.top.minsize(360, 600)
        self.top.protocol("WM_DELETE_WINDOW", self.close)

        f_title = tkfont.Font(family="Segoe UI Semibold", size=13, weight="bold")
        f_lcd = tkfont.Font(family="Consolas", size=12, weight="bold")
        f_key = tkfont.Font(family="Segoe UI Semibold", size=14, weight="bold")
        self.f_dots = tkfont.Font(family="Consolas", size=20, weight="bold")

        tk.Label(self.top, text="CARD TERMINAL", font=f_title,
                 bg=PANEL, fg=CYAN).pack(pady=(14, 2))
        tk.Label(self.top,
                 text=f"{product.name}   {money(product.price)}",
                 font=f_lcd, bg=PANEL, fg=TEXT).pack()

        # faux card
        cv = tk.Canvas(self.top, width=250, height=150, bg=PANEL,
                       highlightthickness=0)
        cv.pack(pady=10)
        cv.create_rectangle(8, 8, 242, 142, fill="#2a3550", outline=CYAN,
                            width=2)
        cv.create_rectangle(24, 46, 60, 74, fill=AMBER, outline="#b8892e")
        cv.create_text(24, 100, anchor="w", text="**** **** **** 3000",
                       font=f_lcd, fill=TEXT)
        cv.create_text(24, 124, anchor="w", text="R. MODANI",
                       font=("Consolas", 9), fill=MUTED)
        cv.create_text(220, 30, text="VISA", font=f_title, fill="white")

        self.msg = tk.Label(self.top, text="Insert or tap your card",
                            font=f_lcd, bg=PANEL, fg=AMBER)
        self.msg.pack(pady=(0, 6))

        self.body = tk.Frame(self.top, bg=PANEL)
        self.body.pack(fill="both", expand=True, padx=18)

        self.f_key = f_key
        self.f_lcd = f_lcd
        self._show_insert()

    def _center(self, root, w, h):
        root.update_idletasks()
        x = root.winfo_rootx() + (root.winfo_width() - w) // 2
        y = root.winfo_rooty() + (root.winfo_height() - h) // 2
        self.top.geometry(f"{w}x{h}+{max(x,0)}+{max(y,0)}")

    def _clear_body(self):
        for w in self.body.winfo_children():
            w.destroy()

    def _btn(self, parent, text, cmd, fg=TEXT, bg=KEY_BG):
        b = tk.Button(parent, text=text, command=cmd, font=self.f_key,
                      bg=bg, fg=fg, relief="flat", bd=0, height=2,
                      activebackground=KEY_HOV, activeforeground=fg,
                      cursor="hand2", highlightthickness=0)
        b.bind("<Enter>", lambda e: b.configure(bg=KEY_HOV))
        b.bind("<Leave>", lambda e: b.configure(bg=bg))
        return b

    def _show_insert(self):
        self._clear_body()
        for label in ["\U0001F4F6  TAP", "⬇  INSERT", "➡  SWIPE"]:
            self._btn(self.body, label, self._enter_pin, fg=CYAN
                      ).pack(fill="x", pady=4)

    def _enter_pin(self):
        sfx("click")
        self.stage = "pin"
        self.pin = ""
        self.msg.configure(text="ENTER PIN", fg=AMBER)
        self._clear_body()
        self.dots = tk.Label(self.body, text="_ _ _ _", font=self.f_dots,
                             bg=PANEL, fg=CYAN)
        self.dots.pack(pady=(0, 8))
        pad = tk.Frame(self.body, bg=PANEL)
        pad.pack()
        keys = [["1", "2", "3"], ["4", "5", "6"],
                ["7", "8", "9"], ["←", "0", "OK"]]
        for r, row in enumerate(keys):
            for c, k in enumerate(row):
                fg = {"OK": GREEN, "←": RED}.get(k, TEXT)
                b = self._btn(pad, k, lambda kk=k: self._pin_key(kk), fg=fg)
                b.configure(width=4)
                b.grid(row=r, column=c, padx=4, pady=4)

    def _pin_key(self, k):
        sfx("click")
        if k == "←":
            self.pin = self.pin[:-1]
        elif k == "OK":
            if len(self.pin) == 4:
                self._process()
            else:
                self.msg.configure(text="ENTER 4 DIGITS", fg=RED)
            return
        elif len(self.pin) < 4:
            self.pin += k
        shown = " ".join("*" if i < len(self.pin) else "_" for i in range(4))
        self.dots.configure(text=shown)

    def _process(self):
        self.stage = "processing"
        self.msg.configure(text="PROCESSING", fg=AMBER)
        self._clear_body()
        self.proc = tk.Label(self.body, text="", font=self.f_dots,
                             bg=PANEL, fg=CYAN)
        self.proc.pack(pady=30)
        self._animate_processing(0)

    def _animate_processing(self, n):
        if n < 8:
            self.proc.configure(text="●" * (n % 4))
            self.top.after(180, lambda: self._animate_processing(n + 1))
        elif self.pin == CARD_PIN:
            self._approve()
        else:
            self._decline()

    def _decline(self):
        self.attempts += 1
        self.stage = "declined"
        self.proc.configure(text="✗", fg=RED,
                            font=tkfont.Font(size=40, weight="bold"))
        sfx("declined")
        remaining = MAX_PIN_ATTEMPTS - self.attempts
        if remaining > 0:
            self.msg.configure(text="✗ WRONG PIN", fg=RED)
            self.top.after(1200, lambda: self._retry_pin(remaining))
        else:
            self.msg.configure(text="✗ CARD BLOCKED", fg=RED)
            self.top.after(1500, self.close)

    def _retry_pin(self, remaining):
        self._enter_pin()
        self.msg.configure(text=f"WRONG PIN — {remaining} TRIES LEFT", fg=RED)

    def _approve(self):
        self.stage = "done"
        self.msg.configure(text="✓ APPROVED", fg=GREEN)
        self.proc.configure(text="✓", fg=GREEN,
                            font=tkfont.Font(size=40, weight="bold"))
        sfx("approved")
        self.top.after(900, self._finish)

    def _finish(self):
        prod = self.product
        try:
            self.top.grab_release()
            self.top.destroy()
        except Exception:
            pass
        self.on_approve(prod)

    def close(self):
        try:
            self.top.grab_release()
            self.top.destroy()
        except Exception:
            pass
        self.on_close()


# ----------------------------------------------------------------------------
# Admin / restock dialog
# ----------------------------------------------------------------------------
class AdminDialog:
    def __init__(self, root, machine, on_close):
        self.machine = machine
        self.on_close = on_close
        self.top = tk.Toplevel(root, bg=PANEL)
        self.top.title("Admin")
        self.top.configure(bg=PANEL)
        self.top.resizable(False, False)
        self.top.transient(root)
        self.top.grab_set()
        self.top.protocol("WM_DELETE_WINDOW", self.close)

        root.update_idletasks()
        w, h = 320, 300
        x = root.winfo_rootx() + (root.winfo_width() - w) // 2
        y = root.winfo_rooty() + (root.winfo_height() - h) // 2
        self.top.geometry(f"{w}x{h}+{max(x,0)}+{max(y,0)}")

        f_t = tkfont.Font(family="Segoe UI Semibold", size=13, weight="bold")
        f = tkfont.Font(family="Segoe UI", size=10)
        tk.Label(self.top, text="⚙ ADMIN PANEL", font=f_t,
                 bg=PANEL, fg=CYAN).pack(pady=(16, 6))
        tk.Label(self.top,
                 text=f"Total takings this session:  {money(machine.sales_total)}",
                 font=f, bg=PANEL, fg=AMBER).pack(pady=4)

        items_sold = sum(p.start_stock - p.stock for p in machine.products.values())
        tk.Label(self.top, text=f"Items dispensed:  {items_sold}",
                 font=f, bg=PANEL, fg=TEXT).pack(pady=2)

        tk.Label(self.top, text="Enter code to restock everything:",
                 font=f, bg=PANEL, fg=MUTED).pack(pady=(14, 4))
        self.entry = tk.Entry(self.top, font=("Consolas", 12), justify="center",
                              bg="#0a0d13", fg=TEXT, insertbackground=CYAN,
                              relief="flat")
        self.entry.pack(ipady=6, padx=40, fill="x")
        self.entry.focus_set()

        self.note = tk.Label(self.top, text="(code is 1234)", font=("Segoe UI", 8),
                             bg=PANEL, fg=MUTED)
        self.note.pack(pady=(4, 8))

        bar = tk.Frame(self.top, bg=PANEL)
        bar.pack(pady=6)
        self._btn(bar, "RESTOCK", self.restock, GREEN).pack(side="left", padx=6)
        self._btn(bar, "CLOSE", self.close, MUTED).pack(side="left", padx=6)

    def _btn(self, parent, text, cmd, fg):
        b = tk.Button(parent, text=text, command=cmd,
                      font=("Segoe UI Semibold", 10, "bold"),
                      bg=KEY_BG, fg=fg, relief="flat", bd=0, width=10, height=2,
                      cursor="hand2", activebackground=KEY_HOV,
                      activeforeground=fg, highlightthickness=0)
        b.bind("<Enter>", lambda e: b.configure(bg=KEY_HOV))
        b.bind("<Leave>", lambda e: b.configure(bg=KEY_BG))
        return b

    def restock(self):
        if self.entry.get().strip() == "1234":
            for p in self.machine.products.values():
                p.stock = p.start_stock
            self.machine._refresh_products()
            self.machine.status("RESTOCKED • SELECT AN ITEM", GREEN)
            sfx("approved")
            self.close()
        else:
            self.note.configure(text="WRONG CODE", fg=RED)
            sfx("error")

    def close(self):
        try:
            self.top.grab_release()
            self.top.destroy()
        except Exception:
            pass
        self.on_close()


# ----------------------------------------------------------------------------
def main():
    root = tk.Tk()
    VendingMachine(root)
    root.mainloop()


if __name__ == "__main__":
    main()
