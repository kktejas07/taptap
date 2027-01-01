package com.jetbrains.kmpapp.screens.receipt

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.jetbrains.kmpapp.network.Payment
import com.jetbrains.kmpapp.network.TapTapApi
import com.jetbrains.kmpapp.storage.SecureStorage
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch

sealed class ReceiptState {
    object Loading : ReceiptState()
    data class Success(val payment: Payment) : ReceiptState()
    data class Error(val message: String) : ReceiptState()
}

class ReceiptViewModel(
    private val api: TapTapApi,
    private val storage: SecureStorage
) : ViewModel() {

    private val _state = MutableStateFlow<ReceiptState>(ReceiptState.Loading)
    val state: StateFlow<ReceiptState> = _state.asStateFlow()

    fun loadReceipt(paymentId: String) {
        val token = storage.getToken()
        if (token == null) {
            _state.value = ReceiptState.Error("Session missing")
            return
        }

        viewModelScope.launch {
            _state.value = ReceiptState.Loading
            try {
                val payment = api.getPayment(token, paymentId)
                _state.value = ReceiptState.Success(payment)
            } catch (e: Exception) {
                _state.value = ReceiptState.Error(e.message ?: "Failed to load receipt")
            }
        }
    }
}
