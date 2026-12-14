"""Forms, the ignored-words list, the logs and the report windows. Each form saves through the store, then calls back."""

import tkinter as tk
from datetime import date, datetime
from tkinter import filedialog, ttk

from ..constants import CATEGORIES, DEFAULT_ACCOUNT, EXPENSE, INCOME, LOG_PATH, OTHER, REVIEW, SOURCE_MANUAL
from ..excel import export_xlsx
from ..logs import logger as log
from ..models import Tx
from ..pdf_export import export_pdf
from ..sms import import_pasted_sms
from ..text import to_amount
from . import notices
from .native_text import display_text
from .theme import BG, FIELD, TEXT
from .widgets import PersianEntry, WrappedPersianLabel


def add_transaction(parent, ledger, account, on_changed):
    """A form for a manual transaction, filed under the selected account."""
    dialog = tk.Toplevel(parent, bg=BG)
    dialog.title("افزودن تراکنش")
    amount_var = tk.StringVar()
    kind_var = tk.StringVar(value="هزینه")
    names = [DEFAULT_ACCOUNT] + ledger.account_names()
    account_var = tk.StringVar(value=display_text(account or (names[1] if len(names) > 1 else DEFAULT_ACCOUNT)))
    category_var = tk.StringVar(value=display_text(OTHER))
    description_entry = PersianEntry(dialog, width=40)
    description_entry.after_idle(description_entry.focus_set)
    fields = [
        ("حساب", ttk.Combobox(dialog, textvariable=account_var, values=[display_text(n) for n in names], state="readonly")),
        ("مبلغ (تومان)", ttk.Entry(dialog, textvariable=amount_var)),
        ("نوع", ttk.Combobox(dialog, textvariable=kind_var, values=["هزینه", "درآمد"], state="readonly")),
        ("دسته", ttk.Combobox(dialog, textvariable=category_var, values=[display_text(n) for n in CATEGORIES], state="readonly")),
        ("شرح", description_entry),
    ]
    _grid_fields(dialog, fields)

    def save():
        amount = to_amount(amount_var.get())
        if amount is None or amount <= 0:
            notices.showerror("خطا", "مبلغ معتبر وارد کنید.", parent=dialog)
            return
        kind = INCOME if kind_var.get() == "درآمد" else EXPENSE
        raw_account = account_var.get().strip()
        name = next((n for n in names if raw_account in (n, display_text(n))), DEFAULT_ACCOUNT)
        category = next((n for n in CATEGORIES if category_var.get() == display_text(n)), OTHER)
        stored_account = ledger.ensure_account(name)
        ledger.insert(Tx(0, date.today().isoformat(), amount, kind, category,
                         description_entry.get().strip(), SOURCE_MANUAL, None, stored_account))
        log.info("manual transaction added: %s %s %s", kind, amount, stored_account)
        on_changed()
        dialog.destroy()

    ttk.Button(dialog, text=display_text("ثبت"), style="Accent.TButton", command=save).grid(
        row=len(fields), column=1, sticky="e", padx=8, pady=8
    )


