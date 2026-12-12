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
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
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

/** The dialog open on the main screen. Editing a transaction has its own state, since it carries the transaction. */
private enum class OpenDialog { NONE, ADD, NEW_ACCOUNT, PASTE_SMS, IGNORED_WORDS, LOGS }

/** One line of the overflow menu. */
private class MenuEntry(val label: String, val onClick: () -> Unit)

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
    var dialog by remember { mutableStateOf(OpenDialog.NONE) }
    var editing by remember { mutableStateOf<Tx?>(null) }

    fun toast(message: String) = Toast.makeText(context, message, Toast.LENGTH_LONG).show()
    fun reload() {
        accounts = db.accountNames()
        txs = db.all(account)
        allTxs = db.all(null)
        ignored = db.ignoredWords()
    }
    fun close() { dialog = OpenDialog.NONE }
    fun showReport(build: () -> Report) { menuOpen = false; report = build() }
    fun openDialog(target: OpenDialog) { menuOpen = false; dialog = target }
    fun importSmsInbox() {
        val added = importInbox(context)
        reload()
        toast("$added تراکنش از پیامک‌ها اضافه شد")
    }

    LaunchedEffect(account) { reload() }
    val balance = remember(txs, allTxs, account) {
        if (account == null) Analysis.totalBalance(allTxs) else Analysis.accountBalance(txs)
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
        val current = report ?: return@rememberLauncherForActivityResult
        if (uri == null) return@rememberLauncherForActivityResult
        try {
            context.contentResolver.openOutputStream(uri)?.use { PdfExport.write(current, it) }
            AppLog.info("pdf saved: ${current.title}")
            toast("PDF ذخیره شد")
        } catch (e: Exception) {
            AppLog.error("pdf save failed", e)
            toast("ذخیره PDF ناموفق بود")
        }
    }

    val saveExcel = rememberLauncherForActivityResult(
        ActivityResultContracts.CreateDocument("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    ) { uri ->
        val current = report ?: return@rememberLauncherForActivityResult
        if (uri == null) return@rememberLauncherForActivityResult
        try {
            context.contentResolver.openOutputStream(uri)?.use { Xlsx.writeBook(Reports.excelSheets(current), it) }
            AppLog.info("excel saved: ${current.title}")
            toast("Excel ذخیره شد")
        } catch (e: Exception) {
            AppLog.error("excel save failed", e)
            toast("ذخیره Excel ناموفق بود")
        }
    }

    val requestSms = rememberLauncherForActivityResult(ActivityResultContracts.RequestMultiplePermissions()) { granted ->
        if (granted.values.all { it }) importSmsInbox() else toast("برای خواندن پیامک‌ها دسترسی لازم است")
    }

    fun readSmsInbox() {
        val permissions = arrayOf(Manifest.permission.READ_SMS, Manifest.permission.RECEIVE_SMS)
        val granted = permissions.all {
            ContextCompat.checkSelfPermission(context, it) == PackageManager.PERMISSION_GRANTED
        }
        if (granted) importSmsInbox() else requestSms.launch(permissions)
    }

    val menuSections = listOf(
        listOf(
            MenuEntry("گزارش پس‌انداز") { showReport { Reports.savings(txs) } },
            MenuEntry("گزارش ماهانه") { showReport { Reports.monthly(txs) } },
            MenuEntry("هزینه‌ها به تفکیک دسته (این ماه)") {
                showReport { Reports.byCategory(txs, Fmt.month(System.currentTimeMillis())) }
            },
            MenuEntry("همه تراکنش‌ها") { showReport { Reports.all(txs) } },
        ),
        listOf(
            MenuEntry("افزودن تراکنش") { openDialog(OpenDialog.ADD) },
            MenuEntry("افزودن حساب") { openDialog(OpenDialog.NEW_ACCOUNT) },
            MenuEntry("درج از فایل اکسل") { menuOpen = false; importExcel.launch(arrayOf("*/*")) },
            MenuEntry("درج از PDF صورت‌حساب") { menuOpen = false; importPdf.launch(arrayOf("application/pdf")) },
            MenuEntry("خواندن پیامک‌های بانکی") { menuOpen = false; readSmsInbox() },
            MenuEntry("چسباندن متن پیامک") { openDialog(OpenDialog.PASTE_SMS) },
            MenuEntry("پیامک‌های نادیده‌گرفته‌شده") { openDialog(OpenDialog.IGNORED_WORDS) },
            MenuEntry("لاگ‌ها") { openDialog(OpenDialog.LOGS) },
        ),
    )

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
                        OverflowMenu(expanded = menuOpen, onDismiss = { menuOpen = false }, sections = menuSections)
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
                    onClick = { dialog = OpenDialog.ADD },
                    containerColor = AccentColor,
                    contentColor = Color.White,
                ) { Text("+", fontSize = 24.sp) }
            }
        },
    ) { padding ->
        Box(Modifier.padding(padding).fillMaxSize().padding(12.dp)) {
            val shown = report
            if (shown != null) {
                ReportView(
                    report = shown,
                    onPdf = { savePdf.launch("${shown.title}.pdf") },
                    onExcel = { saveExcel.launch("${shown.title}.xlsx") },
                )
            } else {
                Column(Modifier.fillMaxSize()) {
                    AccountChips(accounts, account) { account = it }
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
                    ) { selected ->
                        if (selected == 0) {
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

    when (dialog) {
        OpenDialog.NONE -> Unit
        OpenDialog.ADD -> AddDialog(
            accounts = accounts,
            currentAccount = account,
            onDismiss = { close() },
            onSave = { tx -> db.insert(tx, null); reload(); close() },
        )
        OpenDialog.NEW_ACCOUNT -> NewAccountDialog(
            onDismiss = { close() },
            onSave = { name ->
                db.ensureAccount(name)
                AppLog.info("account created: $name")
                account = name
                reload()
                close()
            },
        )
        OpenDialog.PASTE_SMS -> PasteSmsDialog(
            account = account,
            onDismiss = { close() },
            onSave = { text ->
                val added = importPastedSms(db, text, account)
                reload()
                close()
                toast("$added تراکنش اضافه شد")
            },
        )
        OpenDialog.IGNORED_WORDS -> IgnoredWordsDialog(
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
            onDismiss = { close() },
        )
        OpenDialog.LOGS -> LogsDialog(onDismiss = { close() })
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
}

/** The overflow menu: sections separated by dividers. Choosing an entry closes the menu first. */
@Composable
private fun OverflowMenu(expanded: Boolean, onDismiss: () -> Unit, sections: List<List<MenuEntry>>) {
    DropdownMenu(expanded = expanded, onDismissRequest = onDismiss, containerColor = CardColor) {
        sections.forEachIndexed { index, entries ->
            if (index > 0) HorizontalDivider()
            entries.forEach { entry ->
                DropdownMenuItem(
                    text = { Text(entry.label) },
                    onClick = { onDismiss(); entry.onClick() },
                )
            }
        }
    }
}
