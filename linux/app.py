"""Bank SMS Ledger for Linux: a desktop window over the same kind of ledger as the Android app.

Linux has no access to the phone's SMS, so bank messages are pasted in, and Excel files are imported.
Tk does not join or reorder Persian text, so every Persian label and value shown goes through shape().
"""

import re
import tkinter as tk
from datetime import date
from tkinter import filedialog, messagebox, ttk
from tkinter import font as tkfont

from ledger import (
    EXPENSE,
    INCOME,
    Ledger,
    Tx,
    all_report,
    category_report,
    export_pdf,
    export_xlsx,
    import_xlsx,
    monthly_report,
    parse_sms,
    shape,
    to_amount,
)

SMS_SEPARATOR = re.compile(r"^\s*---\s*$", re.MULTILINE)

# Dark palette: a dark background with light text, and separate colours for income, expense and balance
BG = "#0f1420"
PANEL = "#171d2b"
CARD = "#1f2739"
FIELD = "#252e42"
SELECT = "#34446b"
TEXT = "#e6e9f2"
MUTED = "#8c96ab"
ACCENT = "#6c8cff"
INCOME_COLOR = "#34d399"
EXPENSE_COLOR = "#f87171"
BALANCE_COLOR = "#60a5fa"


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(shape("حساب‌داری"))
        self.geometry("1080x640")
        self.configure(bg=BG)
        self.ledger = Ledger()
        self._apply_style()
        self._build_menu()
        self._build_layout()
        self.refresh()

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
        style.configure("Side.TButton", background=PANEL, foreground=TEXT, borderwidth=0, focusthickness=0, padding=(14, 10))
        style.map("Side.TButton", background=[("active", SELECT), ("pressed", ACCENT)])
        style.configure("Accent.TButton", background=ACCENT, foreground="#ffffff", borderwidth=0, focusthickness=0, padding=(14, 8))
        style.map("Accent.TButton", background=[("active", "#8aa4ff")])
        style.configure("TEntry", fieldbackground=FIELD, foreground=TEXT, insertcolor=TEXT, bordercolor=SELECT)
        style.configure("TCombobox", fieldbackground=FIELD, foreground=TEXT, background=FIELD, arrowcolor=TEXT)
        style.map("TCombobox", fieldbackground=[("readonly", FIELD)], foreground=[("readonly", TEXT)])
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
        actions.add_command(label=shape("درج از فایل اکسل"), command=self.import_excel)
        actions.add_command(label=shape("وارد کردن متن پیامک‌های بانکی"), command=self.import_sms)
        actions.add_separator()
        actions.add_command(label=shape("حذف تراکنش انتخاب‌شده"), command=self.delete_selected)
        menubar.add_cascade(label=shape("عملیات"), menu=actions)

        reports = tk.Menu(menubar, **menu_style)
        reports.add_command(label=shape("گزارش ماهانه"), command=self.show_monthly)
        reports.add_command(label=shape("هزینه‌ها به تفکیک دسته (این ماه)"), command=self.show_category)
        reports.add_command(label=shape("همه تراکنش‌ها"), command=self.show_all)
        menubar.add_cascade(label=shape("گزارش"), menu=reports)

        self.config(menu=menubar)

    def _build_layout(self):
        sidebar = ttk.Frame(self, style="Panel.TFrame", width=220)
        sidebar.pack(side="right", fill="y")
        sidebar.pack_propagate(False)
        tk.Label(sidebar, text=shape("حساب‌داری"), bg=PANEL, fg=TEXT, font=self.value_font).pack(pady=(24, 16))

        ttk.Label(sidebar, text=shape("عملیات"), style="Muted.TLabel").pack(anchor="e", padx=16)
        for label, command in [
            ("افزودن تراکنش", self.add_transaction),
            ("درج از فایل اکسل", self.import_excel),
            ("پیامک‌های بانکی", self.import_sms),
            ("حذف انتخاب‌شده", self.delete_selected),
        ]:
            ttk.Button(sidebar, text=shape(label), style="Side.TButton", command=command).pack(fill="x", padx=12, pady=3)

        ttk.Label(sidebar, text=shape("گزارش‌ها"), style="Muted.TLabel").pack(anchor="e", padx=16, pady=(18, 0))
        for label, command in [
            ("گزارش ماهانه", self.show_monthly),
            ("هزینه‌ها به تفکیک دسته", self.show_category),
            ("همه تراکنش‌ها", self.show_all),
        ]:
            ttk.Button(sidebar, text=shape(label), style="Side.TButton", command=command).pack(fill="x", padx=12, pady=3)

        main = ttk.Frame(self)
        main.pack(side="left", fill="both", expand=True, padx=16, pady=16)

        cards = ttk.Frame(main)
        cards.pack(fill="x", pady=(0, 16))
        self.balance_value = self._card(cards, "موجودی حساب (آخرین پیامک)", BALANCE_COLOR)
        self.income_value = self._card(cards, "درآمد این ماه", INCOME_COLOR)
        self.expense_value = self._card(cards, "هزینه این ماه", EXPENSE_COLOR)
        self.net_value = self._card(cards, "مانده این ماه", TEXT)

        table_frame = ttk.Frame(main)
        table_frame.pack(fill="both", expand=True)
        columns = ("day", "type", "amount", "balance", "category", "description", "source")
        headings = ("تاریخ", "نوع", "مبلغ", "موجودی", "دسته", "شرح", "منبع")
        self.table = ttk.Treeview(table_frame, columns=columns, show="headings", selectmode="extended", style="Ledger.Treeview")
        for column, heading in zip(columns, headings):
            self.table.heading(column, text=shape(heading))
            self.table.column(column, anchor="center")
        self.table.column("description", anchor="e", width=260)
        scrollbar = ttk.Scrollbar(table_frame, orient="vertical", command=self.table.yview)
        self.table.configure(yscrollcommand=scrollbar.set)
        self.table.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

    def _card(self, parent, title, color):
        frame = ttk.Frame(parent, style="Card.TFrame", padding=(16, 12))
        frame.pack(side="right", fill="x", expand=True, padx=(10, 0))
        ttk.Label(frame, text=shape(title), style="CardTitle.TLabel").pack(anchor="e")
        value = tk.Label(frame, text="", bg=CARD, fg=color, font=self.value_font, anchor="e")
        value.pack(fill="x", pady=(6, 0))
        return value

    def refresh(self):
        txs = self.ledger.all()
        self.table.delete(*self.table.get_children())
        for tx in txs:
            sign = "+" if tx.type == INCOME else "-"
            self.table.insert(
                "",
                "end",
                iid=str(tx.id),
                values=(
                    tx.day,
                    shape("درآمد" if tx.type == INCOME else "هزینه"),
                    f"{sign}{tx.amount:,}",
                    "" if tx.balance is None else f"{tx.balance:,}",
                    shape(tx.category),
                    shape(tx.description),
                    shape(tx.source),
                ),
            )
        self._update_cards(txs)

    def _update_cards(self, txs):
        balance = next((tx.balance for tx in txs if tx.balance is not None), None)
        this_month = date.today().strftime("%Y-%m")
        income = sum(tx.amount for tx in txs if tx.type == INCOME and tx.day[:7] == this_month)
        expense = sum(tx.amount for tx in txs if tx.type == EXPENSE and tx.day[:7] == this_month)
        self.balance_value.config(text="—" if balance is None else shape(f"{balance:,} ریال"))
        self.income_value.config(text=f"{income:,}")
        self.expense_value.config(text=f"{expense:,}")
        self.net_value.config(text=f"{income - expense:,}")

    def add_transaction(self):
        dialog = tk.Toplevel(self, bg=BG)
        dialog.title(shape("تراکنش جدید"))

        amount_var = tk.StringVar()
        kind_var = tk.StringVar(value="هزینه")
        category_var = tk.StringVar()
        description_var = tk.StringVar()

        fields = [
            ("مبلغ", ttk.Entry(dialog, textvariable=amount_var)),
            ("نوع", ttk.Combobox(dialog, textvariable=kind_var, values=["هزینه", "درآمد"], state="readonly")),
            ("دسته (پیش‌فرض: سایر)", ttk.Entry(dialog, textvariable=category_var)),
            ("شرح", ttk.Entry(dialog, textvariable=description_var)),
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
            self.ledger.insert(
                Tx(0, date.today().isoformat(), amount, kind, category_var.get().strip() or "سایر",
                   description_var.get().strip(), "دستی")
            )
            self.refresh()
            dialog.destroy()

        ttk.Button(dialog, text=shape("ثبت"), style="Accent.TButton", command=save).grid(
            row=len(fields), column=1, sticky="e", padx=8, pady=8
        )

    def import_excel(self):
        path = filedialog.askopenfilename(filetypes=[("Excel", "*.xlsx")])
        if not path:
            return
        try:
            added = import_xlsx(self.ledger, path)
        except Exception as exc:
            messagebox.showerror(shape("خطا"), shape("فایل اکسل خوانده نشد:") + f"\n{exc}")
            return
        self.refresh()
        messagebox.showinfo(shape("انجام شد"), shape(f"{added} تراکنش از اکسل اضافه شد"))

    def import_sms(self):
        dialog = tk.Toplevel(self, bg=BG)
        dialog.title(shape("وارد کردن پیامک‌ها"))
        ttk.Label(dialog, text=shape("پیامک‌ها را بچسبانید و بین هر دو پیامک یک خط با --- بگذارید.")).pack(padx=8, pady=8)
        text = tk.Text(dialog, width=64, height=18, bg=FIELD, fg=TEXT, insertbackground=TEXT, relief="flat", padx=8, pady=8)
        text.pack(padx=8)

        def save():
            today = date.today().isoformat()
            added = 0
            for body in SMS_SEPARATOR.split(text.get("1.0", "end")):
                parsed = parse_sms(body.strip(), today)
                if parsed and self.ledger.insert(*parsed):
                    added += 1
            self.refresh()
            dialog.destroy()
            messagebox.showinfo(shape("انجام شد"), shape(f"{added} تراکنش اضافه شد"))

        ttk.Button(dialog, text=shape("ثبت"), style="Accent.TButton", command=save).pack(pady=8)

    def delete_selected(self):
        for iid in self.table.selection():
            self.ledger.delete(int(iid))
        self.refresh()

    def show_monthly(self):
        self.show_report(monthly_report(self.ledger.all()))

    def show_category(self):
        self.show_report(category_report(self.ledger.all(), date.today().strftime("%Y-%m")))

    def show_all(self):
        self.show_report(all_report(self.ledger.all()))

    def show_report(self, report):
        window = tk.Toplevel(self, bg=BG)
        window.title(shape(report.title))
        window.geometry("760x480")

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
        messagebox.showinfo(shape("ذخیره شد"), path)


if __name__ == "__main__":
    App().mainloop()
