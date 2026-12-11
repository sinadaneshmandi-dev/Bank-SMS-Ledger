package com.bankledger.app

data class MonthTotal(val month: String, val income: Long, val expense: Long)

data class SavingsAdvice(
    val months: Int,
    val avgIncome: Long,
    val avgExpense: Long,
    val buffer: Long,
    val suggested: Long,
    val note: String,
)

/** Income and expense totals, and the savings advice. Transfers between the user's own cards are left out. */
object Analysis {
    fun countable(txs: List<Tx>): List<Tx> = txs.filter {
        it.category != Categories.TRANSFER && it.category != Categories.REVIEW
    }

    fun monthly(txs: List<Tx>): List<MonthTotal> =
        countable(txs)
            .groupBy { Fmt.month(it.date) }
            .map { (month, list) ->
                MonthTotal(
                    month,
                    list.filter { it.type == TxType.INCOME }.sumOf { it.amount },
                    list.filter { it.type == TxType.EXPENSE }.sumOf { it.amount },
                )
            }
            .sortedBy { it.month }

    fun expenseByCategory(txs: List<Tx>, month: String): List<Pair<String, Long>> =
        countable(txs)
            .filter { it.type == TxType.EXPENSE && Fmt.month(it.date) == month }
            .groupBy { it.category }
            .map { (category, list) -> category to list.sumOf { it.amount } }
            .sortedByDescending { it.second }

    /**
     * Averages the last three full months. The current month is still open, so it is left out.
     * A safety buffer of 15% of the average income is kept back, and half of what is left over is suggested.
     */
    fun savings(txs: List<Tx>, currentMonth: String = Fmt.month(System.currentTimeMillis())): SavingsAdvice {
        val full = monthly(txs).filter { it.month < currentMonth }.takeLast(3)
        if (full.isEmpty()) {
            return SavingsAdvice(0, 0, 0, 0, 0, "برای پیشنهاد پس‌انداز حداقل یک ماه کامل داده لازم است.")
        }
        val avgIncome = full.sumOf { it.income } / full.size
        val avgExpense = full.sumOf { it.expense } / full.size
        val buffer = avgIncome * 15 / 100
        val leftover = avgIncome - avgExpense - buffer
        val suggested = if (leftover > 0) leftover / 2 else 0L
        val note = when {
            avgExpense > avgIncome -> "هزینه‌ها از درآمد بیشتر است؛ فعلاً پس‌انداز پیشنهاد نمی‌شود."
            leftover <= 0 -> "درآمد با هزینه و حاشیه‌ی امن جور درنمی‌آید؛ اول هزینه‌ها را کم کن."
            else -> "برآورد: ماهانه حدود ${Fmt.money(suggested)} تومان کنار بگذار؛ تضمینی نیست."
        }
        return SavingsAdvice(full.size, avgIncome, avgExpense, buffer, suggested, note)
    }
}
