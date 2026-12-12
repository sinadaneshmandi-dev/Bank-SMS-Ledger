"""Guesses a transaction's category from the text of its message."""

from .constants import BILLS, FEE, FOOD, INCOME, INTERNET, OTHER, OTHER_INCOME, SALARY, SHOPPING, TRANSFER
from .text import normalize_text

_RULES = [
    (TRANSFER, ("انتقال", "افزایش اعتبار", "کاهش اعتبار")),
    (FEE, ("کارمزد",)),
    (BILLS, ("قبض", "آب", "برق", "گاز")),
    (INTERNET, ("اینترنت", "شارژ", "سیم کارت", "اپراتور", "ارتباطات", "بسته ماهانه")),
    (FOOD, ("مارکت", "سوپر", "نانوایی", "میوه", "کافه", "رستوران", "غذا", "داروخانه", "شیرینی", "لبنیات", "نان")),
    (SHOPPING, ("خرید", "پوشاک", "آرایشی", "لوازم", "کالا", "فروشگاه", "بازارچه")),
]


def guess_category(text, kind):
    """Guesses a category from the bank description. Users can change it later."""
    normalized = normalize_text(text)
    for category, words in _RULES:
        if any(word in normalized for word in words):
            return category
    if kind == INCOME:
        return SALARY if "حقوق" in normalized else OTHER_INCOME
    return OTHER
