package com.bankledger.app

import android.util.Xml
import org.xmlpull.v1.XmlPullParser
import java.io.ByteArrayInputStream
import java.io.InputStream
import java.io.OutputStream
import java.text.ParseException
import java.text.SimpleDateFormat
import java.util.Locale
import java.util.zip.ZipEntry
import java.util.zip.ZipInputStream
import java.util.zip.ZipOutputStream

/** Minimal .xlsx reader and writer, built on the platform's zip and XML classes. */
object Xlsx {
    private const val XML_HEADER = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>"""
    private const val SHEET_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"
    private const val REL_WORKSHEET = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet"
    private const val MAX_SHEET_NAME = 31

    /** Reads the first sheet. Columns: date, type, amount, category, description. The first row is a header. */
    fun readTransactions(input: InputStream, account: String = DEFAULT_ACCOUNT): List<Pair<Tx, String>> {
        val parts = unzip(input)
        val sheet = parts["xl/worksheets/sheet1.xml"] ?: throw IllegalArgumentException("no first sheet")
        val shared = sharedStrings(parts["xl/sharedStrings.xml"])
        return sheetRows(sheet, shared).drop(1).mapNotNull { toTransaction(it, account) }
    }

    /** Writes several sheets, each a list of rows whose first row is the header. Names are at most 31 characters. */
    fun writeBook(sheets: List<Pair<String, List<List<Any>>>>, out: OutputStream) {
        val parts = linkedMapOf(
            "[Content_Types].xml" to contentTypes(sheets.size),
            "_rels/.rels" to ROOT_RELS,
            "xl/workbook.xml" to workbookXml(sheets.map { it.first }),
            "xl/_rels/workbook.xml.rels" to workbookRels(sheets.size),
        )
        sheets.forEachIndexed { index, (_, rows) -> parts["xl/worksheets/sheet${index + 1}.xml"] = sheetXml(rows) }
        ZipOutputStream(out).use { zip ->
            for ((name, text) in parts) {
                zip.putNextEntry(ZipEntry(name))
                zip.write(text.toByteArray(Charsets.UTF_8))
                zip.closeEntry()
            }
        }
    }

    private fun unzip(input: InputStream): Map<String, ByteArray> {
        val parts = HashMap<String, ByteArray>()
        ZipInputStream(input).use { zip ->
            var entry = zip.nextEntry
            while (entry != null) {
                parts[entry.name] = zip.readBytes()
                entry = zip.nextEntry
            }
        }
        return parts
    }

    private fun toTransaction(row: Map<Int, String>, account: String): Pair<Tx, String>? {
        val date = parseDate(row[0].orEmpty()) ?: return null
        val amount = row[2]?.let { parseAmount(it) } ?: return null
        val typeText = row[1].orEmpty()
        val type = if (typeText.contains("درآمد") || typeText.contains("واریز")) TxType.INCOME else TxType.EXPENSE
        val category = row[3].orEmpty().ifBlank { Categories.OTHER }
        val description = row[4].orEmpty()
        val tx = Tx(
            id = 0, date = date, amount = amount, type = type, category = category,
            description = description, source = SOURCE_EXCEL, account = account,
        )
        return tx to "xlsx:$date:${type.name}:$amount:$description"
    }

    private fun parseAmount(raw: String): Long? =
        normalizeDigits(raw).filter { it.isDigit() || it == '.' }.toDoubleOrNull()?.toLong()

    private fun parseDate(raw: String): Long? {
        val text = normalizeDigits(raw).trim()
        // Excel stores dates as day serials when the cell is a date
        text.toDoubleOrNull()?.let { serial -> return ((serial - 25569) * 86_400_000L).toLong() }
        for (pattern in listOf("yyyy-MM-dd", "yyyy/MM/dd")) {
            try {
                return SimpleDateFormat(pattern, Locale.US).parse(text)?.time
            } catch (e: ParseException) {
                // try the next pattern
            }
        }
        return null
    }

    private fun parser(bytes: ByteArray): XmlPullParser =
        Xml.newPullParser().apply { setInput(ByteArrayInputStream(bytes), "UTF-8") }

    private fun sharedStrings(bytes: ByteArray?): List<String> {
        if (bytes == null) return emptyList()
        val out = mutableListOf<String>()
        val p = parser(bytes)
        val current = StringBuilder()
        var inItem = false
        var inText = false
        var event = p.eventType
        while (event != XmlPullParser.END_DOCUMENT) {
            when (event) {
                XmlPullParser.START_TAG -> when (p.name) {
                    "si" -> { inItem = true; current.clear() }
                    "t" -> inText = true
                }
                XmlPullParser.TEXT -> if (inItem && inText) current.append(p.text)
                XmlPullParser.END_TAG -> when (p.name) {
                    "t" -> inText = false
                    "si" -> { out += current.toString(); inItem = false }
                }
            }
            event = p.next()
        }
        return out
    }

    private fun sheetRows(bytes: ByteArray, shared: List<String>): List<Map<Int, String>> {
        val rows = mutableListOf<Map<Int, String>>()
        val p = parser(bytes)
        var row = mutableMapOf<Int, String>()
        var col = 0
        var cellType: String? = null
        val value = StringBuilder()
        var capture = false
        var event = p.eventType
        while (event != XmlPullParser.END_DOCUMENT) {
            when (event) {
                XmlPullParser.START_TAG -> when (p.name) {
                    "row" -> { row = mutableMapOf() }
                    "c" -> {
                        col = columnIndex(p.getAttributeValue(null, "r"))
                        cellType = p.getAttributeValue(null, "t")
                        value.clear()
                    }
                    "v", "t" -> capture = true
                }
                XmlPullParser.TEXT -> if (capture) value.append(p.text)
                XmlPullParser.END_TAG -> when (p.name) {
                    "v", "t" -> capture = false
                    "c" -> {
                        val raw = value.toString()
                        row[col] = if (cellType == "s") shared.getOrElse(raw.toIntOrNull() ?: -1) { "" } else raw
                    }
                    "row" -> rows += row
                }
            }
            event = p.next()
        }
        return rows
    }

    /** "A1" -> 0, "B3" -> 1 */
    private fun columnIndex(ref: String?): Int {
        var n = 0
        for (ch in ref.orEmpty()) {
            if (ch !in 'A'..'Z') break
            n = n * 26 + (ch - 'A' + 1)
        }
        return n - 1
    }

    private fun sheetXml(rows: List<List<Any>>): String {
        val sb = StringBuilder(XML_HEADER)
        sb.append("<worksheet xmlns=\"http://schemas.openxmlformats.org/spreadsheetml/2006/main\"><sheetData>")
        rows.forEachIndexed { r, cells ->
            sb.append("<row r=\"${r + 1}\">")
            cells.forEachIndexed { c, value ->
                val ref = "${'A' + c}${r + 1}"
                if (value is Number) {
                    sb.append("<c r=\"$ref\"><v>$value</v></c>")
                } else {
                    sb.append("<c r=\"$ref\" t=\"inlineStr\"><is><t>${escape(value.toString())}</t></is></c>")
                }
            }
            sb.append("</row>")
        }
        sb.append("</sheetData></worksheet>")
        return sb.toString()
    }

    private fun contentTypes(sheetCount: Int): String {
        val sheetOverrides = (1..sheetCount).joinToString("") {
            "<Override PartName=\"/xl/worksheets/sheet${it}.xml\" ContentType=\"$SHEET_TYPE\"/>"
        }
        return XML_HEADER +
            "<Types xmlns=\"http://schemas.openxmlformats.org/package/2006/content-types\">" +
            "<Default Extension=\"rels\" ContentType=\"application/vnd.openxmlformats-package.relationships+xml\"/>" +
            "<Default Extension=\"xml\" ContentType=\"application/xml\"/>" +
            "<Override PartName=\"/xl/workbook.xml\" ContentType=\"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml\"/>" +
            sheetOverrides +
            "</Types>"
    }

    private fun workbookXml(sheetNames: List<String>): String {
        val sheets = sheetNames.mapIndexed { index, name ->
            "<sheet name=\"${escape(name.take(MAX_SHEET_NAME))}\" sheetId=\"${index + 1}\" r:id=\"rId${index + 1}\"/>"
        }.joinToString("")
        return XML_HEADER +
            "<workbook xmlns=\"http://schemas.openxmlformats.org/spreadsheetml/2006/main\" " +
            "xmlns:r=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships\">" +
            "<sheets>$sheets</sheets></workbook>"
    }

    private fun workbookRels(sheetCount: Int): String {
        val relations = (1..sheetCount).joinToString("") {
            "<Relationship Id=\"rId${it}\" Type=\"$REL_WORKSHEET\" Target=\"worksheets/sheet${it}.xml\"/>"
        }
        return XML_HEADER +
            "<Relationships xmlns=\"http://schemas.openxmlformats.org/package/2006/relationships\">" +
            relations +
            "</Relationships>"
    }

    private fun escape(s: String) = s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

    private val ROOT_RELS = XML_HEADER +
        "<Relationships xmlns=\"http://schemas.openxmlformats.org/package/2006/relationships\">" +
        "<Relationship Id=\"rId1\" Type=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument\" Target=\"xl/workbook.xml\"/>" +
        "</Relationships>"
}
