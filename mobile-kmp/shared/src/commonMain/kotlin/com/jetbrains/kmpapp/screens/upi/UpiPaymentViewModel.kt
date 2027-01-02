package com.jetbrains.kmpapp.screens.upi

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.jetbrains.kmpapp.network.ApiException
import com.jetbrains.kmpapp.network.Payment
import com.jetbrains.kmpapp.network.TapTapApi
import com.jetbrains.kmpapp.storage.SecureStorage
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch

sealed class UpiPaymentState {
    object Loading : UpiPaymentState()
    data class WaitingForPayment(val payment: Payment) : UpiPaymentState()
    data class Success(val paymentId: String) : UpiPaymentState()
    data class Error(val message: String) : UpiPaymentState()
}

private val PAID_STATES = setOf("captured", "partially_refunded", "refunded")
private val FAILED_STATES = setOf("failed", "canceled", "cancelled", "expired")

class UpiPaymentViewModel(
    private val api: TapTapApi,
    private val storage: SecureStorage
) : ViewModel() {

    private val _state = MutableStateFlow<UpiPaymentState>(UpiPaymentState.Loading)
    val state: StateFlow<UpiPaymentState> = _state.asStateFlow()

    private var pollJob: Job? = null
    private var pollAttempts = 0

    fun pollPaymentStatus(paymentId: String) {
        val token = storage.getToken() ?: run {
            _state.value = UpiPaymentState.Error("Session missing. Please reconnect.")
            return
        }
        pollJob?.cancel()
        pollAttempts = 0
        pollJob = viewModelScope.launch {
            while (isActive) {
                pollAttempts++
                try {
                    val payment = api.getPayment(token, paymentId)
                    when {
                        payment.state in PAID_STATES -> {
                            _state.value = UpiPaymentState.Success(paymentId)
                            return@launch
                        }
                        payment.state in FAILED_STATES -> {
                            _state.value = UpiPaymentState.Error(payment.failure_reason?.takeIf { it.isNotBlank() } ?: "Payment ${payment.state}. Ask the customer to try again.")
                            return@launch
                        }
                        else -> _state.value = UpiPaymentState.WaitingForPayment(payment)
                    }
                } catch (e: ApiException) {
                    _state.value = UpiPaymentState.Error(e.message ?: "Failed to check payment status")
                    return@launch
                } catch (e: Exception) {
                    // Transient network error: keep showing the QR and retry.
                    if (_state.value !is UpiPaymentState.WaitingForPayment) {
                        _state.value = UpiPaymentState.Error("Cannot reach the server. Check your connection.")
                        return@launch
                    }
                }
                if (pollAttempts >= 100) {
                    _state.value = UpiPaymentState.Error("Still waiting for payment. Check with the customer, then go back and try again.")
                    return@launch
                }
                delay(3000)
            }
        }
    }

    override fun onCleared() {
        pollJob?.cancel()
        super.onCleared()
    }
}
