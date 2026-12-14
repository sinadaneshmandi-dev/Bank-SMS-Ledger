import unittest
from unittest.mock import Mock, patch

from bank_ledger.reports import savings_report
from bank_ledger.text import shape, wrap_logical_text
from bank_ledger.ui import native_text, notices


class DisplayTextTest(unittest.TestCase):
    def test_windows_controls_get_logical_text(self):
        with patch.object(native_text, "IS_WINDOWS", True):
            self.assertEqual(native_text.display_text("عملیات"), "عملیات")
            self.assertEqual(native_text.display_text("مبلغ (تومان)"), "مبلغ (تومان)")

    def test_linux_controls_get_text_tk_can_draw(self):
        with patch.object(native_text, "IS_WINDOWS", False):
            self.assertEqual(native_text.display_text("عملیات"), shape("عملیات"))

    def test_windows_dialog_keeps_words_line_breaks_and_numbers(self):
        message = "۱۲۰ تراکنش اضافه شد.\n53 ردیف خوانده نشد."
        with patch.object(native_text, "IS_WINDOWS", True), patch.object(notices.messagebox, "showinfo") as show:
            parent = Mock()
            notices.showinfo("انجام شد", message, parent=parent)
            show.assert_called_once_with(
                "\u200f\u200fانجام شد",
                "\u200f\u200f۱۲۰ تراکنش اضافه شد.\n\u200f\u200f53 ردیف خوانده نشد.",
                parent=parent,
            )

    def test_windows_leaves_a_latin_line_alone(self):
        path = r"C:\Users\sinad\report.pdf"
        with patch.object(native_text, "IS_WINDOWS", True), patch.object(notices.messagebox, "showinfo") as show:
            notices.showinfo("ذخیره شد", path)
            show.assert_called_once_with("\u200f\u200fذخیره شد", path)

    def test_linux_dialog_shapes_each_line_once(self):
        lines = ["۱۲۰ تراکنش اضافه شد.", "53 ردیف خوانده نشد."]
        with patch.object(native_text, "IS_WINDOWS", False):
            self.assertEqual(native_text.dialog_body("\n".join(lines)), "\n".join(map(shape, lines)))

    def test_wrapping_uses_logical_word_order(self):
        text = "هزینه‌ها بیشتر است؛ پس‌انداز نمی‌شود."
        words = text.split()
        # A measure that fits two words per line, whatever the shaping does to character counts
        measure = lambda candidate: candidate.count(" ") + 1
        expected = "\n".join([shape(" ".join(words[:2])), shape(" ".join(words[2:4])), shape(words[4])])
        self.assertEqual(wrap_logical_text(text, 2, measure, shape), expected)

    def test_savings_note_is_kept_for_the_screen_and_the_exports(self):
        report = savings_report([])
        self.assertEqual(len(report.rows), 4)
        self.assertTrue(report.note)
        self.assertEqual(report.table()[-1], [report.note, ""])
        self.assertIn(report.note, report.lines()[-1])


if __name__ == "__main__":
    unittest.main()
