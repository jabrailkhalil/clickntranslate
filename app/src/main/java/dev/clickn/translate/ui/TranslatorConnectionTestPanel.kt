package dev.clickn.translate.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.size
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExposedDropdownMenuBox
import androidx.compose.material3.ExposedDropdownMenuDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.MenuAnchorType
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.res.pluralStringResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import dev.clickn.translate.R
import dev.clickn.translate.translate.ConnectionBalance
import dev.clickn.translate.translate.TestResult
import dev.clickn.translate.translate.formatConnectionBalance
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.launch

@Composable
internal fun TranslatorConnectionTestPanel(
    inputKey: Any,
    onTest: suspend () -> TestResult,
    onModels: (List<String>) -> Unit,
) {
    key(inputKey) {
        val scope = rememberCoroutineScope()
        val publishModels by rememberUpdatedState(onModels)
        var result by remember { mutableStateOf<TestResult?>(null) }
        var running by remember { mutableStateOf(false) }
        Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
                OutlinedButton(
                    enabled = !running,
                    onClick = start@{
                        if (running) return@start
                        running = true
                        result = null
                        publishModels(emptyList())
                        scope.launch {
                            try {
                                val tested = onTest()
                                ensureActive()
                                result = tested
                                publishModels(tested.models)
                            } finally {
                                running = false
                            }
                        }
                    },
                ) {
                    Text(stringResource(if (running) R.string.settings_test_testing else R.string.settings_test_connection))
                }
                if (running) CircularProgressIndicator(Modifier.size(18.dp), strokeWidth = 2.dp)
            }
            result?.let { tested ->
                val palette = MaterialTheme.colorScheme
                val style = MaterialTheme.typography.bodySmall
                Text(tested.message, style = style, color = if (tested.success) palette.primary else palette.error)
                when (val balance = tested.balance) {
                    null -> Unit
                    is ConnectionBalance.Available -> {
                        val locale = LocalConfiguration.current.locales[0]
                        Text(
                            stringResource(R.string.settings_test_balance_format, formatConnectionBalance(balance, locale)),
                            style = style,
                            color = palette.onSurfaceVariant,
                        )
                    }
                    is ConnectionBalance.Failed -> Text(
                        stringResource(R.string.settings_test_balance_failed), style = style, color = palette.error,
                    )
                }
            }
        }
    }
}

@Composable
internal fun TranslatorModelPicker(models: List<String>, onSelect: (String) -> Unit) {
    if (models.isEmpty()) return
    var open by remember(models) { mutableStateOf(false) }
    ExposedDropdownMenuBox(expanded = open, onExpandedChange = { open = it }) {
        OutlinedTextField(
            value = "",
            onValueChange = {},
            readOnly = true,
            singleLine = true,
            modifier = Modifier.fillMaxWidth().menuAnchor(MenuAnchorType.PrimaryNotEditable),
            label = { Text(stringResource(R.string.settings_test_pick_model)) },
            placeholder = { Text(pluralStringResource(R.plurals.settings_test_model_count, models.size, models.size)) },
            trailingIcon = { ExposedDropdownMenuDefaults.TrailingIcon(open) },
        )
        ExposedDropdownMenu(expanded = open, onDismissRequest = { open = false }) {
            models.forEach { model ->
                DropdownMenuItem(
                    text = { Text(model) },
                    onClick = {
                        open = false
                        onSelect(model)
                    },
                )
            }
        }
    }
}
