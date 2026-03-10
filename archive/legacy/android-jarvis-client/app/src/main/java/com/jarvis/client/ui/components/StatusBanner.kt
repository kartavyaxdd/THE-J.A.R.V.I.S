package com.jarvis.client.ui.components

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.CheckCircle
import androidx.compose.material.icons.filled.ErrorOutline
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.jarvis.client.ui.theme.ErrorRed
import com.jarvis.client.ui.theme.TealSuccess
import com.jarvis.client.ui.theme.TextPrimary

@Composable
fun StatusBanner(
    error: String?,
    success: String?,
    onDismiss: () -> Unit
) {
    when {
        !error.isNullOrBlank() -> {
            GlassCard(
                modifier = Modifier
                    .fillMaxWidth()
                    .clickable(onClick = onDismiss),
                backgroundColor = ErrorRed.copy(alpha = 0.16f)
            ) {
                Row(
                    modifier = Modifier.padding(14.dp),
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Icon(Icons.Default.ErrorOutline, contentDescription = null, tint = ErrorRed)
                    Spacer(modifier = Modifier.width(10.dp))
                    Text(error, style = MaterialTheme.typography.bodySmall, color = TextPrimary)
                }
            }
        }

        !success.isNullOrBlank() -> {
            GlassCard(
                modifier = Modifier
                    .fillMaxWidth()
                    .clickable(onClick = onDismiss),
                backgroundColor = TealSuccess.copy(alpha = 0.16f)
            ) {
                Row(
                    modifier = Modifier.padding(14.dp),
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Icon(Icons.Default.CheckCircle, contentDescription = null, tint = TealSuccess)
                    Spacer(modifier = Modifier.width(10.dp))
                    Text(success, style = MaterialTheme.typography.bodySmall, color = TextPrimary)
                }
            }
        }
    }
}
