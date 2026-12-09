package com.bankledger.app

import android.Manifest
import android.content.pm.PackageManager
import android.os.Bundle
import android.widget.Toast
import androidx.activity.ComponentActivity
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.core.content.ContextCompat

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent {
            MaterialTheme { LedgerScreen() }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun LedgerScreen() {
    val context = LocalContext.current
    val db = remember { LedgerDb.get(context) }
    var txs by remember { mutableStateOf(db.all()) }
    var report by remember { mutableStateOf<Report?>(null) }
    var menuOpen by remember { mutableStateOf(false) }
    var showAdd by remember { mutableStateOf(false) }

    fun toast(message: String) = Toast.makeText(context, message, Toast.LENGTH_LONG).show()
    fun reload() {
        txs = db.all()
    }

    val importExcel = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        if (uri == null) return@rememberLauncherForActivityResult
        try {
            val added = context.contentResolver.openInputStream(uri)?.use { input ->
                Xlsx.readTransactions(input).count { (tx, key) -> db.insert(tx, key) }
            } ?: 0
            reload()
            toast("$added تراکنش از اکسل اضافه شد")
        } catch (e: Exception) {
            toast("فایل اکسل خوانده نشد")
        }
    }

    val savePdf = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument("application/pdf")) { uri ->
        val r = report
        if (uri != null && r != null) {
            context.contentResolver.openOutputStream(uri)?.use { PdfExport.write(r.title, r.lines(), it) }
            toast("PDF ذخیره شد")
        }
    }

    val saveExcel = rememberLauncherForActivityResult(
        ActivityResultContracts.CreateDocument("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    ) { uri ->
        val r = report
        if (uri != null && r != null) {
            context.contentResolver.openOutputStream(uri)?.use { Xlsx.write(r.table(), it) }
            toast("Excel ذخیره شد")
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
        val perms = arrayOf(Manifest.permission.READ_SMS, Manifest.permission.RECEIVE_SMS)
        val granted = perms.all {
            ContextCompat.checkSelfPermission(context, it) == PackageManager.PERMISSION_GRANTED
        }
        if (granted) {
            val added = importInbox(context)
            reload()
            toast("$added تراکنش از پیامک‌ها اضافه شد")
        } else {
            requestSms.launch(perms)
        }
    }

    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text(report?.title ?: "حساب‌داری") },
                navigationIcon = {
                    if (report != null) TextButton(onClick = { report = null }) { Text("بازگشت") }
                },
                actions = {
                    Box {
                        TextButton(onClick = { menuOpen = true }) { Text("منو") }
                        DropdownMenu(expanded = menuOpen, onDismissRequest = { menuOpen = false }) {
                            DropdownMenuItem(
                                text = { Text("گزارش ماهانه") },
                                onClick = { menuOpen = false; report = Reports.monthly(txs) }
                            )
                            DropdownMenuItem(
                                text = { Text("هزینه‌ها به تفکیک دسته (این ماه)") },
                                onClick = {
                                    menuOpen = false
                                    report = Reports.byCategory(txs, Fmt.month(System.currentTimeMillis()))
                                }
                            )
                            DropdownMenuItem(
                                text = { Text("همه تراکنش‌ها") },
                                onClick = { menuOpen = false; report = Reports.all(txs) }
                            )
                            HorizontalDivider()
                            DropdownMenuItem(
                                text = { Text("افزودن تراکنش") },
                                onClick = { menuOpen = false; showAdd = true }
                            )
                            DropdownMenuItem(
                                text = { Text("درج از فایل اکسل") },
                                onClick = { menuOpen = false; importExcel.launch(arrayOf("*/*")) }
                            )
                            DropdownMenuItem(
                                text = { Text("خواندن پیامک‌های بانکی") },
                                onClick = { menuOpen = false; readSmsInbox() }
                            )
                        }
                    }
                }
            )
        },
        floatingActionButton = {
            if (report == null) FloatingActionButton(onClick = { showAdd = true }) { Text("+") }
        }
    ) { padding ->
        val current = report
        Box(Modifier.padding(padding).fillMaxSize()) {
            if (current == null) {
                TxList(txs, onDelete = { id -> db.delete(id); reload() })
            } else {
                ReportView(
                    current,
                    onPdf = { savePdf.launch("${current.title}.pdf") },
                    onExcel = { saveExcel.launch("${current.title}.xlsx") }
                )
            }
        }
    }

    if (showAdd) {
        AddDialog(
            onDismiss = { showAdd = false },
            onSave = { tx ->
                db.insert(tx, null)
                reload()
                showAdd = false
            }
        )
    }
}

