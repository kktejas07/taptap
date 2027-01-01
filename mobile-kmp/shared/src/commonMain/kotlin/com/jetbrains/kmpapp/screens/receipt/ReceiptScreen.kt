package com.jetbrains.kmpapp.screens.receipt

import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import org.koin.compose.viewmodel.koinViewModel

@Composable
fun ReceiptScreen(
    paymentId: String,
    viewModel: ReceiptViewModel = koinViewModel(),
    onDone: () -> Unit
) {
    val state by viewModel.state.collectAsState()
    
    LaunchedEffect(paymentId) {
        viewModel.loadReceipt(paymentId)
    }

    Column(
        modifier = Modifier.fillMaxSize().padding(16.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.Center
    ) {
        when (val s = state) {
            is ReceiptState.Loading -> {
                CircularProgressIndicator()
                Spacer(modifier = Modifier.height(16.dp))
                Text("Loading receipt...")
            }
            is ReceiptState.Error -> {
                Text(s.message, color = MaterialTheme.colorScheme.error)
                Spacer(modifier = Modifier.height(32.dp))
                Button(onClick = onDone) {
                    Text("Return Home")
                }
            }
            is ReceiptState.Success -> {
                Text("Payment Successful!", style = MaterialTheme.typography.headlineMedium)
                Spacer(modifier = Modifier.height(8.dp))
                
                // Convert minor to major
                val majorAmount = s.payment.amount_minor / 100.0
                Text("₹${majorAmount}", style = MaterialTheme.typography.headlineLarge)
                
                Spacer(modifier = Modifier.height(16.dp))
                Text("Status: ${s.payment.state.uppercase()}")
                Text("Method: ${s.payment.method}")
                Text("ID: ${s.payment.id}")
                
                Spacer(modifier = Modifier.height(64.dp))
                Button(
                    onClick = onDone,
                    modifier = Modifier.fillMaxWidth().height(56.dp)
                ) {
                    Text("New Sale")
                }
            }
        }
    }
}
