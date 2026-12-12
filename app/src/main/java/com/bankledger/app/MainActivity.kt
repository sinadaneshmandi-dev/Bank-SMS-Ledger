package com.bankledger.app

import android.Manifest
import android.content.pm.PackageManager
import android.os.Bundle
import android.widget.Toast
import androidx.activity.ComponentActivity
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.core.content.ContextCompat

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        AppLog.init(this)
        val previousHandler = Thread.getDefaultUncaughtExceptionHandler()
        Thread.setDefaultUncaughtExceptionHandler { thread, error ->
            AppLog.error("crash on ${thread.name}", error)
            previousHandler?.uncaughtException(thread, error)
        }
        setContent {
            LedgerTheme { GlassBackground { LedgerScreen() } }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun LedgerScreen() {
    val context = LocalContext.current
    val db = remember { LedgerDb.get(context) }
    var accounts by remember { mutableStateOf(db.accountNames()) }
    var account by remember { mutableStateOf<String?>(null) }
    var txs by remember { mutableStateOf(emptyList<Tx>()) }
    var allTxs by remember { mutableStateOf(emptyList<Tx>()) }
    var ignored by remember { mutableStateOf(db.ignoredWords()) }
    var tab by remember { mutableStateOf(0) }
    var report by remember { mutableStateOf<Report?>(null) }
    var menuOpen by remember { mutableStateOf(false) }
    var showAdd by remember { mutableStateOf(false) }
    var showPaste by remember { mutableStateOf(false) }
    var showLogs by remember { mutableStateOf(false) }
    var showAccount by remember { mutableStateOf(false) }
    var showIgnored by remember { mutableStateOf(false) }
    var editing by remember { mutableStateOf<Tx?>(null) }

    fun toast(message: String) = Toast.makeText(context, message, Toast.LENGTH_LONG).show()
    fun reload() {
        accounts = db.accountNames()
        txs = db.all(account)
        allTxs = db.all(null)
        ignored = db.ignoredWords()
    }
    LaunchedEffect(account) { reload() }
    val balance = remember(txs, allTxs, account) {
        if (account == null) totalBalance(allTxs) else accountBalance(txs)
    }

    val importExcel = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        if (uri == null) return@rememberLauncherForActivityResult
        try {
            val added = context.contentResolver.openInputStream(uri)?.use { input ->
                Xlsx.readTransactions(input, account ?: DEFAULT_ACCOUNT).count { (tx, key) -> db.insert(tx, key) }
            } ?: 0
            AppLog.info("excel import: $added rows added")
            reload()
            toast("$added تراکنش از اکسل اضافه شد")
        } catch (e: Exception) {
            AppLog.error("excel import failed", e)
            toast("فایل اکسل خوانده نشد")
        }
    }

    val importPdf = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        if (uri == null) return@rememberLauncherForActivityResult
        val target = account
        if (target == null) {
            toast("اول یک حساب را از بالای صفحه انتخاب کنید")
            return@rememberLauncherForActivityResult
        }
        try {
            val result = StatementPdf.import(context, uri, target, db)
            reload()
            toast("${result.added} تراکنش اضافه شد، ${result.duplicates} تراکنش از قبل بود")
        } catch (e: Exception) {
            AppLog.error("pdf statement import failed", e)
            toast("صورت‌حساب خوانده نشد: ${e.message}")
        }
    }

    val savePdf = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument("application/pdf")) { uri ->
        val current = report
        if (uri != null && current != null) {
            try {
                context.contentResolver.openOutputStream(uri)?.use { PdfExport.write(current, it) }
                AppLog.info("pdf saved: ${current.title}")
                toast("PDF ذخیره شد")
            } catch (e: Exception) {
                AppLog.error("pdf save failed", e)
                toast("ذخیره PDF ناموفق بود")
            }
        }
    }

    val saveExcel = rememberLauncherForActivityResult(
        ActivityResultContracts.CreateDocument("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    ) { uri ->
        val current = report
        if (uri != null && current != null) {
            try {
                context.contentResolver.openOutputStream(uri)?.use { Xlsx.writeBook(Reports.excelSheets(current), it) }
                AppLog.info("excel saved: ${current.title}")
                toast("Excel ذخیره شد")
            } catch (e: Exception) {
                AppLog.error("excel save failed", e)
                toast("ذخیره Excel ناموفق بود")
            }
        }
    }

    val requestSms = rememberLauncherForActivityResult(ActivityResultContracts.RequestMultiplePermissions()) { granted ->
        if (granted.values.all { it }) {
            val added = importInbox(context)
            reload()
            toast("$added تراکنش از پیامک‌ها اضافه شد")
        } else {
            toast("برای خواندن پیامک‌ها دسترسی لازم است")
        }
    }

    fun readSmsInbox() {
        val permissions = arrayOf(Manifest.permission.READ_SMS, Manifest.permission.RECEIVE_SMS)
        val granted = permissions.all {
            ContextCompat.checkSelfPermission(context, it) == PackageManager.PERMISSION_GRANTED
        }
        if (granted) {
            val added = importInbox(context)
            reload()
            toast("$added تراکنش از پیامک‌ها اضافه شد")
        } else {
            requestSms.launch(permissions)
        }
    }

    Scaffold(
        containerColor = Color.Transparent,
        topBar = {
            TopAppBar(
                title = { Text(report?.title ?: "حساب‌داری") },
                navigationIcon = {
                    if (report != null) {
                        TextButton(onClick = { report = null }) { Text("بازگشت", color = AccentColor) }
                    }
                },
                actions = {
                    Box {
                        TextButton(onClick = { menuOpen = true }) { Text("منو", color = AccentColor) }
                        DropdownMenu(
                            expanded = menuOpen,
                            onDismissRequest = { menuOpen = false },
                            containerColor = CardColor,
                        ) {
                            DropdownMenuItem(
                                text = { Text("گزارش پس‌انداز") },
                                onClick = { menuOpen = false; report = Reports.savings(txs) },
                            )
                            DropdownMenuItem(
                                text = { Text("گزارش ماهانه") },
                                onClick = { menuOpen = false; report = Reports.monthly(txs) },
                            )
                            DropdownMenuItem(
                                text = { Text("هزینه‌ها به تفکیک دسته (این ماه)") },
                                onClick = {
                                    menuOpen = false
                                    report = Reports.byCategory(txs, Fmt.month(System.currentTimeMillis()))
                                },
                            )
                            DropdownMenuItem(
                                text = { Text("همه تراکنش‌ها") },
                                onClick = { menuOpen = false; report = Reports.all(txs) },
                            )
                            HorizontalDivider()
                            DropdownMenuItem(
                                text = { Text("افزودن تراکنش") },
                                onClick = { menuOpen = false; showAdd = true },
                            )
                            DropdownMenuItem(
                                text = { Text("افزودن حساب") },
                                onClick = { menuOpen = false; showAccount = true },
                            )
                            DropdownMenuItem(
                                text = { Text("درج از فایل اکسل") },
                                onClick = { menuOpen = false; importExcel.launch(arrayOf("*/*")) },
                            )
                            DropdownMenuItem(
                                text = { Text("درج از PDF صورت‌حساب") },
                                onClick = { menuOpen = false; importPdf.launch(arrayOf("application/pdf")) },
                            )
                            DropdownMenuItem(
                                text = { Text("خواندن پیامک‌های بانکی") },
                                onClick = { menuOpen = false; readSmsInbox() },
                            )
                            DropdownMenuItem(
                                text = { Text("چسباندن متن پیامک") },
                                onClick = { menuOpen = false; showPaste = true },
                            )
                            DropdownMenuItem(
                                text = { Text("پیامک‌های نادیده‌گرفته‌شده") },
                                onClick = { menuOpen = false; showIgnored = true },
                            )
                            DropdownMenuItem(
                                text = { Text("لاگ‌ها") },
                                onClick = { menuOpen = false; showLogs = true },
                            )
                        }
                    }
                },
                colors = TopAppBarDefaults.topAppBarColors(
                    containerColor = Color.Transparent,
                    titleContentColor = TextColor,
                ),
            )
        },
        floatingActionButton = {
            if (report == null) {
                FloatingActionButton(
                    onClick = { showAdd = true },
                    containerColor = AccentColor,
                    contentColor = Color.White,
                ) { Text("+", fontSize = 24.sp) }
            }
        },
    ) { padding ->
        Box(Modifier.padding(padding).fillMaxSize().padding(12.dp)) {
            val current = report
            if (current != null) {
                ReportView(
                    report = current,
                    onPdf = { savePdf.launch("${current.title}.pdf") },
                    onExcel = { saveExcel.launch("${current.title}.xlsx") },
                )
            } else {
                Column(Modifier.fillMaxSize()) {
                    AccountChips(accounts, account) { selected -> account = selected }
                    Spacer(Modifier.height(10.dp))
                    SummaryCards(balance, txs)
                    Spacer(Modifier.height(12.dp))
                    TabRow(selectedTabIndex = tab, containerColor = Color.Transparent, contentColor = TextColor) {
                        Tab(selected = tab == 0, onClick = { tab = 0 }, text = { Text("تراکنش‌ها") })
                        Tab(selected = tab == 1, onClick = { tab = 1 }, text = { Text("دسته‌بندی") })
                    }
                    Spacer(Modifier.height(10.dp))
                    AnimatedContent(
                        targetState = tab,
                        modifier = Modifier.weight(1f),
                        transitionSpec = { fadeIn() togetherWith fadeOut() },
                        label = "tab",
                    ) { current ->
                        if (current == 0) {
                            TxList(
                                txs = txs,
                                onEdit = { editing = it },
                                onDelete = { id -> db.delete(id); reload() },
                            )
                        } else {
                            CategoryPanel(txs)
                        }
                    }
                }
            }
        }
    }

    if (showAdd) {
        AddDialog(
            accounts = accounts,
            currentAccount = account,
            onDismiss = { showAdd = false },
            onSave = { tx ->
                db.insert(tx, null)
                reload()
                showAdd = false
            },
        )
    }

    editing?.let { current ->
        EditDialog(
            tx = current,
            accounts = accounts,
            onDismiss = { editing = null },
            onSave = { updated ->
                db.update(updated)
                AppLog.info("transaction edited: ${updated.id}")
                reload()
                editing = null
            },
            onDelete = {
                db.delete(current.id)
                AppLog.info("transaction deleted: ${current.id}")
                reload()
                editing = null
            },
        )
    }

    if (showAccount) {
        NewAccountDialog(
            onDismiss = { showAccount = false },
            onSave = { name ->
                db.ensureAccount(name)
                AppLog.info("account created: $name")
                account = name
                reload()
                showAccount = false
            },
        )
    }

    if (showPaste) {
        PasteSmsDialog(
            account = account,
            onDismiss = { showPaste = false },
            onSave = { text ->
                var added = 0
                val words = db.ignoredWords()
                text.split(Regex("^---$", RegexOption.MULTILINE)).forEach { body ->
                    SmsParser.parse(body.trim(), System.currentTimeMillis(), words)?.let { (tx, key) ->
                        val fixed = if (account != null) tx.copy(account = account!!) else tx
                        if (db.insert(fixed, key)) added++
                    }
                }
                AppLog.info("pasted sms: $added rows added")
                reload()
                showPaste = false
                toast("$added تراکنش اضافه شد")
            },
        )
    }

    if (showIgnored) {
        IgnoredWordsDialog(
            words = ignored,
            onAdd = { word ->
                db.addIgnoredWord(word)
                AppLog.info("ignored word added: $word")
                ignored = db.ignoredWords()
            },
            onRemove = { word ->
                db.removeIgnoredWord(word)
                AppLog.info("ignored word removed: $word")
                ignored = db.ignoredWords()
            },
            onDismiss = { showIgnored = false },
        )
    }

    if (showLogs) {
        LogsDialog(onDismiss = { showLogs = false })
    }
}

