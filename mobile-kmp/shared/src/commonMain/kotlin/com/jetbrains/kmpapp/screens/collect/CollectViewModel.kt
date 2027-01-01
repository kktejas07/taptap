package com.jetbrains.kmpapp.screens.collect

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.jetbrains.kmpapp.network.PaymentRequest
import com.jetbrains.kmpapp.network.TapTapApi
import com.jetbrains.kmpapp.storage.SecureStorage
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch

sealed class CollectState {
    object Idle : CollectState()
    object Loading : CollectState()
    data class Success(val paymentId: String, val method: String) : CollectState()
    data class Error(val message: String) : CollectState()
}

class CollectViewModel(
    private val api: TapTapApi,
    private val storage: SecureStorage
) : ViewModel() {

    private val _state = MutableStateFlow<CollectState>(CollectState.Idle)
    val state: StateFlow<CollectState> = _state.asStateFlow()

    fun createPayment(amountMinor: Int, method: String, code: String?) {
        val token = storage.getToken()
        val merchantId = storage.getMerchantId()
        
        if (token == null || merchantId == null) {
            _state.value = CollectState.Error("Session missing")
            return
        }

        viewModelScope.launch {
            _state.value = CollectState.Loading
            try {
                val request = PaymentRequest(
                    merchant_id = merchantId,
                    amount_minor = amountMinor,
                    currency = "INR",
                    method = method,
                    pay_code = code
                )
                val payment = api.createPayment(token, request)
                _state.value = CollectState.Success(payment.id, method)
            } catch (e: Exception) {
                _state.value = CollectState.Error(e.message ?: "Failed to create payment")
            }
        }
    }
}
