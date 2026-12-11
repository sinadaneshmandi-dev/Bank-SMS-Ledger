"""Bank SMS Ledger for Linux: a desktop window over the same kind of ledger as the Android app.

Linux has no access to the phone's SMS, so bank messages are pasted in, and Excel files are imported.
Tk does not join or reorder Persian text, so every Persian label and value shown goes through shape().
Every failure is written to the log file shown under Tools > Logs.
"""

import re
import sys
import tkinter as tk
from datetime import date
from tkinter import filedialog, messagebox, ttk
from tkinter import font as tkfont

from ledger import (
    DEFAULT_ACCOUNT,
    EXPENSE,
    INCOME,
    Ledger,
    Tx,
    account_balance,
    all_report,
    total_balance,
    category_report,
    export_pdf,
    export_xlsx,
    import_statement_pdf,
    import_xlsx,
    log,
    log_path,
    monthly_report,
    parse_sms,
    shape,
    to_amount,
)

SMS_SEPARATOR = re.compile(r"^\s*---\s*$", re.MULTILINE)
ALL_ACCOUNTS = "همه حساب‌ها"

# Dark palette: a dark background with light text, and separate colours for income, expense and balance
BG = "#0f1420"
PANEL = "#171d2b"
CARD = "#1f2739"
FIELD = "#252e42"
SELECT = "#34446b"
TEXT = "#e6e9f2"
MUTED = "#8c96ab"
ACCENT = "#6c8cff"
ACCENT_LIGHT = "#8aa4ff"
INCOME_COLOR = "#34d399"
EXPENSE_COLOR = "#f87171"
BALANCE_COLOR = "#60a5fa"
CHART_COLORS = ["#6c8cff", "#34d399", "#f87171", "#fbbf24", "#a78bfa", "#22d3ee", "#fb923c", "#f472b6"]


