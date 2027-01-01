package com.jetbrains.kmpapp.screens.connect

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.jetbrains.kmpapp.network.TapTapApi
import com.jetbrains.kmpapp.storage.SecureStorage
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch

sealed class ConnectState {
    object Idle : ConnectState()
    object Loading : ConnectState()
    data class Success(val merchantName: String) : ConnectState()
    data class Error(val message: String) : ConnectState()
}

class ConnectViewModel(
    private val api: TapTapApi,
    private val storage: SecureStorage
) : ViewModel() {

    private val _state = MutableStateFlow<ConnectState>(ConnectState.Idle)
    val state: StateFlow<ConnectState> = _state.asStateFlow()

    init {
        // Auto connect if credentials exist
        val token = storage.getToken()
        val merchantId = storage.getMerchantId()
        if (token != null && merchantId != null) {
            connect(token, merchantId)
        }
    }

    fun connect(deviceToken: String, merchantId: String) {
        viewModelScope.launch {
            _state.value = ConnectState.Loading
            try {
                val merchant = api.getMerchant(merchantId, deviceToken)
                storage.saveToken(deviceToken)
                storage.saveMerchantId(merchantId)
                _state.value = ConnectState.Success(merchant.name)
            } catch (e: Exception) {
                _state.value = ConnectState.Error(e.message ?: "Failed to connect")
                storage.clear()
            }
        }
    }
}
