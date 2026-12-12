"""Names, categories, keyword lists and file locations shared across the Linux app."""

from pathlib import Path

DATA_DIR = Path.home() / ".local" / "share" / "bank-sms-ledger"
DB_PATH = DATA_DIR / "ledger.db"
LOG_PATH = DATA_DIR / "log" / "bank-sms-ledger.log"
FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/TTF/DejaVuSans.ttf",
    "/usr/share/fonts/dejavu/DejaVuSans.ttf",
]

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
