package com.jetbrains.kmpapp.screens.upi

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.jetbrains.kmpapp.network.Payment
import com.jetbrains.kmpapp.network.TapTapApi
import com.jetbrains.kmpapp.storage.SecureStorage
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch

sealed class UpiPaymentState {
    object Loading : UpiPaymentState()
    data class WaitingForPayment(val payment: Payment) : UpiPaymentState()
    data class Success(val paymentId: String) : UpiPaymentState()
    data class Error(val message: String) : UpiPaymentState()
}

class UpiPaymentViewModel(
    private val api: TapTapApi,
    private val storage: SecureStorage
) : ViewModel() {

    private val _state = MutableStateFlow<UpiPaymentState>(UpiPaymentState.Loading)
    val state: StateFlow<UpiPaymentState> = _state.asStateFlow()

    fun pollPaymentStatus(paymentId: String) {
        val token = storage.getToken() ?: return
        viewModelScope.launch {
            try {
                val payment = api.getPayment(token, paymentId)
                if (payment.state == "captured") {
                    _state.value = UpiPaymentState.Success(paymentId)
                } else {
                    _state.value = UpiPaymentState.WaitingForPayment(payment)
                    delay(3000)
                    pollPaymentStatus(paymentId)
                }
            } catch (e: Exception) {
                _state.value = UpiPaymentState.Error(e.message ?: "Failed to check payment status")
            }
        }
    }
}
