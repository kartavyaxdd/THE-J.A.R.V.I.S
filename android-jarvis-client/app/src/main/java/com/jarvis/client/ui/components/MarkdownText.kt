package com.jarvis.client.ui.components

import androidx.compose.foundation.layout.Column
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.withStyle
import com.jarvis.client.ui.theme.CyanAccent
import com.jarvis.client.ui.theme.PrimaryPurple
import com.jarvis.client.ui.theme.SurfaceVariant
import com.jarvis.client.ui.theme.TextPrimary

@Composable
fun MarkdownText(
    markdown: String,
    modifier: Modifier = Modifier,
    color: Color = TextPrimary
) {
    // Simple markdown parser for basic formatting
    val annotatedString = buildAnnotatedString {
        var currentIndex = 0
        val text = markdown
        
        // Process the text
        while (currentIndex < text.length) {
            when {
                // Code blocks ```
                text.startsWith("```", currentIndex) -> {
                    val endIndex = text.indexOf("```", currentIndex + 3)
                    if (endIndex > currentIndex) {
                        val codeContent = text.substring(currentIndex + 3, endIndex)
                            .trimStart('\n')
                            .trimEnd('\n')
                        
                        // Remove language identifier if present
                        val lines = codeContent.lines()
                        val code = if (lines.first().matches(Regex("^\\w+$"))) {
                            lines.drop(1).joinToString("\n")
                        } else {
                            codeContent
                        }
                        
                        withStyle(SpanStyle(
                            fontFamily = FontFamily.Monospace,
                            background = SurfaceVariant,
                            color = CyanAccent
                        )) {
                            append(code)
                        }
                        currentIndex = endIndex + 3
                    } else {
                        append(text[currentIndex])
                        currentIndex++
                    }
                }
                
                // Inline code `
                text[currentIndex] == '`' -> {
                    val endIndex = text.indexOf('`', currentIndex + 1)
                    if (endIndex > currentIndex) {
                        withStyle(SpanStyle(
                            fontFamily = FontFamily.Monospace,
                            background = SurfaceVariant.copy(alpha = 0.5f),
                            color = CyanAccent
                        )) {
                            append(text.substring(currentIndex + 1, endIndex))
                        }
                        currentIndex = endIndex + 1
                    } else {
                        append(text[currentIndex])
                        currentIndex++
                    }
                }
                
                // Bold **
                text.startsWith("**", currentIndex) -> {
                    val endIndex = text.indexOf("**", currentIndex + 2)
                    if (endIndex > currentIndex) {
                        withStyle(SpanStyle(fontWeight = FontWeight.Bold)) {
                            append(text.substring(currentIndex + 2, endIndex))
                        }
                        currentIndex = endIndex + 2
                    } else {
                        append(text[currentIndex])
                        currentIndex++
                    }
                }
                
                // Headers #
                text[currentIndex] == '#' && (currentIndex == 0 || text[currentIndex - 1] == '\n') -> {
                    var hashCount = 0
                    var idx = currentIndex
                    while (idx < text.length && text[idx] == '#') {
                        hashCount++
                        idx++
                    }
                    
                    val lineEnd = text.indexOf('\n', idx).let { if (it == -1) text.length else it }
                    val headerText = text.substring(idx, lineEnd).trim()
                    
                    withStyle(SpanStyle(
                        fontWeight = FontWeight.Bold,
                        color = PrimaryPurple
                    )) {
                        append(headerText)
                    }
                    append("\n")
                    currentIndex = lineEnd + 1
                }
                
                // Regular text
                else -> {
                    append(text[currentIndex])
                    currentIndex++
                }
            }
        }
    }
    
    Text(
        text = annotatedString,
        modifier = modifier,
        style = MaterialTheme.typography.bodyMedium,
        color = color
    )
}
