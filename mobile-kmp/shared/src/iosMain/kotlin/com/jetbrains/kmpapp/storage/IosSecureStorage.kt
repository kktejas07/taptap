package com.jetbrains.kmpapp.storage

import platform.Foundation.NSUserDefaults

class IosSecureStorage : SecureStorage {
    private val defaults = NSUserDefaults.standardUserDefaults

    override fun saveToken(token: String) {
        defaults.setObject(token, forKey = "auth_token")
    }

    override fun getToken(): String? {
        return defaults.stringForKey("auth_token")
    }

    override fun saveMerchantId(merchantId: String) {
        defaults.setObject(merchantId, forKey = "merchant_id")
    }

    override fun getMerchantId(): String? {
        return defaults.stringForKey("merchant_id")
    }

    override fun clear() {
        defaults.removeObjectForKey("auth_token")
        defaults.removeObjectForKey("merchant_id")
    }
}