@Composable
private fun AccountChips(accounts: List<String>, selected: String?, onSelect: (String?) -> Unit) {
    LazyRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        item {
            FilterChip(
                selected = selected == null,
                onClick = { onSelect(null) },
                label = { Text("همه حساب‌ها") },
            )
        }
        items(accounts) { name ->
            FilterChip(
                selected = selected == name,
                onClick = { onSelect(name) },
                label = { Text(name) },
            )
        }
    }
}

@Composable
private fun SummaryCards(balance: Long, txs: List<Tx>) {
    val thisMonth = Fmt.month(System.currentTimeMillis())
    val countable = Analysis.countable(txs).filter { Fmt.month(it.date) == thisMonth }
    val income = countable.filter { it.type == TxType.INCOME }.sumOf { it.amount }
    val expense = countable.filter { it.type == TxType.EXPENSE }.sumOf { it.amount }

    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        SummaryCard("موجودی (تومان)", Fmt.money(balance), BalanceColor, Modifier.fillMaxWidth())
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            SummaryCard("درآمد این ماه (تومان)", Fmt.money(income), IncomeColor, Modifier.weight(1f))
            SummaryCard("هزینه این ماه (تومان)", Fmt.money(expense), ExpenseColor, Modifier.weight(1f))
        }
    }
}