def edit_transaction(parent, ledger, tx, on_changed):
    """A form to change a transaction, or delete it. A deleted message is not read again."""
    dialog = tk.Toplevel(parent, bg=BG)
    dialog.title("ویرایش تراکنش")
    day_var = tk.StringVar(value=tx.day)
    amount_var = tk.StringVar(value=str(tx.amount))
    kind_var = tk.StringVar(value="درآمد" if tx.type == INCOME else "هزینه")
    account_names = list(dict.fromkeys([DEFAULT_ACCOUNT] + ledger.account_names() + [tx.account]))
    initial_category = OTHER if tx.category == REVIEW else tx.category
    category_names = list(dict.fromkeys([initial_category] + CATEGORIES))
    account_var = tk.StringVar(value=display_text(tx.account))
    category_var = tk.StringVar(value=display_text(initial_category))
    description_entry = PersianEntry(dialog, width=48)
    description_entry.set_text(tx.description)
    fields = [
        ("تاریخ (سال-ماه-روز)", ttk.Entry(dialog, textvariable=day_var)),
        ("مبلغ (تومان)", ttk.Entry(dialog, textvariable=amount_var)),
        ("نوع", ttk.Combobox(dialog, textvariable=kind_var, values=["هزینه", "درآمد"], state="readonly")),
        ("دسته", ttk.Combobox(dialog, textvariable=category_var,
                              values=[display_text(n) for n in category_names], state="readonly")),
        ("حساب", ttk.Combobox(dialog, textvariable=account_var,
                              values=[display_text(n) for n in account_names], state="readonly")),
        ("شرح", description_entry),
    ]
    row_offset = 0
    if tx.category == REVIEW:
        ttk.Label(dialog, text=display_text("این پیامک قدیمی بازبینی نشده است؛ دسته را بررسی کنید.")).grid(
            row=0, column=0, columnspan=2, sticky="e", padx=8, pady=4
        )
        row_offset = 1
    _grid_fields(dialog, fields, first_row=row_offset)

    def save():
        amount = to_amount(amount_var.get())
        day = _parse_day(day_var.get())
        if amount is None or amount <= 0 or day is None:
            notices.showerror("خطا", "تاریخ یا مبلغ معتبر وارد کنید.", parent=dialog)
            return
        category = next((name for name in category_names if category_var.get() == display_text(name)), tx.category)
        account_name = next((name for name in account_names if account_var.get() == display_text(name)), tx.account)
        updated = Tx(
            tx.id, day, amount, INCOME if kind_var.get() == "درآمد" else EXPENSE,
            category, description_entry.get().strip(), tx.source, tx.balance,
            ledger.ensure_account(account_name), tx.key,
        )
        ledger.update(updated)
        log.info("transaction edited: %s", tx.id)
        on_changed()
        dialog.destroy()

    def delete():
        ledger.delete(tx.id)
        on_changed()
        dialog.destroy()

    button_row = len(fields) + row_offset
    ttk.Button(dialog, text=display_text("حذف"), command=delete).grid(row=button_row, column=0, padx=8, pady=8)
    ttk.Button(dialog, text=display_text("ذخیره"), style="Accent.TButton", command=save).grid(
        row=button_row, column=1, sticky="e", padx=8, pady=8
    )


def ignored_words(parent, ledger):
    """The words that make a message be skipped on the next import. Words can be added and removed here."""
    dialog = tk.Toplevel(parent, bg=BG)
    dialog.title("پیامک‌های نادیده‌گرفته‌شده")
    dialog.geometry("430x360")
    ttk.Label(dialog, text=display_text("پیامک دارای این واژه‌ها در واردسازی بعدی نادیده گرفته می‌شود.")).pack(padx=8, pady=8)
    entry = PersianEntry(dialog, width=36)
    entry.pack(fill="x", padx=8, pady=4)
    tree = ttk.Treeview(dialog, columns=("word",), show="headings", selectmode="extended", style="Ledger.Treeview")
    tree.heading("word", text=display_text("کلمه"))
    tree.pack(fill="both", expand=True, padx=8, pady=4)

    def refresh_words():
        tree.delete(*tree.get_children())
        for index, word in enumerate(ledger.ignored_words()):
            tree.insert("", "end", iid=str(index), values=(display_text(word),))

    def add_word():
        word = entry.get().strip()
        if word:
            ledger.add_ignored_word(word)
            entry.set_text("")
            refresh_words()

    def remove_words():
        words = ledger.ignored_words()
        for iid in tree.selection():
            index = int(iid)
            if index < len(words):
                ledger.remove_ignored_word(words[index])
        refresh_words()

    buttons = ttk.Frame(dialog)
    buttons.pack(fill="x", padx=8, pady=8)
    ttk.Button(buttons, text=display_text("افزودن"), command=add_word).pack(side="right")
    ttk.Button(buttons, text=display_text("حذف انتخاب‌شده"), command=remove_words).pack(side="right", padx=6)
    refresh_words()


def add_account(parent, ledger, on_saved):
    """A form for a new account. on_saved receives its name."""
    dialog = tk.Toplevel(parent, bg=BG)
    dialog.title("افزودن حساب")
    name_entry = PersianEntry(dialog, width=30)
    ttk.Label(dialog, text=display_text("نام حساب (مثلاً بانک شهر)")).grid(row=0, column=0, padx=8, pady=8)
    name_entry.grid(row=0, column=1, padx=8, pady=8)
    name_entry.after_idle(name_entry.focus_set)

    def save():
        name = name_entry.get().strip()
        if not name:
            return
        ledger.ensure_account(name)
        log.info("account created: %s", name)
        on_saved(name)
        dialog.destroy()

    ttk.Button(dialog, text=display_text("ثبت"), style="Accent.TButton", command=save).grid(
        row=1, column=1, sticky="e", padx=8, pady=8
    )


