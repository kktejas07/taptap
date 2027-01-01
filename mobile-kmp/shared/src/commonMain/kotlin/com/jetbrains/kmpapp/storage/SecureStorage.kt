package com.jetbrains.kmpapp.storage

interface SecureStorage {
    fun saveToken(token: String)
    fun getToken(): String?
    fun saveMerchantId(merchantId: String)
    fun getMerchantId(): String?
    fun clear()
}
