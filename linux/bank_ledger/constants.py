"""Names, categories, keyword lists and file locations shared across the desktop app."""

import os
import sys
from pathlib import Path


def _data_dir():
    if sys.platform == "win32":
        local = os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local"
        return Path(local) / "BankSmsLedger"
    return Path.home() / ".local" / "share" / "bank-sms-ledger"


def _font_candidates():
    if sys.platform == "win32":
        fonts = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
        return [fonts / name for name in ("tahoma.ttf", "segoeui.ttf", "arial.ttf")]
    return [
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
        Path("/usr/share/fonts/TTF/DejaVuSans.ttf"),
        Path("/usr/share/fonts/dejavu/DejaVuSans.ttf"),
    ]


DATA_DIR = _data_dir()
DB_PATH = DATA_DIR / "ledger.db"
LOG_PATH = DATA_DIR / "log" / "bank-sms-ledger.log"
FONT_CANDIDATES = _font_candidates()

DEFAULT_ACCOUNT = "حساب اصلی"
SOURCE_SMS = "پیامک"
SOURCE_PDF = "صورت‌حساب"
SOURCE_MANUAL = "دستی"
SOURCE_EXCEL = "اکسل"

INCOME = "INCOME"
EXPENSE = "EXPENSE"

REVIEW = "نیازمند بازبینی"
OTHER = "سایر"
TRANSFER = "انتقال"
FEE = "کارمزد"
BILLS = "قبوض"
INTERNET = "اینترنت و موبایل"
FOOD = "خوراک و دارو"
SHOPPING = "خرید"
SALARY = "حقوق"
OTHER_INCOME = "درآمد دیگر"
CATEGORIES = [OTHER, FOOD, SHOPPING, BILLS, INTERNET, FEE, TRANSFER, SALARY, OTHER_INCOME]

EXPENSE_WORDS = ["برداشت", "خرید", "پرداخت", "کاهش اعتبار", "withdraw", "debit", "purchase"]
INCOME_WORDS = ["واریز", "دریافت", "افزایش اعتبار", "deposit", "credit", "received"]
KNOWN_BANKS = [
    "شهر", "ملت", "پاسارگاد", "سامان", "ملی", "تجارت", "صادرات", "پارسیان", "کشاورزی", "مسکن", "رفاه",
    "سپه", "مهر", "ایران زمین", "اقتصاد نوین", "پست بانک", "آینده", "سرمایه", "گردشگری", "انصار",
    "کارآفرین", "خاورمیانه", "توسعه تعاون",
]