class PersianEntry(tk.Frame):
    """A single-line input for Persian text.

    Tk's Entry draws text left to right and does not join Persian letters, so typed Persian comes out
    reversed. This keeps the typed text in logical order and shows shape() of it, which Tk can draw.
    """

    def __init__(self, parent, width=28):
        super().__init__(parent, bg=FIELD, highlightthickness=2, highlightbackground=SELECT, highlightcolor=ACCENT)
        self.buffer = ""
        self.focused = False
        self.label = tk.Label(self, bg=FIELD, fg=TEXT, anchor="e", justify="right", width=width)
        self.label.pack(fill="x", padx=6, pady=6)
        self.bind("<Key>", self._on_key)
        self.bind("<FocusIn>", self._on_focus)
        self.bind("<FocusOut>", self._on_focus)
        self.label.bind("<Button-1>", lambda _event: self.focus_set())
        self._render()

    def get(self):
        return self.buffer

    def _on_focus(self, event):
        self.focused = event.type == tk.EventType.FocusIn
        self._render()

    def _on_key(self, event):
        if event.keysym == "BackSpace":
            self.buffer = self.buffer[:-1]
        elif event.state & 0x4 and event.keysym.lower() == "v":
            try:
                self.buffer += self.clipboard_get().replace("\n", " ")
            except tk.TclError:
                return
        elif event.char and event.char.isprintable():
            self.buffer += event.char
        else:
            return
        self._render()

    def _render(self):
        caret = "|" if self.focused else ""
        self.label.config(text=shape(self.buffer + caret))


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Bank SMS Ledger")
        self.geometry("1180x720")
        self.configure(bg=BG)
        self.ledger = Ledger()
        self.account_var = ALL_ACCOUNTS
        self._apply_style()
        self._build_menu()
        self._build_layout()
        self._refresh_accounts()
        self.refresh()

    def report_callback_exception(self, exc_type, exc_value, exc_traceback):
        """Tk calls this for errors inside buttons and menus, so they are logged and shown as well."""
        report_crash(exc_type, exc_value, exc_traceback)

    # ---------- style and layout ----------

    def _apply_style(self):
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure(".", background=BG, foreground=TEXT, fieldbackground=FIELD)
        style.configure("TFrame", background=BG)
        style.configure("TLabel", background=BG, foreground=TEXT)
        style.configure("Panel.TFrame", background=PANEL)
        style.configure("Muted.TLabel", background=PANEL, foreground=MUTED)
        style.configure("Card.TFrame", background=CARD)
        style.configure("CardTitle.TLabel", background=CARD, foreground=MUTED)
        style.configure("Side.TButton", background=PANEL, foreground=TEXT, borderwidth=0, focusthickness=0, padding=(14, 9))
        style.map("Side.TButton", background=[("active", SELECT), ("pressed", ACCENT)])
        style.configure("Accent.TButton", background=ACCENT, foreground="#ffffff", borderwidth=0, focusthickness=0, padding=(12, 8))
        style.map("Accent.TButton", background=[("active", ACCENT_LIGHT)])
        style.configure("TEntry", fieldbackground=FIELD, foreground=TEXT, insertcolor=TEXT, bordercolor=SELECT)
        style.configure("TCombobox", fieldbackground=FIELD, foreground=TEXT, background=FIELD, arrowcolor=TEXT)
        style.map("TCombobox", fieldbackground=[("readonly", FIELD)], foreground=[("readonly", TEXT)])
        style.configure("TNotebook", background=BG, borderwidth=0, tabmargins=0)
        style.configure("TNotebook.Tab", background=PANEL, foreground=MUTED, padding=(18, 8), borderwidth=0)
        style.map("TNotebook.Tab", background=[("selected", CARD)], foreground=[("selected", TEXT)])
        style.configure("Ledger.Treeview", background=FIELD, fieldbackground=FIELD, foreground=TEXT, rowheight=30, borderwidth=0)
        style.map("Ledger.Treeview", background=[("selected", SELECT)], foreground=[("selected", TEXT)])
        style.configure("Ledger.Treeview.Heading", background=CARD, foreground=MUTED, relief="flat", padding=6)
        style.map("Ledger.Treeview.Heading", background=[("active", SELECT)])
        style.configure("Vertical.TScrollbar", background=CARD, troughcolor=BG, bordercolor=BG, arrowcolor=MUTED)
        self.value_font = tkfont.Font(self, size=16, weight="bold")

    def _build_menu(self):
        menu_style = {"tearoff": 0, "bg": PANEL, "fg": TEXT, "activebackground": ACCENT, "activeforeground": "#ffffff"}
        menubar = tk.Menu(self, **menu_style)

        actions = tk.Menu(menubar, **menu_style)
        actions.add_command(label=shape("افزودن تراکنش"), command=self.add_transaction)
        actions.add_command(label=shape("افزودن حساب"), command=self.add_account)
        actions.add_command(label=shape("درج از فایل اکسل"), command=self.import_excel)
        actions.add_command(label=shape("درج از PDF صورت‌حساب"), command=self.import_pdf)
        actions.add_command(label=shape("وارد کردن متن پیامک‌های بانکی"), command=self.import_sms)
        actions.add_separator()
        actions.add_command(label=shape("حذف تراکنش انتخاب‌شده"), command=self.delete_selected)
        menubar.add_cascade(label=shape("عملیات"), menu=actions)

        reports = tk.Menu(menubar, **menu_style)
        reports.add_command(label=shape("گزارش ماهانه"), command=self.show_monthly)
        reports.add_command(label=shape("هزینه‌ها به تفکیک دسته (این ماه)"), command=self.show_category)
        reports.add_command(label=shape("همه تراکنش‌ها"), command=self.show_all)
        menubar.add_cascade(label=shape("گزارش"), menu=reports)

        tools = tk.Menu(menubar, **menu_style)
        tools.add_command(label=shape("نمایش لاگ‌ها"), command=self.show_logs)
        menubar.add_cascade(label=shape("ابزارها"), menu=tools)

        self.config(menu=menubar)

    def _build_layout(self):
        sidebar = ttk.Frame(self, style="Panel.TFrame", width=230)
        sidebar.pack(side="right", fill="y")
        sidebar.pack_propagate(False)
        tk.Label(sidebar, text=shape("حساب‌داری"), bg=PANEL, fg=TEXT, font=self.value_font).pack(pady=(24, 14))

        ttk.Label(sidebar, text=shape("حساب"), style="Muted.TLabel").pack(anchor="e", padx=16)
        self.account_box = ttk.Combobox(sidebar, state="readonly")
        self.account_box.pack(fill="x", padx=12, pady=4)
        self.account_box.bind("<<ComboboxSelected>>", self._on_account_changed)
        ttk.Button(sidebar, text=shape("افزودن حساب"), style="Side.TButton", command=self.add_account).pack(
            fill="x", padx=12, pady=3
        )

        ttk.Label(sidebar, text=shape("عملیات"), style="Muted.TLabel").pack(anchor="e", padx=16, pady=(16, 0))
        for label, command in [
            ("افزودن تراکنش", self.add_transaction),
            ("درج از فایل اکسل", self.import_excel),
            ("درج از PDF صورت‌حساب", self.import_pdf),
            ("پیامک‌های بانکی", self.import_sms),
            ("حذف انتخاب‌شده", self.delete_selected),
        ]:
            ttk.Button(sidebar, text=shape(label), style="Side.TButton", command=command).pack(fill="x", padx=12, pady=3)

        ttk.Label(sidebar, text=shape("گزارش‌ها"), style="Muted.TLabel").pack(anchor="e", padx=16, pady=(16, 0))
        for label, command in [
            ("گزارش ماهانه", self.show_monthly),
            ("هزینه‌ها به تفکیک دسته", self.show_category),
            ("همه تراکنش‌ها", self.show_all),
        ]:
            ttk.Button(sidebar, text=shape(label), style="Side.TButton", command=command).pack(fill="x", padx=12, pady=3)

        ttk.Button(sidebar, text=shape("لاگ‌ها"), style="Side.TButton", command=self.show_logs).pack(
            side="bottom", fill="x", padx=12, pady=14
        )

        main = ttk.Frame(self)
        main.pack(side="left", fill="both", expand=True, padx=16, pady=16)

        cards = ttk.Frame(main)
        cards.pack(fill="x", pady=(0, 14))
        self.balance_value = self._card(cards, "موجودی", BALANCE_COLOR)
        self.income_value = self._card(cards, "درآمد این ماه", INCOME_COLOR)
        self.expense_value = self._card(cards, "هزینه این ماه", EXPENSE_COLOR)

        self.notebook = ttk.Notebook(main)
        self.notebook.pack(fill="both", expand=True)

        ledger_tab = ttk.Frame(self.notebook)
        self.notebook.add(ledger_tab, text=shape("تراکنش‌ها"))
        columns = ("day", "account", "type", "amount", "balance", "category", "description")
        headings = ("تاریخ", "حساب", "نوع", "مبلغ", "موجودی", "دسته", "شرح")
        self.table = ttk.Treeview(ledger_tab, columns=columns, show="headings", selectmode="extended", style="Ledger.Treeview")
        for column, heading in zip(columns, headings):
            self.table.heading(column, text=shape(heading))
            self.table.column(column, anchor="center")
        self.table.column("description", anchor="e", width=240)
        scrollbar = ttk.Scrollbar(ledger_tab, orient="vertical", command=self.table.yview)
        self.table.configure(yscrollcommand=scrollbar.set)
        self.table.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        charts_tab = ttk.Frame(self.notebook)
        self.notebook.add(charts_tab, text=shape("نمودارها"))
        self.chart_area = ChartArea(charts_tab, self)
        self.chart_area.pack(fill="both", expand=True)

    def _card(self, parent, title, color):
        frame = ttk.Frame(parent, style="Card.TFrame", padding=(16, 12))
        frame.pack(side="right", fill="x", expand=True, padx=(10, 0))
        ttk.Label(frame, text=shape(title), style="CardTitle.TLabel").pack(anchor="e")
        value = tk.Label(frame, text="", bg=CARD, fg=color, font=self.value_font, anchor="e")
        value.pack(fill="x", pady=(6, 0))
        return value

    # ---------- data ----------

    def _refresh_accounts(self):
        names = [ALL_ACCOUNTS] + self.ledger.account_names()
        self.account_box.configure(values=[shape(name) for name in names])
        if self.account_var not in names:
            self.account_var = ALL_ACCOUNTS
        self.account_box.set(shape(self.account_var))

    def _on_account_changed(self, _event=None):
        # The box shows shaped text, so map the selection back to the stored account name
        for name in [ALL_ACCOUNTS] + self.ledger.account_names():
            if shape(name) == self.account_box.get():
                self.account_var = name
                break
        self.refresh()

    def selected_account(self):
        """The account new transactions go into, or None when all accounts are shown."""
        return None if self.account_var == ALL_ACCOUNTS else self.account_var

    def current_txs(self):
        return self.ledger.all(self.selected_account())

    def refresh(self):
        txs = self.current_txs()
        self.table.delete(*self.table.get_children())
        for tx in txs:
            sign = "+" if tx.type == INCOME else "-"
            self.table.insert(
                "",
                "end",
                iid=str(tx.id),
                values=(
                    tx.day,
                    shape(tx.account),
                    shape("درآمد" if tx.type == INCOME else "هزینه"),
                    f"{sign}{tx.amount:,}",
                    "" if tx.balance is None else f"{tx.balance:,}",
                    shape(tx.category),
                    shape(tx.description),
                ),
            )
        self._update_cards(txs)
        self.chart_area.draw(txs)

    def _update_cards(self, txs):
        # All accounts: each account's balance is worked out on its own, then added up
        if self.selected_account() is None:
            balance = total_balance(self.ledger.all())
        else:
            balance = account_balance(txs)
        this_month = date.today().strftime("%Y-%m")
        income = sum(tx.amount for tx in txs if tx.type == INCOME and tx.day[:7] == this_month)
        expense = sum(tx.amount for tx in txs if tx.type == EXPENSE and tx.day[:7] == this_month)
        self.balance_value.config(text=shape(f"{balance:,} ریال"))
        self.income_value.config(text=f"{income:,}")
        self.expense_value.config(text=f"{expense:,}")

    # ---------- dialogs ----------

    def add_transaction(self):
        dialog = tk.Toplevel(self, bg=BG)
        dialog.title("New transaction")

        amount_var = tk.StringVar()
        kind_var = tk.StringVar(value="هزینه")
        names = self.ledger.account_names()
        account_var = tk.StringVar(value=shape(self.selected_account() or (names[0] if names else DEFAULT_ACCOUNT)))
        category_entry = PersianEntry(dialog)
        description_entry = PersianEntry(dialog)
        category_entry.after_idle(category_entry.focus_set)

        fields = [
            ("حساب", ttk.Combobox(dialog, textvariable=account_var, values=[shape(n) for n in names])),
            ("مبلغ", ttk.Entry(dialog, textvariable=amount_var)),
            ("نوع", ttk.Combobox(dialog, textvariable=kind_var, values=["هزینه", "درآمد"], state="readonly")),
            ("دسته (پیش‌فرض: سایر)", category_entry),
            ("شرح", description_entry),
        ]
        for row, (label, widget) in enumerate(fields):
            ttk.Label(dialog, text=shape(label)).grid(row=row, column=0, sticky="e", padx=8, pady=4)
            widget.grid(row=row, column=1, sticky="we", padx=8, pady=4)

        def save():
            amount = to_amount(amount_var.get())
            if amount is None:
                messagebox.showerror(shape("خطا"), shape("مبلغ معتبر وارد کنید."), parent=dialog)
                return
            kind = INCOME if kind_var.get() == "درآمد" else EXPENSE
            raw = account_var.get().strip()
            # The box shows reshaped names, so map a picked name back to the stored one
            name = next((n for n in names if raw in (n, shape(n))), raw) or DEFAULT_ACCOUNT
            account = self.ledger.ensure_account(name)
            self.ledger.insert(
                Tx(0, date.today().isoformat(), amount, kind, category_entry.get().strip() or "سایر",
                   description_entry.get().strip(), "دستی", None, account)
            )
            log.info("manual transaction added: %s %s %s", kind, amount, account)
            self._refresh_accounts()
            self.refresh()
            dialog.destroy()

        ttk.Button(dialog, text=shape("ثبت"), style="Accent.TButton", command=save).grid(
            row=len(fields), column=1, sticky="e", padx=8, pady=8
        )

    def add_account(self):
        dialog = tk.Toplevel(self, bg=BG)
        dialog.title("Add account")
        name_entry = PersianEntry(dialog, width=30)
        ttk.Label(dialog, text=shape("نام حساب (مثلاً بانک شهر)")).grid(row=0, column=0, padx=8, pady=8)
        name_entry.grid(row=0, column=1, padx=8, pady=8)
        name_entry.after_idle(name_entry.focus_set)

        def save():
            name = name_entry.get().strip()
            if not name:
                return
            self.ledger.ensure_account(name)
            log.info("account created: %s", name)
            self.account_var = name
            self._refresh_accounts()
            self.refresh()
            dialog.destroy()

        ttk.Button(dialog, text=shape("ثبت"), style="Accent.TButton", command=save).grid(
            row=1, column=1, sticky="e", padx=8, pady=8
        )

    def import_excel(self):
        path = filedialog.askopenfilename(filetypes=[("Excel", "*.xlsx")])
        if not path:
            return
        try:
            added = import_xlsx(self.ledger, path, self.selected_account())
        except Exception as exc:
            log.exception("excel import failed: %s", exc)
            messagebox.showerror(shape("خطا"), shape("فایل اکسل خوانده نشد:") + f"\n{exc}")
            return
        log.info("excel import: %s rows added from %s", added, path)
        self._refresh_accounts()
        self.refresh()
        messagebox.showinfo(shape("انجام شد"), shape(f"{added} تراکنش از اکسل اضافه شد"))

    def import_pdf(self):
        account = self.selected_account()
        if account is None:
            messagebox.showwarning(shape("حساب"), shape("اول یک حساب را از فهرست کنار صفحه انتخاب کنید."))
            return
        path = filedialog.askopenfilename(filetypes=[("PDF", "*.pdf")])
        if not path:
            return
        try:
            added, duplicates, skipped, breaks = import_statement_pdf(self.ledger, path, account)
        except Exception as exc:
            log.exception("pdf import failed: %s", exc)
            messagebox.showerror(shape("خطا"), shape("صورت‌حساب خوانده نشد:") + f"\n{exc}")
            return
        self._refresh_accounts()
        self.refresh()
        lines = [f"{added} تراکنش اضافه شد، {duplicates} تراکنش از قبل بود."]
        if skipped:
            lines.append(f"{skipped} ردیف خوانده نشد و کنار گذاشته شد.")
        if breaks:
            lines.append(f"در {breaks} جا زنجیره موجودی جور درنمی‌آید؛ لاگ را ببینید.")
        messagebox.showinfo(shape("انجام شد"), "\n".join(shape(line) for line in lines))

    def import_sms(self):
        dialog = tk.Toplevel(self, bg=BG)
        dialog.title("Paste SMS")
        ttk.Label(dialog, text=shape("پیامک‌ها را بچسبانید و بین هر دو پیامک یک خط با --- بگذارید.")).pack(padx=8, pady=8)
        text = tk.Text(dialog, width=64, height=18, bg=FIELD, fg=TEXT, insertbackground=TEXT, relief="flat", padx=8, pady=8)
        text.pack(padx=8)

        def save():
            today = date.today().isoformat()
            added = 0
            for body in SMS_SEPARATOR.split(text.get("1.0", "end")):
                if not body.strip():
                    continue
                parsed = parse_sms(body.strip(), today, self.selected_account())
                if parsed and self.ledger.insert(*parsed):
                    added += 1
                elif parsed:
                    log.debug("sms already stored: %s", body.strip()[:60])
            log.info("sms import: %s rows added", added)
            self._refresh_accounts()
            self.refresh()
            dialog.destroy()
            messagebox.showinfo(shape("انجام شد"), shape(f"{added} تراکنش اضافه شد"))

        ttk.Button(dialog, text=shape("ثبت"), style="Accent.TButton", command=save).pack(pady=8)

    def delete_selected(self):
        for iid in self.table.selection():
            self.ledger.delete(int(iid))
        self.refresh()

    # ---------- reports ----------

    def show_monthly(self):
        self.show_report(monthly_report(self.current_txs()))

    def show_category(self):
        self.show_report(category_report(self.current_txs(), date.today().strftime("%Y-%m")))

    def show_all(self):
        self.show_report(all_report(self.current_txs()))

    def show_report(self, report):
        window = tk.Toplevel(self, bg=BG)
        window.title("Report")
        window.geometry("780x480")

        columns = [f"c{i}" for i in range(len(report.header))]
        table = ttk.Treeview(window, columns=columns, show="headings", style="Ledger.Treeview")
        for column, heading in zip(columns, report.header):
            table.heading(column, text=shape(heading))
            table.column(column, anchor="center")
        for row in report.rows:
            table.insert(
                "",
                "end",
                values=[f"{cell:,}" if isinstance(cell, int) else shape(str(cell)) for cell in row],
            )
        table.pack(fill="both", expand=True, padx=8, pady=8)

        buttons = ttk.Frame(window)
        buttons.pack(fill="x", padx=8, pady=(0, 8))
        ttk.Button(buttons, text=shape("خروجی PDF"), style="Accent.TButton",
                   command=lambda: self.save_report(report, "pdf")).pack(side="left")
        ttk.Button(buttons, text=shape("خروجی Excel"), style="Side.TButton",
                   command=lambda: self.save_report(report, "xlsx")).pack(side="left", padx=8)

    def save_report(self, report, kind):
        path = filedialog.asksaveasfilename(defaultextension=f".{kind}", initialfile=f"{report.title}.{kind}")
        if not path:
            return
        if kind == "pdf":
            export_pdf(report, path)
        else:
            export_xlsx(report, path)
        log.info("report exported as %s to %s", kind, path)
        messagebox.showinfo(shape("ذخیره شد"), path)

    # ---------- logs ----------

    def show_logs(self):
        for handler in log.handlers:
            handler.flush()
        window = tk.Toplevel(self, bg=BG)
        window.title("Logs")
        window.geometry("860x500")
        text = tk.Text(window, bg=FIELD, fg=TEXT, insertbackground=TEXT, relief="flat", padx=8, pady=8, wrap="none")
        text.pack(fill="both", expand=True, padx=8, pady=8)
        try:
            text.insert("1.0", "\n".join(log_path().read_text(encoding="utf-8").splitlines()[-400:]))
        except FileNotFoundError:
            text.insert("1.0", "هنوز لاگی ثبت نشده است.")
        text.see("end")
        ttk.Label(window, text=shape(f"مسیر فایل: {log_path()}")).pack(pady=(0, 6))


