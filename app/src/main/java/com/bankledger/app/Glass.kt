package com.bankledger.app

import androidx.compose.animation.core.Spring
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.spring
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.interaction.collectIsPressedAsState
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Shape
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.unit.dp

private val GlassShape = RoundedCornerShape(22.dp)

/** Dark base with soft coloured light behind it, so the translucent glass panels have something to show through. */
@Composable
fun GlassBackground(content: @Composable () -> Unit) {
    Box(
        Modifier
            .fillMaxSize()
            .background(Brush.verticalGradient(listOf(Color(0xFF141B2D), BgColor, Color(0xFF090D17))))
            .drawBehind {
                val blobs = listOf(
                    Offset(size.width * 0.12f, size.height * 0.08f) to Color(0x406C8CFF),
                    Offset(size.width * 0.95f, size.height * 0.45f) to Color(0x3322D3EE),
                    Offset(size.width * 0.3f, size.height * 0.95f) to Color(0x33A78BFA),
                )
                for ((center, color) in blobs) {
                    drawRect(
                        brush = Brush.radialGradient(
                            listOf(color, Color.Transparent),
                            center = center,
                            radius = size.width * 0.6f,
                        ),
                    )
                }
            }
    ) { content() }
}

/** A frosted panel: a light translucent fill with a brighter edge at the top, clipped to rounded corners. */
fun Modifier.glass(shape: Shape = GlassShape): Modifier = this
    .clip(shape)
    .background(
        Brush.verticalGradient(listOf(Color.White.copy(alpha = 0.16f), Color.White.copy(alpha = 0.05f))),
        shape,
    )
    .border(
        1.dp,
        Brush.linearGradient(listOf(Color.White.copy(alpha = 0.5f), Color.White.copy(alpha = 0.05f))),
        shape,
    )

/** Shrinks a panel slightly while it is pressed, then springs it back. */
@Composable
fun Modifier.pressFeedback(source: MutableInteractionSource): Modifier {
    val pressed by source.collectIsPressedAsState()
    val scale by animateFloatAsState(
        targetValue = if (pressed) 0.97f else 1f,
        animationSpec = spring(dampingRatio = Spring.DampingRatioMediumBouncy, stiffness = Spring.StiffnessMedium),
        label = "press",
    )
    return this.graphicsLayer {
        scaleX = scale
        scaleY = scale
    }
}
