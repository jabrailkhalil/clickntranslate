package dev.clickn.translate.ui

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable

@Composable
internal fun DestructiveTextButton(label: String, onClick: () -> Unit, enabled: Boolean = true) {
    val destructiveTint = MaterialTheme.colorScheme.error
    TextButton(onClick = onClick, enabled = enabled) {
        Text(text = label, color = destructiveTint)
    }
}