@Composable
private fun TxList(txs: List<Tx>, onEdit: (Tx) -> Unit, onDelete: (Long) -> Unit) {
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
                        Text("موجودی: ${Fmt.money(tx.balance)} تومان", color = BalanceColor, style = MaterialTheme.typography.bodySmall)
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
private fun CategoryPanel(txs: List<Tx>) {
    val thisMonth = Fmt.month(System.currentTimeMillis())
    val advice = remember(txs) { Analysis.savings(txs) }
    val monthTxs = remember(txs) { Analysis.countable(txs).filter { Fmt.month(it.date) == thisMonth } }
    val expense = remember(monthTxs) { byCategory(monthTxs, TxType.EXPENSE) }
    val income = remember(monthTxs) { byCategory(monthTxs, TxType.INCOME) }
    val expenseTotal = expense.sumOf { it.second }
    val incomeTotal = income.sumOf { it.second }

    LazyColumn(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        item { SavingsCard(advice) }
        item { Text("هزینه‌های این ماه (تومان)", color = MutedColor) }
        if (expense.isEmpty()) item { Text("هزینه‌ای این ماه ثبت نشده است", color = MutedColor) }
        items(expense) { (name, value) ->
            CategoryRow(name, value, value.toFloat() / expenseTotal.coerceAtLeast(1L), Reports.percent(value, expenseTotal), ExpenseColor)
        }
        item { Text("درآمدهای این ماه (تومان)", color = MutedColor) }
        if (income.isEmpty()) item { Text("درآمدی این ماه ثبت نشده است", color = MutedColor) }
        items(income) { (name, value) ->
            CategoryRow(name, value, value.toFloat() / incomeTotal.coerceAtLeast(1L), Reports.percent(value, incomeTotal), IncomeColor)
        }
    }
}

private fun byCategory(txs: List<Tx>, type: TxType): List<Pair<String, Long>> =
    txs.filter { it.type == type }
        .groupBy { it.category }
        .map { (category, list) -> category to list.sumOf { it.amount } }
        .sortedByDescending { it.second }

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
            Text("حاشیه‌ی امن: ${Fmt.money(advice.buffer)} تومان", color = MutedColor, style = MaterialTheme.typography.bodySmall)
        }
    }
}

