package com.jetbrains.kmpapp.screens.upi

import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import org.koin.compose.viewmodel.koinViewModel

@Composable
fun UpiPaymentScreen(
    paymentId: String,
    viewModel: UpiPaymentViewModel = koinViewModel(),
    onSuccess: (String) -> Unit,
    onCancel: () -> Unit
) {
    val state by viewModel.state.collectAsState()

    LaunchedEffect(paymentId) {
        viewModel.pollPaymentStatus(paymentId)
    }

    Column(
        modifier = Modifier.fillMaxSize().padding(16.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.Center
    ) {
        when (val s = state) {
            is UpiPaymentState.Loading -> {
                CircularProgressIndicator()
                Spacer(modifier = Modifier.height(16.dp))
                Text("Initializing UPI QR...")
            }
            is UpiPaymentState.WaitingForPayment -> {
                Text("Scan UPI QR Code", style = MaterialTheme.typography.headlineMedium)
                Spacer(modifier = Modifier.height(16.dp))
                Text("Amount: ₹${s.payment.amount_minor / 100.0}", style = MaterialTheme.typography.titleLarge)
                Spacer(modifier = Modifier.height(32.dp))
                CircularProgressIndicator()
                Spacer(modifier = Modifier.height(16.dp))
                Text("Waiting for customer approval...")
            }
            is UpiPaymentState.Success -> {
                LaunchedEffect(Unit) {
                    onSuccess(s.paymentId)
                }
            }
            is UpiPaymentState.Error -> {
                Text(s.message, color = MaterialTheme.colorScheme.error)
                Spacer(modifier = Modifier.height(32.dp))
                Button(onClick = onCancel) {
                    Text("Cancel")
                }
            }
        }
    }
}