class ChartArea(ttk.Frame):
    """Two charts drawn on Tk canvases: income against expense per month, and the month's expenses by category."""

    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app
        self.txs = []
        self.bar = tk.Canvas(self, bg=CARD, highlightthickness=0, height=260)
        self.bar.pack(fill="both", expand=True, padx=8, pady=(8, 4))
        self.bar.bind("<Configure>", self._redraw)
        self.pie = tk.Canvas(self, bg=CARD, highlightthickness=0, height=260)
        self.pie.pack(fill="both", expand=True, padx=8, pady=(4, 8))
        self.pie.bind("<Configure>", self._redraw)

    def draw(self, txs):
        self.txs = txs
        self._redraw()

    def _redraw(self, _event=None):
        # Runs again when the canvas gets its real size, since the tab may be hidden at first
        self._draw_bars(self.txs)
        self._draw_pie(self.txs)

    def _draw_bars(self, txs):
        canvas = self.bar
        canvas.delete("all")
        width = max(canvas.winfo_width(), 420)
        height = max(canvas.winfo_height(), 200)
        canvas.create_text(width - 12, 14, text=shape("درآمد و هزینه شش ماه اخیر"), fill=TEXT, anchor="ne")

        months = {}
        for tx in txs:
            income, expense = months.get(tx.day[:7], (0, 0))
            if tx.type == INCOME:
                income += tx.amount
            else:
                expense += tx.amount
            months[tx.day[:7]] = (income, expense)
        keys = sorted(months)[-6:]
        if not keys:
            canvas.create_text(width / 2, height / 2, text=shape("داده‌ای برای نمایش نیست"), fill=MUTED)
            return

        peak = max(max(pair) for pair in months.values()) or 1
        left, right, top, bottom = 70, 20, 50, 34
        plot_width = width - left - right
        plot_height = height - top - bottom
        bar_width = plot_width / len(keys) / 3
        for step in range(5):
            y = top + plot_height * step / 4
            canvas.create_line(left, y, width - right, y, fill=SELECT)
            canvas.create_text(left - 8, y, text=shape(f"{int(peak * (4 - step) / 4):,}"), fill=MUTED, anchor="e")
        for index, month in enumerate(keys):
            income, expense = months[month]
            center = left + plot_width * (index + 0.5) / len(keys)
            for offset, value, color in [(-bar_width / 2, income, INCOME_COLOR), (bar_width / 2, expense, EXPENSE_COLOR)]:
                bar_height = plot_height * value / peak
                x = center + offset - bar_width / 2
                canvas.create_rectangle(x, top + plot_height - bar_height, x + bar_width,
                                        top + plot_height, fill=color, outline="")
            canvas.create_text(center, height - 15, text=shape(month), fill=MUTED)
        canvas.create_text(left, height - 15, text=shape("درآمد"), fill=INCOME_COLOR, anchor="w")
        canvas.create_text(left + 60, height - 15, text=shape("هزینه"), fill=EXPENSE_COLOR, anchor="w")

    def _draw_pie(self, txs):
        canvas = self.pie
        canvas.delete("all")
        width = max(canvas.winfo_width(), 420)
        height = max(canvas.winfo_height(), 200)
        title = "هزینه این ماه به تفکیک دسته"
        if self.app.selected_account():
            title = f"هزینه این ماه - {self.app.selected_account()}"
        canvas.create_text(width - 12, 14, text=shape(title), fill=TEXT, anchor="ne")

        this_month = date.today().strftime("%Y-%m")
        totals = {}
        for tx in txs:
            if tx.type == EXPENSE and tx.day[:7] == this_month:
                totals[tx.category] = totals.get(tx.category, 0) + tx.amount
        if not totals:
            canvas.create_text(width / 2, height / 2, text=shape("این ماه هزینه‌ای ثبت نشده است"), fill=MUTED)
            return

        ranked = sorted(totals.items(), key=lambda item: item[1], reverse=True)
        total = sum(totals.values())
        size = min(height - 60, 190)
        x0, y0 = 40, (height - size) / 2
        start = 90
        for index, (_, value) in enumerate(ranked):
            extent = -360 * value / total
            canvas.create_arc(x0, y0, x0 + size, y0 + size, start=start, extent=extent,
                              fill=CHART_COLORS[index % len(CHART_COLORS)], outline=CARD)
            start += extent

        legend_x = x0 + size + 40
        for index, (category, value) in enumerate(ranked[:8]):
            y = y0 + 10 + index * 24
            canvas.create_rectangle(legend_x, y, legend_x + 12, y + 12,
                                    fill=CHART_COLORS[index % len(CHART_COLORS)], outline="")
            share = value / total * 100
            canvas.create_text(legend_x + 20, y + 6, text=shape(category), fill=TEXT, anchor="w")
            canvas.create_text(legend_x + 150, y + 6, text=f"{share:.0f}%", fill=MUTED, anchor="w")


def report_crash(exc_type, exc_value, exc_traceback):
    """Writes an unexpected failure to the log file and shows it in a dialog."""
    log.critical("unexpected error", exc_info=(exc_type, exc_value, exc_traceback))
    messagebox.showerror(
        "Error",
        f"{exc_type.__name__}: {exc_value}\n\n"
        f"جزئیات در فایل لاگ ثبت شد:\n{log_path()}",
    )


if __name__ == "__main__":
    sys.excepthook = report_crash
    log.info("app started")
    App().mainloop()
