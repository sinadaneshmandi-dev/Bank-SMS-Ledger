package com.bankledger.app

import android.widget.Toast
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp

/** A row of choices, one of them selected. */
@Composable
fun ChoiceRow(options: List<String>, selected: String, onSelect: (String) -> Unit) {
    LazyRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
        items(options) { name ->
            FilterChip(selected = selected == name, onClick = { onSelect(name) }, label = { Text(name) })
        }
    }
}

/** Expense or income, as two chips. */
@Composable
private fun KindChips(income: Boolean, onChange: (Boolean) -> Unit) {
    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        FilterChip(selected = !income, onClick = { onChange(false) }, label = { Text("هزینه") })
        FilterChip(selected = income, onClick = { onChange(true) }, label = { Text("درآمد") })
    }
}

@Composable
fun AddDialog(
    accounts: List<String>,
    currentAccount: String?,
    onDismiss: () -> Unit,
    onSave: (Tx) -> Unit,
) {
    var amount by remember { mutableStateOf("") }
    var income by remember { mutableStateOf(false) }
    var category by remember { mutableStateOf(Categories.OTHER) }
    var description by remember { mutableStateOf("") }
    var account by remember { mutableStateOf(currentAccount ?: accounts.firstOrNull() ?: DEFAULT_ACCOUNT) }

    AlertDialog(
        onDismissRequest = onDismiss,
        containerColor = CardColor,
        title = { Text("تراکنش جدید") },
        text = {
            Column(Modifier.verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("حساب", color = MutedColor)
                ChoiceRow(accounts, account) { account = it }
                Text("مبلغ به تومان", color = MutedColor)
                OutlinedTextField(value = amount, onValueChange = { amount = it }, singleLine = true)
                KindChips(income) { income = it }
                Text("دسته", color = MutedColor)
                ChoiceRow(Categories.all, category) { category = it }
                OutlinedTextField(
                    value = description,
                    onValueChange = { description = it },
                    label = { Text("شرح") },
                    singleLine = true,
                )
            }
        },
        confirmButton = {
            TextButton(onClick = {
                val value = Fmt.parseAmount(amount)
                if (value != null && value > 0) {
                    onSave(
                        Tx(
                            id = 0,
                            date = System.currentTimeMillis(),
                            amount = value,
                            type = if (income) TxType.INCOME else TxType.EXPENSE,
                            category = category,
                            description = description,
                            source = SOURCE_MANUAL,
                            balance = null,
                            account = account,
                        )
                    )
                }
            }) { Text("ثبت") }
        },
        dismissButton = { TextButton(onClick = onDismiss) { Text("انصراف") } },
    )
}

@Composable
fun EditDialog(
    tx: Tx,
    accounts: List<String>,
    onDismiss: () -> Unit,
    onSave: (Tx) -> Unit,
    onDelete: () -> Unit,
) {
    var amount by remember { mutableStateOf(tx.amount.toString()) }
    var date by remember { mutableStateOf(Fmt.date(tx.date)) }
    var income by remember { mutableStateOf(tx.type == TxType.INCOME) }
    var category by remember { mutableStateOf(if (tx.category == Categories.REVIEW) Categories.OTHER else tx.category) }
    var description by remember { mutableStateOf(tx.description) }
    var account by remember { mutableStateOf(tx.account) }
    val accountOptions = (listOf(DEFAULT_ACCOUNT) + accounts).distinct()

    AlertDialog(
        onDismissRequest = onDismiss,
        containerColor = CardColor,
        title = { Text("ویرایش تراکنش") },
        text = {
            Column(Modifier.verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                if (tx.category == Categories.REVIEW) {
                    Text("این رکورد قدیمی بازبینی نشده است؛ دسته را بررسی و سپس ذخیره کنید.", color = MutedColor)
                }
                Text("تاریخ (سال-ماه-روز)", color = MutedColor)
                OutlinedTextField(value = date, onValueChange = { date = it }, singleLine = true)
                Text("مبلغ به تومان", color = MutedColor)
                OutlinedTextField(value = amount, onValueChange = { amount = it }, singleLine = true)
                KindChips(income) { income = it }
                Text("دسته", color = MutedColor)
                ChoiceRow(Categories.all, category) { category = it }
                Text("حساب", color = MutedColor)
                ChoiceRow(accountOptions, account) { account = it }
                OutlinedTextField(
                    value = description,
                    onValueChange = { description = it },
                    label = { Text("شرح") },
                    singleLine = true,
                )
                TextButton(onClick = onDelete) {
                    Text(
                        if (tx.source == SOURCE_SMS) "حذف و نادیده‌گرفتن پیامک" else "حذف این تراکنش",
                        color = ExpenseColor,
                    )
                }
            }
        },
        confirmButton = {
            TextButton(onClick = {
                val value = Fmt.parseAmount(amount)
                val parsedDate = Fmt.parseDay(date)
                if (value != null && value > 0 && parsedDate != null) {
                    onSave(
                        tx.copy(
                            date = parsedDate,
                            amount = value,
                            type = if (income) TxType.INCOME else TxType.EXPENSE,
                            category = category,
                            description = description,
                            account = account,
                        )
                    )
                }
            }) { Text("ذخیره") }
        },
        dismissButton = { TextButton(onClick = onDismiss) { Text("انصراف") } },
    )
}

