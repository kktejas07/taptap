package com.jetbrains.kmpapp.storage

import android.content.Context

class AndroidSecureStorage(context: Context) : SecureStorage {
    private val prefs = context.getSharedPreferences("taptap_prefs", Context.MODE_PRIVATE)

    override fun saveToken(token: String) {
        prefs.edit().putString("auth_token", token).apply()
    }

    override fun getToken(): String? {
        return prefs.getString("auth_token", null)
    }

    override fun saveMerchantId(merchantId: String) {
        prefs.edit().putString("merchant_id", merchantId).apply()
    }

    override fun getMerchantId(): String? {
        return prefs.getString("merchant_id", null)
    }

    override fun clear() {
        prefs.edit().clear().apply()
    }
}