def paste_sms(parent, ledger, account, on_changed):
    """A box for pasting bank messages, separated by lines of ---."""
    dialog = tk.Toplevel(parent, bg=BG)
    dialog.title("وارد کردن پیامک بانکی")
    ttk.Label(dialog, text=display_text("پیامک‌ها را بچسبانید و بین هر دو پیامک یک خط با --- بگذارید.")).pack(padx=8, pady=8)
    text = tk.Text(dialog, width=64, height=18, bg=FIELD, fg=TEXT, insertbackground=TEXT,
                   relief="flat", padx=8, pady=8)
    text.pack(padx=8)

    def save():
        added = import_pasted_sms(ledger, text.get("1.0", "end"), account)
        on_changed()
        dialog.destroy()
        notices.showinfo("انجام شد", f"{added} تراکنش اضافه شد.", parent=parent)

    ttk.Button(dialog, text=display_text("ثبت"), style="Accent.TButton", command=save).pack(pady=8)


def show_report_window(parent, report):
    """The report as a table, with buttons to save it as PDF or Excel."""
    window = tk.Toplevel(parent, bg=BG)
    window.title(report.title)
    window.geometry("780x480")
    ttk.Label(window, text=display_text(report.title), anchor="e").pack(fill="x", padx=12, pady=(10, 0))

    columns = [f"c{i}" for i in range(len(report.header))]
    table = ttk.Treeview(window, columns=columns, show="headings", style="Ledger.Treeview")
    for column, heading in zip(columns, report.header):
        table.heading(column, text=display_text(heading))
        table.column(column, anchor="center")
    for row in report.rows:
        table.insert("", "end", values=[f"{cell:,}" if isinstance(cell, int) else display_text(str(cell)) for cell in row])

    buttons = ttk.Frame(window)
    buttons.pack(side="bottom", fill="x", padx=8, pady=(0, 8))
    ttk.Button(buttons, text=display_text("خروجی PDF"), style="Accent.TButton",
               command=lambda: save_report(window, report, "pdf")).pack(side="right")
    ttk.Button(buttons, text=display_text("خروجی اکسل"), style="Side.TButton",
               command=lambda: save_report(window, report, "xlsx")).pack(side="right", padx=8)
    if report.note:
        WrappedPersianLabel(window, report.note).pack(side="bottom", fill="x", padx=8, pady=(0, 8))
    table.pack(fill="both", expand=True, padx=8, pady=8)


def save_report(parent, report, kind):
    path = filedialog.asksaveasfilename(parent=parent, defaultextension=f".{kind}",
                                        initialfile=f"{report.title}.{kind}")
    if not path:
        return
    if kind == "pdf":
        export_pdf(report, path)
    else:
        export_xlsx(report, path)
    log.info("report exported as %s to %s", kind, path)
    notices.showinfo("ذخیره شد", path, parent=parent)


def show_logs(parent):
    """The end of the log file, newest lines last."""
    for handler in log.handlers:
        handler.flush()
    window = tk.Toplevel(parent, bg=BG)
    window.title("لاگ‌ها")
    window.geometry("860x500")
    text = tk.Text(window, bg=FIELD, fg=TEXT, insertbackground=TEXT, relief="flat", padx=8, pady=8, wrap="none")
    text.pack(fill="both", expand=True, padx=8, pady=8)
    try:
        text.insert("1.0", "\n".join(LOG_PATH.read_text(encoding="utf-8").splitlines()[-400:]))
    except FileNotFoundError:
        text.insert("1.0", "هنوز لاگی ثبت نشده است.")
    text.see("end")
    ttk.Label(window, text=display_text(f"مسیر فایل: {LOG_PATH}")).pack(pady=(0, 6))


def _grid_fields(dialog, fields, first_row=0):
    for row, (label, widget) in enumerate(fields, start=first_row):
        ttk.Label(dialog, text=display_text(label)).grid(row=row, column=0, sticky="e", padx=8, pady=4)
        widget.grid(row=row, column=1, sticky="we", padx=8, pady=4)


def _parse_day(text):
    try:
        return datetime.strptime(text.strip(), "%Y-%m-%d").date().isoformat()
    except ValueError:
        return None
