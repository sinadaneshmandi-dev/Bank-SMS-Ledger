package com.bankledger.app

/**
 * Categories for transactions. A category is guessed from the message text and can be changed by hand.
 * "انتقال" (moves between the user's own cards) is left out of income and expense totals.
 */
object Categories {
    const val REVIEW = "نیازمند بازبینی"
    const val OTHER = "سایر"
    const val TRANSFER = "انتقال"
    const val FEE = "کارمزد"
    const val BILLS = "قبوض"
    const val INTERNET = "اینترنت و موبایل"
    const val FOOD = "خوراک و دارو"
    const val SHOPPING = "خرید"
    const val SALARY = "حقوق"
    const val OTHER_INCOME = "درآمد دیگر"

    val all = listOf(OTHER, FOOD, SHOPPING, BILLS, INTERNET, FEE, TRANSFER, SALARY, OTHER_INCOME)

    private val rules = listOf(
        TRANSFER to Regex("انتقال|افزایش اعتبار|کاهش اعتبار"),
        FEE to Regex("کارمزد"),
        BILLS to Regex("قبض|(?<!\\S)(آب|برق|گاز)(?!\\S)"),
        INTERNET to Regex("اینترنت|شارژ|سیم.?کارت|اپراتور|ارتباطات|بسته (هفتگی|ماهانه|روزانه)|پادیوم"),
        FOOD to Regex("مارکت|سوپر|نانوایی|میوه|کافه|رستوران|غذا|داروخانه|شیرینی|لبنیات|نان"),
        SHOPPING to Regex("خرید|پوشاک|آرایشی|لوازم|کالا|فروشگاه|بازارچه"),
    )
    private val salary = Regex("حقوق")

    fun guess(text: String, type: TxType): String {
        for ((category, regex) in rules) {
            if (regex.containsMatchIn(text)) return category
        }
        return when {
            type == TxType.INCOME && salary.containsMatchIn(text) -> SALARY
            type == TxType.INCOME -> OTHER_INCOME
            else -> OTHER
        }
    }
}
