package com.bankledger.app

import android.content.Context
import java.io.File
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/** Writes local diagnostics that the user can view or export from the app. */
object AppLog {
    private const val MAX_BYTES = 512_000L
    private const val LOG_NAME = "ledger.log"
    private const val PREVIOUS_LOG_NAME = "$LOG_NAME.1"
    private val stamp = SimpleDateFormat("yyyy-MM-dd HH:mm:ss.SSS", Locale.US)
    private var logFile: File? = null

    fun init(context: Context) {
        if (logFile != null) return
        val dir = File(context.filesDir, "logs").apply { mkdirs() }
        // Previous versions logged message excerpts, including rejected authentication SMS.
        File(dir, "app.log").delete()
        File(dir, "app.log.1").delete()
        logFile = File(dir, LOG_NAME)
        rotate(dir)
        info("log started: ${logFile?.absolutePath}")
    }

    fun info(message: String) = write("I", message)

    fun debug(message: String) = write("D", message)

    fun error(message: String, throwable: Throwable? = null) {
        val detail = throwable?.let { ": ${it.javaClass.simpleName}: ${it.message}\n${it.stackTraceToString()}" }
        write("E", message + (detail ?: ""))
    }

    fun text(): String =
        logFile?.takeIf { it.exists() }?.readText() ?: "هنوز لاگی ثبت نشده است."

    /** The rotated log followed by the current one, for exporting as a single text file. */
    fun exportText(): String {
        val current = logFile ?: return text()
        val previous = File(current.parentFile, PREVIOUS_LOG_NAME)
        val older = if (previous.exists()) previous.readText() + "\n" else ""
        return older + text()
    }

    fun path(): String = logFile?.absolutePath.orEmpty()

    @Synchronized
    private fun write(level: String, message: String) {
        val file = logFile ?: return
        runCatching { file.appendText("${stamp.format(Date())} $level $message\n") }
    }

    private fun rotate(dir: File) {
        val file = logFile ?: return
        if (file.length() <= MAX_BYTES) return
        val previous = File(dir, PREVIOUS_LOG_NAME)
        if (previous.exists()) previous.delete()
        file.renameTo(previous)
    }
}
