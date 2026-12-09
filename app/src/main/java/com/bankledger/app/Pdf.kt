package com.bankledger.app

import android.graphics.Paint
import android.graphics.pdf.PdfDocument
import java.io.OutputStream

/** Writes text lines to an A4 PDF, starting a new page when the current one is full. */
object PdfExport {
    private const val PAGE_WIDTH = 595
    private const val PAGE_HEIGHT = 842
    private const val MARGIN = 40f
    private const val LINE_HEIGHT = 18f

    fun write(title: String, lines: List<String>, out: OutputStream) {
        val doc = PdfDocument()
        val body = Paint(Paint.ANTI_ALIAS_FLAG).apply { textSize = 11f }
        val heading = Paint(body).apply { textSize = 16f; isFakeBoldText = true }

        var pageNumber = 1
        var page = startPage(doc, pageNumber)
        var y = MARGIN + 20f
        page.canvas.drawText(title, MARGIN, y, heading)
        y += 2 * LINE_HEIGHT

        for (line in lines) {
            if (y > PAGE_HEIGHT - MARGIN) {
                doc.finishPage(page)
                pageNumber++
                page = startPage(doc, pageNumber)
                y = MARGIN + 20f
            }
            page.canvas.drawText(line, MARGIN, y, body)
            y += LINE_HEIGHT
        }

        doc.finishPage(page)
        doc.writeTo(out)
        doc.close()
    }

    private fun startPage(doc: PdfDocument, number: Int): PdfDocument.Page =
        doc.startPage(PdfDocument.PageInfo.Builder(PAGE_WIDTH, PAGE_HEIGHT, number).create())
}
