package com.jetbrains.kmpapp.screens.collect

import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import org.koin.compose.viewmodel.koinViewModel

@Composable
fun CollectScreen(
    amount: String,
    initialCode: String?,
    viewModel: CollectViewModel = koinViewModel(),
    onSuccess: (String) -> Unit,
    onUpiSuccess: (String) -> Unit,
    onCancel: () -> Unit
) {
    val state by viewModel.state.collectAsState()
    var code by remember { mutableStateOf(initialCode ?: "") }
    
    LaunchedEffect(state) {
        if (state is CollectState.Success) {
            // Handled below
        }
    }

    Column(
        modifier = Modifier.fillMaxSize().padding(16.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.Center
    ) {
        Text("Collect Payment", style = MaterialTheme.typography.headlineLarge)
        Spacer(modifier = Modifier.height(16.dp))
        Text("Amount: ₹$amount", style = MaterialTheme.typography.titleMedium)
        Spacer(modifier = Modifier.height(32.dp))

        when (val s = state) {
            is CollectState.Loading -> {
                CircularProgressIndicator()
                Spacer(modifier = Modifier.height(16.dp))
                Text("Processing...")
            }
            is CollectState.Success -> {
                LaunchedEffect(s.paymentId) {
                    if (s.method == "upi_qr") {
                        onUpiSuccess(s.paymentId)
                    } else {
                        onSuccess(s.paymentId)
                    }
                }
            }
            else -> {
                OutlinedTextField(
                    value = code,
                    onValueChange = { code = it },
                    label = { Text("Customer Code (for TapTap Wallet)") },
                    modifier = Modifier.fillMaxWidth()
                )
                
                Spacer(modifier = Modifier.height(16.dp))
                
                if (s is CollectState.Error) {
                    Text(s.message, color = MaterialTheme.colorScheme.error)
                    Spacer(modifier = Modifier.height(16.dp))
                }
                
                Button(
                    onClick = { 
                        val minor = (amount.toDoubleOrNull()?.times(100))?.toInt() ?: 0
                        viewModel.createPayment(minor, "taptap", code) 
                    },
                    enabled = code.isNotBlank(),
                    modifier = Modifier.fillMaxWidth()
                ) {
                    Text("Charge with Tap Tap Wallet")
                }
                
                Spacer(modifier = Modifier.height(16.dp))
                
                OutlinedButton(
                    onClick = {
                        val minor = (amount.toDoubleOrNull()?.times(100))?.toInt() ?: 0
                        viewModel.createPayment(minor, "upi_qr", null)
                    },
                    modifier = Modifier.fillMaxWidth()
                ) {
                    Text("Display UPI / QR Code")
                }
                
                Spacer(modifier = Modifier.height(8.dp))
                
                TextButton(onClick = onCancel) {
                    Text("Cancel")
                }
            }
        }
    }
}
