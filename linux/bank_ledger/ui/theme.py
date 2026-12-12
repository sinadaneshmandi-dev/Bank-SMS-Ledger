"""Colours and ttk styles: one dark palette, so text stays readable and colours mean the same thing everywhere."""

from tkinter import font as tkfont
from tkinter import ttk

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
MENU_STYLE = {"tearoff": 0, "bg": PANEL, "fg": TEXT, "activebackground": ACCENT, "activeforeground": "#ffffff"}


def apply_style(root):
    """Styles the ttk widgets, and returns the bold font used for the figures."""
    style = ttk.Style(root)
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
    return tkfont.Font(root, size=16, weight="bold")
