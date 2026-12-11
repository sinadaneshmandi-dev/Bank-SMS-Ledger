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

    /** Reads the first sheet. Columns: date, type, amount, category, description. The first row is a header. */
    fun readTransactions(input: InputStream, account: String = DEFAULT_ACCOUNT): List<Pair<Tx, String>> {
        val parts = HashMap<String, ByteArray>()
        ZipInputStream(input).use { zip ->
            var entry = zip.nextEntry
            while (entry != null) {
                parts[entry.name] = zip.readBytes()
                entry = zip.nextEntry
            }
        }
        val sheet = parts["xl/worksheets/sheet1.xml"] ?: throw IllegalArgumentException("no first sheet")
        val shared = sharedStrings(parts["xl/sharedStrings.xml"])
        return sheetRows(sheet, shared).drop(1).mapNotNull { toTransaction(it, account) }
    }

    /** Writes rows as a one-sheet workbook. The first row is the header; numbers stay numeric. */
    fun write(rows: List<List<Any>>, out: OutputStream) {
        ZipOutputStream(out).use { zip ->
            fun add(name: String, text: String) {
                zip.putNextEntry(ZipEntry(name))
                zip.write(text.toByteArray(Charsets.UTF_8))
                zip.closeEntry()
            }
            add("[Content_Types].xml", CONTENT_TYPES)
            add("_rels/.rels", ROOT_RELS)
            add("xl/workbook.xml", WORKBOOK)
            add("xl/_rels/workbook.xml.rels", WORKBOOK_RELS)
            add("xl/worksheets/sheet1.xml", sheetXml(rows))
        }
    }

    /** Writes several sheets, each a list of rows. The first row of each is its header. Names are at most 31 characters. */
    fun writeBook(sheets: List<Pair<String, List<List<Any>>>>, out: OutputStream) {
        val extraTypes = sheets.indices.drop(1).joinToString("") { i ->
            "<Override PartName=\"/xl/worksheets/sheet${i + 1}.xml\" " +
                "ContentType=\"application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml\"/>"
        }
        val sheetTags = sheets.mapIndexed { i, (name, _) ->
            "<sheet name=\"${escape(name.take(31))}\" sheetId=\"${i + 1}\" r:id=\"rId${i + 1}\"/>"
        }.joinToString("")
        val relations = sheets.indices.drop(1).joinToString("") { i ->
            "<Relationship Id=\"rId${i + 1}\" " +
                "Type=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet\" " +
                "Target=\"worksheets/sheet${i + 1}.xml\"/>"
        }
        ZipOutputStream(out).use { zip ->
            fun add(name: String, text: String) {
                zip.putNextEntry(ZipEntry(name))
                zip.write(text.toByteArray(Charsets.UTF_8))
                zip.closeEntry()
            }
            add("[Content_Types].xml", CONTENT_TYPES.replace("</Types>", extraTypes + "</Types>"))
            add("_rels/.rels", ROOT_RELS)
            add(
                "xl/workbook.xml",
                WORKBOOK.replace(
                    "<sheets><sheet name=\"Report\" sheetId=\"1\" r:id=\"rId1\"/></sheets>",
                    "<sheets>$sheetTags</sheets>",
                ),
            )
            add("xl/_rels/workbook.xml.rels", WORKBOOK_RELS.replace("</Relationships>", relations + "</Relationships>"))
            sheets.forEachIndexed { i, (_, rows) -> add("xl/worksheets/sheet${i + 1}.xml", sheetXml(rows)) }
        }
    }

    private fun toTransaction(row: Map<Int, String>, account: String): Pair<Tx, String>? {
        val date = parseDate(row[0].orEmpty()) ?: return null
        val amount = row[2]?.let { parseAmount(it) } ?: return null
        val typeText = row[1].orEmpty()
        val type = if (typeText.contains("درآمد") || typeText.contains("واریز")) TxType.INCOME else TxType.EXPENSE
        val category = row[3].orEmpty().ifBlank { "سایر" }
        val description = row[4].orEmpty()
        val tx = Tx(0, date, amount, type, category, description, "اکسل", null, account)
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

    private fun escape(s: String) = s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

    private const val XML_HEADER = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>"""

    private val CONTENT_TYPES = XML_HEADER +
        "<Types xmlns=\"http://schemas.openxmlformats.org/package/2006/content-types\">" +
        "<Default Extension=\"rels\" ContentType=\"application/vnd.openxmlformats-package.relationships+xml\"/>" +
        "<Default Extension=\"xml\" ContentType=\"application/xml\"/>" +
        "<Override PartName=\"/xl/workbook.xml\" ContentType=\"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml\"/>" +
        "<Override PartName=\"/xl/worksheets/sheet1.xml\" ContentType=\"application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml\"/>" +
        "</Types>"

    private val ROOT_RELS = XML_HEADER +
        "<Relationships xmlns=\"http://schemas.openxmlformats.org/package/2006/relationships\">" +
        "<Relationship Id=\"rId1\" Type=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument\" Target=\"xl/workbook.xml\"/>" +
        "</Relationships>"

    private val WORKBOOK = XML_HEADER +
        "<workbook xmlns=\"http://schemas.openxmlformats.org/spreadsheetml/2006/main\" " +
        "xmlns:r=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships\">" +
        "<sheets><sheet name=\"Report\" sheetId=\"1\" r:id=\"rId1\"/></sheets></workbook>"

    private val WORKBOOK_RELS = XML_HEADER +
        "<Relationships xmlns=\"http://schemas.openxmlformats.org/package/2006/relationships\">" +
        "<Relationship Id=\"rId1\" Type=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet\" Target=\"worksheets/sheet1.xml\"/>" +
        "</Relationships>"
}
