package com.jetbrains.kmpapp.screens.connect

import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import org.koin.compose.viewmodel.koinViewModel

@Composable
fun ConnectScreen(
    viewModel: ConnectViewModel = koinViewModel(),
    onConnected: (String) -> Unit
) {
    val state by viewModel.state.collectAsState()
    var token by remember { mutableStateOf("") }
    var merchantId by remember { mutableStateOf("") }

    LaunchedEffect(state) {
        if (state is ConnectState.Success) {
            onConnected((state as ConnectState.Success).merchantName)
        }
    }

    Column(
        modifier = Modifier.fillMaxSize().padding(16.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.Center
    ) {
        Text("Tap Tap", style = MaterialTheme.typography.headlineLarge)
        Spacer(modifier = Modifier.height(32.dp))

        when (val s = state) {
            is ConnectState.Loading -> {
                CircularProgressIndicator()
            }
            is ConnectState.Success -> {
                // Navigation handled by LaunchedEffect
            }
            else -> {
                OutlinedTextField(
                    value = token,
                    onValueChange = { token = it },
                    label = { Text("Device Token") },
                    modifier = Modifier.fillMaxWidth()
                )
                Spacer(modifier = Modifier.height(16.dp))
                OutlinedTextField(
                    value = merchantId,
                    onValueChange = { merchantId = it },
                    label = { Text("Merchant ID") },
                    modifier = Modifier.fillMaxWidth()
                )
                Spacer(modifier = Modifier.height(16.dp))
                if (s is ConnectState.Error) {
                    Text(s.message, color = MaterialTheme.colorScheme.error)
                    Spacer(modifier = Modifier.height(16.dp))
                }
                Button(
                    onClick = { viewModel.connect(token, merchantId) },
                    modifier = Modifier.fillMaxWidth()
                ) {
                    Text("Connect")
                }
            }
        }
    }
}
