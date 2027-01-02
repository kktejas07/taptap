package com.jetbrains.kmpapp.screens.upi

import androidx.compose.foundation.Image
import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import com.jetbrains.kmpapp.network.Payment
import io.github.alexzhirkevich.qrose.rememberQrCodePainter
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
                Text("Preparing payment…")
            }
            is UpiPaymentState.WaitingForPayment -> {
                WaitingContent(s.payment, onCancel)
            }
            is UpiPaymentState.Success -> {
                LaunchedEffect(Unit) {
                    onSuccess(s.paymentId)
                }
            }
            is UpiPaymentState.Error -> {
                Text(s.message, color = MaterialTheme.colorScheme.error, textAlign = TextAlign.Center)
                Spacer(modifier = Modifier.height(32.dp))
                Button(onClick = onCancel) {
                    Text("Back")
                }
            }
        }
    }
}

@Composable
private fun WaitingContent(payment: Payment, onCancel: () -> Unit) {
    val qrText = payment.next_action?.qr_data
        ?: payment.next_action?.intent_url
        ?: payment.next_action?.image_url
    Text("Scan UPI QR Code", style = MaterialTheme.typography.headlineMedium)
    Spacer(modifier = Modifier.height(8.dp))
    Text("Amount: ₹${payment.amount_minor / 100.0}", style = MaterialTheme.typography.titleLarge)
    Spacer(modifier = Modifier.height(16.dp))
    if (qrText != null) {
        Image(
            painter = rememberQrCodePainter(qrText),
            contentDescription = "UPI payment QR code",
            modifier = Modifier.size(260.dp)
        )
        Spacer(modifier = Modifier.height(8.dp))
        Text(qrText, style = MaterialTheme.typography.bodySmall, textAlign = TextAlign.Center)
    } else {
        Text("Waiting for the payment link…", textAlign = TextAlign.Center)
    }
    Spacer(modifier = Modifier.height(24.dp))
    CircularProgressIndicator()
    Spacer(modifier = Modifier.height(16.dp))
    Text("Waiting for the customer to pay…", textAlign = TextAlign.Center)
    Spacer(modifier = Modifier.height(24.dp))
    TextButton(onClick = onCancel) {
        Text("Cancel")
    }
}
