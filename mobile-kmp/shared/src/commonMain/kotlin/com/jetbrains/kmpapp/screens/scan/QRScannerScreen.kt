package com.jetbrains.kmpapp.screens.scan

import androidx.compose.runtime.Composable

@Composable
expect fun QRScannerScreen(
    onScanned: (String) -> Unit,
    onCancel: () -> Unit
)
