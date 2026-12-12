package com.bankledger.app

import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

// Dark palette, shared by every screen so text stays readable and colours mean the same thing everywhere
val BgColor = Color(0xFF0F1420)
val CardColor = Color(0xFF1F2739)
val FieldColor = Color(0xFF252E42)
val TextColor = Color(0xFFE6E9F2)
val MutedColor = Color(0xFF8C96AB)
val AccentColor = Color(0xFF6C8CFF)
val IncomeColor = Color(0xFF34D399)
val ExpenseColor = Color(0xFFF87171)
val BalanceColor = Color(0xFF60A5FA)

private val DarkColors = darkColorScheme(
    primary = AccentColor,
    background = BgColor,
    surface = CardColor,
    onPrimary = Color.White,
    onBackground = TextColor,
    onSurface = TextColor,
)

@Composable
fun LedgerTheme(content: @Composable () -> Unit) {
    MaterialTheme(colorScheme = DarkColors, content = content)
}

/** A titled figure in a glass panel, such as the balance or this month's income. */
@Composable
fun SummaryCard(title: String, value: String, color: Color, modifier: Modifier = Modifier) {
    Column(modifier.glass().padding(14.dp)) {
        Text(title, color = MutedColor, fontSize = 12.sp)
        Text(value, color = color, fontSize = 17.sp, fontWeight = FontWeight.Bold)
    }
}
