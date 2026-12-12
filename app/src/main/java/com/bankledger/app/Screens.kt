package com.bankledger.app

import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

/** Account filter chips: all accounts first, then each named account. */
@Composable
fun AccountChips(accounts: List<String>, selected: String?, onSelect: (String?) -> Unit) {
    LazyRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        item {
            FilterChip(selected = selected == null, onClick = { onSelect(null) }, label = { Text("همه حساب‌ها") })
        }
        items(accounts) { name ->
            FilterChip(selected = selected == name, onClick = { onSelect(name) }, label = { Text(name) })
        }
    }
}

/** The balance, and this month's income and expense. */
@Composable
fun SummaryCards(balance: Long, txs: List<Tx>) {
    val thisMonth = Fmt.month(System.currentTimeMillis())
    val month = Analysis.monthly(txs).firstOrNull { it.month == thisMonth }
    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        SummaryCard("موجودی (تومان)", Fmt.money(balance), BalanceColor, Modifier.fillMaxWidth())
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            SummaryCard("درآمد این ماه (تومان)", Fmt.money(month?.income ?: 0L), IncomeColor, Modifier.weight(1f))
            SummaryCard("هزینه این ماه (تومان)", Fmt.money(month?.expense ?: 0L), ExpenseColor, Modifier.weight(1f))
        }
    }
}

@Composable
fun TxList(txs: List<Tx>, onEdit: (Tx) -> Unit, onDelete: (Long) -> Unit) {
    if (txs.isEmpty()) {
        Text("هنوز تراکنشی ثبت نشده است. از منو پیامک‌ها یا فایل اکسل را وارد کنید.", color = MutedColor)
        return
    }
    LazyColumn(verticalArrangement = Arrangement.spacedBy(6.dp)) {
        items(txs, key = { it.id }) { tx ->
            val source = remember { MutableInteractionSource() }
            Row(
                Modifier
                    .fillMaxWidth()
                    .pressFeedback(source)
                    .glass()
                    .clickable(interactionSource = source, indication = null) { onEdit(tx) }
                    .padding(horizontal = 12.dp, vertical = 10.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Column(Modifier.weight(1f)) {
                    Text(tx.description, maxLines = 1)
                    Text(
                        "${Fmt.date(tx.date)} · ${tx.account} · ${tx.category}",
                        color = MutedColor,
                        style = MaterialTheme.typography.bodySmall,
                    )
                    if (tx.balance != null) {
                        Text(
                            "موجودی: ${Fmt.money(tx.balance)} تومان",
                            color = BalanceColor,
                            style = MaterialTheme.typography.bodySmall,
                        )
                    }
                }
                Text(
                    (if (tx.type == TxType.INCOME) "+" else "-") + Fmt.money(tx.amount) + " تومان",
                    color = if (tx.type == TxType.INCOME) IncomeColor else ExpenseColor,
                    fontWeight = FontWeight.Bold,
                )
                TextButton(onClick = { onDelete(tx.id) }) {
                    Text(if (tx.source == SOURCE_SMS) "نادیده‌گیری" else "حذف", color = MutedColor)
                }
            }
        }
    }
}

/** Savings advice, then this month's income and expense split by category, each with its share. */
@Composable
fun CategoryPanel(txs: List<Tx>) {
    val thisMonth = Fmt.month(System.currentTimeMillis())
    val advice = remember(txs) { Analysis.savings(txs) }
    val expense = remember(txs) { Analysis.categoryTotals(txs, TxType.EXPENSE, thisMonth) }
    val income = remember(txs) { Analysis.categoryTotals(txs, TxType.INCOME, thisMonth) }
    val expenseTotal = expense.sumOf { it.second }
    val incomeTotal = income.sumOf { it.second }

    LazyColumn(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        item { SavingsCard(advice) }
        item { Text("هزینه‌های این ماه (تومان)", color = MutedColor) }
        if (expense.isEmpty()) item { Text("هزینه‌ای این ماه ثبت نشده است", color = MutedColor) }
        items(expense) { (name, value) ->
            CategoryRow(name, value, Reports.percent(value, expenseTotal), value.toFloat() / expenseTotal.coerceAtLeast(1L), ExpenseColor)
        }
        item { Text("درآمدهای این ماه (تومان)", color = MutedColor) }
        if (income.isEmpty()) item { Text("درآمدی این ماه ثبت نشده است", color = MutedColor) }
        items(income) { (name, value) ->
            CategoryRow(name, value, Reports.percent(value, incomeTotal), value.toFloat() / incomeTotal.coerceAtLeast(1L), IncomeColor)
        }
    }
}

@Composable
private fun SavingsCard(advice: SavingsAdvice) {
    Column(Modifier.fillMaxWidth().glass().padding(14.dp)) {
        Text("پیشنهاد پس‌انداز ماهانه", color = MutedColor, fontSize = 12.sp)
        Text(
            if (advice.months == 0) "—" else "${Fmt.money(advice.suggested)} تومان",
            color = BalanceColor,
            fontSize = 18.sp,
            fontWeight = FontWeight.Bold,
        )
        Text(advice.note, color = TextColor)
        if (advice.months > 0) {
            Spacer(Modifier.height(6.dp))
            Text("بر اساس ${advice.months} ماه کامل", color = MutedColor, style = MaterialTheme.typography.bodySmall)
            Text(
                "میانگین درآمد: ${Fmt.money(advice.avgIncome)} · میانگین هزینه: ${Fmt.money(advice.avgExpense)} تومان",
                color = MutedColor,
                style = MaterialTheme.typography.bodySmall,
            )
            Text(
                "حاشیه‌ی امن: ${Fmt.money(advice.buffer)} تومان",
                color = MutedColor,
                style = MaterialTheme.typography.bodySmall,
            )
        }
    }
}

@Composable
private fun CategoryRow(name: String, value: Long, percent: String, fraction: Float, color: Color) {
    val animatedFraction by animateFloatAsState(fraction.coerceIn(0f, 1f), label = "bar")
    Column(Modifier.fillMaxWidth().glass().padding(12.dp)) {
        Row(Modifier.fillMaxWidth()) {
            Text(name, modifier = Modifier.weight(1f))
            Text("${Fmt.money(value)} · $percent", color = color, fontWeight = FontWeight.Bold)
        }
        Spacer(Modifier.height(6.dp))
        Box(Modifier.fillMaxWidth().height(6.dp).background(FieldColor, RoundedCornerShape(3.dp))) {
            Box(
                Modifier
                    .fillMaxWidth(animatedFraction)
                    .height(6.dp)
                    .background(color, RoundedCornerShape(3.dp))
            )
        }
    }
}

@Composable
fun ReportView(report: Report, onPdf: () -> Unit, onExcel: () -> Unit) {
    Column(Modifier.fillMaxSize()) {
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Button(onClick = onPdf) { Text("خروجی PDF") }
            OutlinedButton(onClick = onExcel) { Text("خروجی Excel") }
        }
        Spacer(Modifier.height(12.dp))
        LazyColumn {
            items(report.lines()) { line ->
                Text(line, modifier = Modifier.padding(vertical = 8.dp))
                HorizontalDivider()
            }
        }
    }
}
