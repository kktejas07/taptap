package com.jetbrains.kmpapp.screens.settings

import androidx.lifecycle.ViewModel
import com.jetbrains.kmpapp.storage.SecureStorage
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow

sealed class SettingsState {
    object Idle : SettingsState()
    object SignedOut : SettingsState()
}

class SettingsViewModel(
    private val storage: SecureStorage
) : ViewModel() {

    private val _state = MutableStateFlow<SettingsState>(SettingsState.Idle)
    val state: StateFlow<SettingsState> = _state.asStateFlow()

    fun getMerchantId(): String? = storage.getMerchantId()

    fun signOut() {
        storage.clear()
        _state.value = SettingsState.SignedOut
    }
}