@Composable
private fun TxList(txs: List<Tx>, onDelete: (Long) -> Unit) {
    if (txs.isEmpty()) {
        Text(
            "هنوز تراکنشی ثبت نشده است. از منو پیامک‌ها یا فایل اکسل را وارد کنید.",
            modifier = Modifier.padding(16.dp)
        )
        return
    }
    LazyColumn(contentPadding = PaddingValues(16.dp)) {
        items(txs, key = { it.id }) { tx ->
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) {
                    Text(tx.description, maxLines = 1)
                    Text(
                        "${Fmt.date(tx.date)} · ${tx.category} · ${tx.source}",
                        style = MaterialTheme.typography.bodySmall
                    )
                }
                Text(
                    (if (tx.type == TxType.INCOME) "+" else "-") + Fmt.money(tx.amount),
                    fontWeight = FontWeight.Bold
                )
                TextButton(onClick = { onDelete(tx.id) }) { Text("حذف") }
            }
            HorizontalDivider()
        }
    }
}

@Composable
private fun ReportView(r: Report, onPdf: () -> Unit, onExcel: () -> Unit) {
    Column(Modifier.fillMaxSize().padding(16.dp)) {
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Button(onClick = onPdf) { Text("خروجی PDF") }
            OutlinedButton(onClick = onExcel) { Text("خروجی Excel") }
        }
        Spacer(Modifier.height(12.dp))
        LazyColumn {
            items(r.lines()) { line ->
                Text(line, modifier = Modifier.padding(vertical = 6.dp))
                HorizontalDivider()
            }
        }
    }
}

@Composable
private fun AddDialog(onDismiss: () -> Unit, onSave: (Tx) -> Unit) {
    var amount by remember { mutableStateOf("") }
    var income by remember { mutableStateOf(false) }
    var category by remember { mutableStateOf("") }
    var description by remember { mutableStateOf("") }

    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text("تراکنش جدید") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                OutlinedTextField(
                    value = amount,
                    onValueChange = { amount = it },
                    label = { Text("مبلغ") },
                    singleLine = true
                )
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    FilterChip(selected = !income, onClick = { income = false }, label = { Text("هزینه") })
                    FilterChip(selected = income, onClick = { income = true }, label = { Text("درآمد") })
                }
                OutlinedTextField(
                    value = category,
                    onValueChange = { category = it },
                    label = { Text("دسته (پیش‌فرض: سایر)") },
                    singleLine = true
                )
                OutlinedTextField(
                    value = description,
                    onValueChange = { description = it },
                    label = { Text("شرح") },
                    singleLine = true
                )
            }
        },
        confirmButton = {
            TextButton(onClick = {
                val value = normalizeDigits(amount).filter { it.isDigit() }.toLongOrNull()
                if (value != null) {
                    onSave(
                        Tx(
                            0,
                            System.currentTimeMillis(),
                            value,
                            if (income) TxType.INCOME else TxType.EXPENSE,
                            category.ifBlank { "سایر" },
                            description,
                            "دستی"
                        )
                    )
                }
            }) { Text("ثبت") }
        },
        dismissButton = { TextButton(onClick = onDismiss) { Text("انصراف") } }
    )
}