@Composable
fun IgnoredWordsDialog(
    words: List<String>,
    onAdd: (String) -> Unit,
    onRemove: (String) -> Unit,
    onDismiss: () -> Unit,
) {
    var word by remember { mutableStateOf("") }
    AlertDialog(
        onDismissRequest = onDismiss,
        containerColor = CardColor,
        title = { Text("پیامک‌های نادیده‌گرفته‌شده") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("پیامکی که شامل هر کدام از این کلمات باشد خوانده نمی‌شود، مثلاً «تبلیغ» یا «هدیه».", color = MutedColor)
                Row(verticalAlignment = Alignment.CenterVertically) {
                    OutlinedTextField(
                        value = word,
                        onValueChange = { word = it },
                        label = { Text("کلمه") },
                        singleLine = true,
                        modifier = Modifier.weight(1f),
                    )
                    TextButton(onClick = {
                        if (word.isNotBlank()) {
                            onAdd(word.trim())
                            word = ""
                        }
                    }) { Text("افزودن") }
                }
                if (words.isEmpty()) Text("کلمه‌ای ثبت نشده است", color = MutedColor)
                Column(Modifier.verticalScroll(rememberScrollState())) {
                    words.forEach { w ->
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Text(w, modifier = Modifier.weight(1f))
                            TextButton(onClick = { onRemove(w) }) { Text("حذف", color = MutedColor) }
                        }
                    }
                }
            }
        },
        confirmButton = { TextButton(onClick = onDismiss) { Text("بستن") } },
    )
}

@Composable
fun NewAccountDialog(onDismiss: () -> Unit, onSave: (String) -> Unit) {
    var name by remember { mutableStateOf("") }
    AlertDialog(
        onDismissRequest = onDismiss,
        containerColor = CardColor,
        title = { Text("افزودن حساب") },
        text = {
            OutlinedTextField(
                value = name,
                onValueChange = { name = it },
                label = { Text("نام حساب (مثلاً بانک شهر)") },
                singleLine = true,
            )
        },
        confirmButton = {
            TextButton(onClick = { if (name.isNotBlank()) onSave(name.trim()) }) { Text("ثبت") }
        },
        dismissButton = { TextButton(onClick = onDismiss) { Text("انصراف") } },
    )
}

@Composable
fun PasteSmsDialog(account: String?, onDismiss: () -> Unit, onSave: (String) -> Unit) {
    var text by remember { mutableStateOf("") }
    AlertDialog(
        onDismissRequest = onDismiss,
        containerColor = CardColor,
        title = { Text("چسباندن متن پیامک") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("فقط متن پیامک تراکنش را وارد کنید؛ رمز پویا لازم نیست. بین هر دو پیامک یک خط با --- بگذارید.", color = MutedColor)
                if (account != null) Text("ثبت در حساب: $account", color = MutedColor)
                OutlinedTextField(
                    value = text,
                    onValueChange = { text = it },
                    label = { Text("متن پیامک‌ها") },
                    minLines = 6,
                )
            }
        },
        confirmButton = { TextButton(onClick = { if (text.isNotBlank()) onSave(text) }) { Text("ثبت") } },
        dismissButton = { TextButton(onClick = onDismiss) { Text("انصراف") } },
    )
}

@Composable
fun LogsDialog(onDismiss: () -> Unit) {
    val context = LocalContext.current
    val logText = remember { AppLog.text() }
    val saveLog = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument("text/plain")) { uri ->
        if (uri != null) {
            try {
                context.contentResolver.openOutputStream(uri)?.use { output ->
                    output.write(AppLog.exportText().toByteArray(Charsets.UTF_8))
                }
                Toast.makeText(context, "فایل لاگ ذخیره شد", Toast.LENGTH_LONG).show()
            } catch (e: Exception) {
                AppLog.error("log export failed", e)
                Toast.makeText(context, "ذخیره لاگ ناموفق بود", Toast.LENGTH_LONG).show()
            }
        }
    }
    AlertDialog(
        onDismissRequest = onDismiss,
        containerColor = CardColor,
        title = { Text("لاگ‌ها") },
        text = {
            Column {
                Text(AppLog.path(), color = MutedColor, style = MaterialTheme.typography.bodySmall)
                Spacer(Modifier.height(8.dp))
                Column(Modifier.height(320.dp).verticalScroll(rememberScrollState())) {
                    Text(logText, style = MaterialTheme.typography.bodySmall)
                }
            }
        },
        confirmButton = { TextButton(onClick = onDismiss) { Text("بستن") } },
        dismissButton = {
            TextButton(onClick = { saveLog.launch("bank-sms-ledger-log.txt") }) { Text("دریافت فایل لاگ") }
        },
    )
}
