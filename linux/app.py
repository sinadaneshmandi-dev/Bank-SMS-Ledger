"""Bank SMS Ledger for Linux: a desktop window over the same kind of ledger as the Android app.

Linux has no access to the phone's SMS, so bank messages are pasted in, and Excel files are imported.
Tk does not join or reorder Persian text, so every label and value shown goes through shape().
"""

import re
import tkinter as tk
from datetime import date
from tkinter import filedialog, messagebox, ttk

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


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(shape("حساب‌داری"))
        self.geometry("860x520")
        self.ledger = Ledger()
        self._build_menu()
        self._build_table()
        self.refresh()

    def _build_menu(self):
        menubar = tk.Menu(self)

        actions = tk.Menu(menubar, tearoff=0)
        actions.add_command(label=shape("افزودن تراکنش"), command=self.add_transaction)
        actions.add_command(label=shape("درج از فایل اکسل"), command=self.import_excel)
        actions.add_command(label=shape("وارد کردن متن پیامک‌های بانکی"), command=self.import_sms)
        actions.add_separator()
        actions.add_command(label=shape("حذف تراکنش انتخاب‌شده"), command=self.delete_selected)
        menubar.add_cascade(label=shape("عملیات"), menu=actions)

        reports = tk.Menu(menubar, tearoff=0)
        reports.add_command(label=shape("گزارش ماهانه"), command=self.show_monthly)
        reports.add_command(label=shape("هزینه‌ها به تفکیک دسته (این ماه)"), command=self.show_category)
        reports.add_command(label=shape("همه تراکنش‌ها"), command=self.show_all)
        menubar.add_cascade(label=shape("گزارش"), menu=reports)

        self.config(menu=menubar)

    def _build_table(self):
        columns = ("day", "type", "amount", "category", "description", "source")
        headings = ("تاریخ", "نوع", "مبلغ", "دسته", "شرح", "منبع")
        self.table = ttk.Treeview(self, columns=columns, show="headings", selectmode="extended")
        for column, heading in zip(columns, headings):
            self.table.heading(column, text=shape(heading))
        self.table.column("description", width=280)
        scrollbar = ttk.Scrollbar(self, orient="vertical", command=self.table.yview)
        self.table.configure(yscrollcommand=scrollbar.set)
        self.table.pack(side="left", fill="both", expand=True, padx=(8, 0), pady=8)
        scrollbar.pack(side="right", fill="y", padx=(0, 8), pady=8)

    def refresh(self):
        self.table.delete(*self.table.get_children())
        for tx in self.ledger.all():
            sign = "+" if tx.type == INCOME else "-"
            self.table.insert(
                "",
                "end",
                iid=str(tx.id),
                values=(
                    tx.day,
                    shape("درآمد" if tx.type == INCOME else "هزینه"),
                    f"{sign}{tx.amount:,}",
                    shape(tx.category),
                    shape(tx.description),
                    shape(tx.source),
                ),
            )

    def add_transaction(self):
        dialog = tk.Toplevel(self)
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

        ttk.Button(dialog, text=shape("ثبت"), command=save).grid(row=len(fields), column=1, sticky="e", padx=8, pady=8)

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
        dialog = tk.Toplevel(self)
        dialog.title(shape("وارد کردن پیامک‌ها"))
        ttk.Label(dialog, text=shape("پیامک‌ها را بچسبانید و بین هر دو پیامک یک خط با --- بگذارید.")).pack(padx=8, pady=8)
        text = tk.Text(dialog, width=64, height=18)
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

        ttk.Button(dialog, text=shape("ثبت"), command=save).pack(pady=8)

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
        window = tk.Toplevel(self)
        window.title(shape(report.title))
        window.geometry("720x460")

        columns = [f"c{i}" for i in range(len(report.header))]
        table = ttk.Treeview(window, columns=columns, show="headings")
        for column, heading in zip(columns, report.header):
            table.heading(column, text=shape(heading))
            table.column(column, anchor="center")
        for row in report.rows:
            table.insert(
                "",
                "end",
                values=[
                    f"{cell:,}" if isinstance(cell, int) else shape(str(cell)) for cell in row
                ],
            )
        table.pack(fill="both", expand=True, padx=8, pady=8)

        buttons = ttk.Frame(window)
        buttons.pack(fill="x", padx=8, pady=(0, 8))
        ttk.Button(buttons, text=shape("خروجی PDF"), command=lambda: self.save_report(report, "pdf")).pack(side="left")
        ttk.Button(buttons, text=shape("خروجی Excel"), command=lambda: self.save_report(report, "xlsx")).pack(
            side="left", padx=8
        )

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