@Composable
private fun CategoryRow(name: String, value: Long, fraction: Float, percent: String, color: Color) {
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
private fun ReportView(report: Report, onPdf: () -> Unit, onExcel: () -> Unit) {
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

@Composable
private fun AddDialog(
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
                LazyRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    items(accounts) { name ->
                        FilterChip(selected = account == name, onClick = { account = name }, label = { Text(name) })
                    }
                }
                Text("مبلغ به تومان", color = MutedColor)
                OutlinedTextField(value = amount, onValueChange = { amount = it }, singleLine = true)
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    FilterChip(selected = !income, onClick = { income = false }, label = { Text("هزینه") })
                    FilterChip(selected = income, onClick = { income = true }, label = { Text("درآمد") })
                }
                Text("دسته", color = MutedColor)
                LazyRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    items(Categories.all) { name ->
                        FilterChip(selected = category == name, onClick = { category = name }, label = { Text(name) })
                    }
                }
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
                val value = normalizeDigits(amount).filter { it.isDigit() }.toLongOrNull()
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
private fun EditDialog(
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
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    FilterChip(selected = !income, onClick = { income = false }, label = { Text("هزینه") })
                    FilterChip(selected = income, onClick = { income = true }, label = { Text("درآمد") })
                }
                Text("دسته", color = MutedColor)
                LazyRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    items(Categories.all) { name ->
                        FilterChip(selected = category == name, onClick = { category = name }, label = { Text(name) })
                    }
                }
                Text("حساب", color = MutedColor)
                LazyRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    items(accountOptions) { name ->
                        FilterChip(selected = account == name, onClick = { account = name }, label = { Text(name) })
                    }
                }
                OutlinedTextField(
                    value = description,
                    onValueChange = { description = it },
                    label = { Text("شرح") },
                    singleLine = true,
                )
                TextButton(onClick = onDelete) {
                    Text(if (tx.source == SOURCE_SMS) "حذف و نادیده‌گرفتن پیامک" else "حذف این تراکنش", color = ExpenseColor)
                }
            }
        },
        confirmButton = {
            TextButton(onClick = {
                val value = normalizeDigits(amount).filter { it.isDigit() }.toLongOrNull()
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
private fun IgnoredWordsDialog(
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
private fun NewAccountDialog(onDismiss: () -> Unit, onSave: (String) -> Unit) {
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
private fun PasteSmsDialog(account: String?, onDismiss: () -> Unit, onSave: (String) -> Unit) {
    var text by remember { mutableStateOf("") }
    AlertDialog(
        onDismissRequest = onDismiss,
        containerColor = CardColor,
        title = { Text("چسباندن متن پیامک") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("بین هر دو پیامک یک خط با --- بگذارید.", color = MutedColor)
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
private fun LogsDialog(onDismiss: () -> Unit) {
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
