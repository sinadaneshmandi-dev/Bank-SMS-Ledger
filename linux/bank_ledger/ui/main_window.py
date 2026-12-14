"""The main window: accounts, the ledger table, the charts, the menus, and the actions behind them."""

import tkinter as tk
from tkinter import filedialog, ttk

from PIL import ImageTk

from .. import __version__
from ..analysis import account_balance, countable, current_month, total_balance
from ..constants import EXPENSE, INCOME, LOG_PATH
from ..excel import import_xlsx
from ..icon import ledger_icon
from ..logs import logger as log
from ..reports import all_report, category_report, monthly_report, savings_report
from ..statement import import_statement_pdf
from ..store import Ledger
from . import dialogs, notices, theme
from .charts import ChartArea
from .native_text import display_text
from .theme import BALANCE_COLOR, BG, CARD, EXPENSE_COLOR, INCOME_COLOR, PANEL, TEXT

ALL_ACCOUNTS = "همه حساب‌ها"


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(f"Bank SMS Ledger {__version__}")
        self.app_icons = [ImageTk.PhotoImage(ledger_icon(size), master=self) for size in (16, 32, 48, 64)]
        self.iconphoto(True, *self.app_icons)
        self.geometry("1180x720")
        self.configure(bg=BG)
        self.ledger = Ledger()
        self.account_var = ALL_ACCOUNTS
        self.value_font = theme.apply_style(self)
        self._build_menu()
        self._build_layout()
        self.changed()

    def report_callback_exception(self, exc_type, exc_value, exc_traceback):
        """Tk calls this for errors inside buttons and menus, so they are logged and shown as well."""
        report_crash(exc_type, exc_value, exc_traceback)

    # ---------- layout ----------

    def _build_menu(self):
        menubar = tk.Menu(self, **theme.MENU_STYLE)

        actions = tk.Menu(menubar, **theme.MENU_STYLE)
        actions.add_command(label=display_text("افزودن تراکنش"), command=self.add_transaction)
        actions.add_command(label=display_text("ویرایش تراکنش انتخاب‌شده"), command=self.edit_selected)
        actions.add_command(label=display_text("افزودن حساب"), command=self.add_account)
        actions.add_command(label=display_text("درج از فایل اکسل"), command=self.import_excel)
        actions.add_command(label=display_text("درج از PDF صورت‌حساب"), command=self.import_pdf)
        actions.add_command(label=display_text("وارد کردن متن پیامک‌های بانکی"), command=self.import_sms)
        actions.add_command(label=display_text("پیامک‌های نادیده‌گرفته‌شده"), command=self.ignored_words_dialog)
        actions.add_separator()
        actions.add_command(label=display_text("حذف تراکنش انتخاب‌شده"), command=self.delete_selected)
        menubar.add_cascade(label=display_text("عملیات"), menu=actions)

        reports = tk.Menu(menubar, **theme.MENU_STYLE)
        reports.add_command(label=display_text("گزارش پس‌انداز"), command=self.show_savings)
        reports.add_command(label=display_text("گزارش ماهانه"), command=self.show_monthly)
        reports.add_command(label=display_text("درآمد و هزینه به تفکیک دسته (این ماه)"), command=self.show_category)
        reports.add_command(label=display_text("همه تراکنش‌ها"), command=self.show_all)
        menubar.add_cascade(label=display_text("گزارش"), menu=reports)

        tools = tk.Menu(menubar, **theme.MENU_STYLE)
        tools.add_command(label=display_text("نمایش لاگ‌ها"), command=self.show_logs)
        menubar.add_cascade(label=display_text("ابزارها"), menu=tools)

        self.config(menu=menubar)

    def _build_layout(self):
        sidebar = ttk.Frame(self, style="Panel.TFrame", width=230)
        sidebar.pack(side="right", fill="y")
        sidebar.pack_propagate(False)
        tk.Label(sidebar, text=display_text("حساب‌داری"), bg=PANEL, fg=TEXT, font=self.value_font).pack(pady=(24, 14))

        ttk.Label(sidebar, text=display_text("حساب"), style="Muted.TLabel").pack(anchor="e", padx=16)
        self.account_box = ttk.Combobox(sidebar, state="readonly")
        self.account_box.pack(fill="x", padx=12, pady=4)
        self.account_box.bind("<<ComboboxSelected>>", self._on_account_changed)
        ttk.Button(sidebar, text=display_text("افزودن حساب"), style="Side.TButton", command=self.add_account).pack(
            fill="x", padx=12, pady=3
        )

        ttk.Label(sidebar, text=display_text("عملیات"), style="Muted.TLabel").pack(anchor="e", padx=16, pady=(16, 0))
        for label, command in [
            ("افزودن تراکنش", self.add_transaction),
            ("ویرایش تراکنش انتخاب‌شده", self.edit_selected),
            ("درج از فایل اکسل", self.import_excel),
            ("درج از PDF صورت‌حساب", self.import_pdf),
            ("پیامک‌های بانکی", self.import_sms),
            ("کلمات نادیده‌گرفته‌شده", self.ignored_words_dialog),
            ("حذف انتخاب‌شده", self.delete_selected),
        ]:
            ttk.Button(sidebar, text=display_text(label), style="Side.TButton", command=command).pack(fill="x", padx=12, pady=3)

        ttk.Label(sidebar, text=display_text("گزارش‌ها"), style="Muted.TLabel").pack(anchor="e", padx=16, pady=(16, 0))
        for label, command in [
            ("گزارش پس‌انداز", self.show_savings),
            ("گزارش ماهانه", self.show_monthly),
            ("درآمد و هزینه به تفکیک دسته", self.show_category),
            ("همه تراکنش‌ها", self.show_all),
        ]:
            ttk.Button(sidebar, text=display_text(label), style="Side.TButton", command=command).pack(fill="x", padx=12, pady=3)

        ttk.Button(sidebar, text=display_text("لاگ‌ها"), style="Side.TButton", command=self.show_logs).pack(
            side="bottom", fill="x", padx=12, pady=14
        )

        main = ttk.Frame(self)
        main.pack(side="left", fill="both", expand=True, padx=16, pady=16)

        cards = ttk.Frame(main)
        cards.pack(fill="x", pady=(0, 14))
        self.balance_value = self._card(cards, "موجودی (تومان)", BALANCE_COLOR)
        self.income_value = self._card(cards, "درآمد این ماه (تومان)", INCOME_COLOR)
        self.expense_value = self._card(cards, "هزینه این ماه (تومان)", EXPENSE_COLOR)

        self.notebook = ttk.Notebook(main)
        self.notebook.pack(fill="both", expand=True)

        ledger_tab = ttk.Frame(self.notebook)
        self.notebook.add(ledger_tab, text=display_text("تراکنش‌ها"))
        columns = ("day", "account", "type", "amount", "balance", "category", "description")
        headings = ("تاریخ", "حساب", "نوع", "مبلغ (تومان)", "موجودی (تومان)", "دسته", "شرح")
        self.table = ttk.Treeview(ledger_tab, columns=columns, show="headings", selectmode="extended",
                                  style="Ledger.Treeview")
        for column, heading in zip(columns, headings):
            self.table.heading(column, text=display_text(heading))
            self.table.column(column, anchor="center")
        self.table.column("description", anchor="e", width=240)
        scrollbar = ttk.Scrollbar(ledger_tab, orient="vertical", command=self.table.yview)
        self.table.configure(yscrollcommand=scrollbar.set)
        self.table.bind("<Double-1>", self.edit_selected)
        self.table.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        charts_tab = ttk.Frame(self.notebook)
        self.notebook.add(charts_tab, text=display_text("نمودارها"))
        self.chart_area = ChartArea(charts_tab)
        self.chart_area.pack(fill="both", expand=True)

    def _card(self, parent, title, color):
        frame = ttk.Frame(parent, style="Card.TFrame", padding=(16, 12))
        frame.pack(side="right", fill="x", expand=True, padx=(10, 0))
        ttk.Label(frame, text=display_text(title), style="CardTitle.TLabel").pack(anchor="e")
        value = tk.Label(frame, text="", bg=CARD, fg=color, font=self.value_font, anchor="e")
        value.pack(fill="x", pady=(6, 0))
        return value

    # ---------- data ----------

    def changed(self):
        """Call after the ledger changes: refreshes the account list, the table, the cards and the charts."""
        self._refresh_accounts()
        self.refresh()

    def _refresh_accounts(self):
        names = [ALL_ACCOUNTS] + self.ledger.account_names()
        self.account_box.configure(values=[display_text(name) for name in names])
        if self.account_var not in names:
            self.account_var = ALL_ACCOUNTS
        self.account_box.set(display_text(self.account_var))

    def _on_account_changed(self, _event=None):
        # The box shows display text, so map the selection back to the stored account name
        for name in [ALL_ACCOUNTS] + self.ledger.account_names():
            if display_text(name) == self.account_box.get():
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
                    display_text(tx.account),
                    display_text("درآمد" if tx.type == INCOME else "هزینه"),
                    f"{sign}{tx.amount:,}",
                    "" if tx.balance is None else f"{tx.balance:,}",
                    display_text(tx.category),
                    display_text(tx.description),
                ),
            )
        self._update_cards(txs)
        self.chart_area.draw(txs, self.selected_account())

    def _update_cards(self, txs):
        # All accounts: each account's balance is worked out on its own, then added up
        if self.selected_account() is None:
            balance = total_balance(self.ledger.all())
        else:
            balance = account_balance(txs)
        this_month = current_month()
        counted = countable(txs)
        income = sum(tx.amount for tx in counted if tx.type == INCOME and tx.day[:7] == this_month)
        expense = sum(tx.amount for tx in counted if tx.type == EXPENSE and tx.day[:7] == this_month)
        self.balance_value.config(text=display_text(f"{balance:,} تومان"))
        self.income_value.config(text=f"{income:,}")
        self.expense_value.config(text=f"{expense:,}")

    # ---------- actions ----------

    def add_transaction(self):
        dialogs.add_transaction(self, self.ledger, self.selected_account(), self.changed)

    def edit_selected(self, _event=None):
        selected = self.table.selection()
        if not selected:
            notices.showinfo("تراکنش", "ابتدا یک تراکنش را انتخاب کنید.", parent=self)
            return
        tx_id = int(selected[0])
        tx = next((item for item in self.current_txs() if item.id == tx_id), None)
        if tx is not None:
            dialogs.edit_transaction(self, self.ledger, tx, self.changed)

    def add_account(self):
        dialogs.add_account(self, self.ledger, self._account_added)

    def _account_added(self, name):
        self.account_var = name
        self.changed()

    def ignored_words_dialog(self):
        dialogs.ignored_words(self, self.ledger)

    def import_sms(self):
        dialogs.paste_sms(self, self.ledger, self.selected_account(), self.changed)

    def import_excel(self):
        path = filedialog.askopenfilename(parent=self, filetypes=[("Excel", "*.xlsx")])
        if not path:
            return
        try:
            added = import_xlsx(self.ledger, path, self.selected_account())
        except Exception as exc:
            log.exception("excel import failed: %s", exc)
            notices.showerror("خطا", f"فایل اکسل خوانده نشد:\n{exc}", parent=self)
            return
        log.info("excel import: %s rows added from %s", added, path)
        self.changed()
        notices.showinfo("انجام شد", f"{added} تراکنش از اکسل اضافه شد.", parent=self)

    def import_pdf(self):
        account = self.selected_account()
        if account is None:
            notices.showwarning("حساب", "اول یک حساب را از فهرست کنار صفحه انتخاب کنید.", parent=self)
            return
        path = filedialog.askopenfilename(parent=self, filetypes=[("PDF", "*.pdf")])
        if not path:
            return
        try:
            added, duplicates, skipped, breaks = import_statement_pdf(self.ledger, path, account)
        except Exception as exc:
            log.exception("pdf import failed: %s", exc)
            notices.showerror("خطا", f"صورت‌حساب خوانده نشد:\n{exc}", parent=self)
            return
        self.changed()
        lines = [f"تراکنش‌های اضافه‌شده: {added}", f"تراکنش‌های تکراری: {duplicates}"]
        if skipped:
            lines.append(f"ردیف‌های خوانده‌نشده: {skipped}")
        if breaks:
            lines.append(f"اختلاف در زنجیرهٔ موجودی: {breaks} مورد؛ لاگ را ببینید.")
        notices.showinfo("انجام شد", "\n".join(lines), parent=self)

    def delete_selected(self):
        selected = self.table.selection()
        if not selected:
            return
        if not notices.askyesno(
            "حذف تراکنش",
            "تراکنش حذف می‌شود؛ پیامک بانکی حذف‌شده در واردسازی دوباره اضافه نخواهد شد.",
            parent=self,
        ):
            return
        for iid in selected:
            self.ledger.delete(int(iid))
        self.refresh()

    def show_savings(self):
        dialogs.show_report_window(self, savings_report(self.current_txs()))

    def show_monthly(self):
        dialogs.show_report_window(self, monthly_report(self.current_txs()))

    def show_category(self):
        dialogs.show_report_window(self, category_report(self.current_txs(), current_month()))

    def show_all(self):
        dialogs.show_report_window(self, all_report(self.current_txs()))

    def show_logs(self):
        dialogs.show_logs(self)


def report_crash(exc_type, exc_value, exc_traceback):
    """Writes an unexpected failure to the log file and shows it in a dialog."""
    log.critical("unexpected error", exc_info=(exc_type, exc_value, exc_traceback))
    notices.showerror(
        "خطا",
        f"{exc_type.__name__}: {exc_value}\n\n"
        f"جزئیات در فایل لاگ ثبت شد:\n{LOG_PATH}",
    )
