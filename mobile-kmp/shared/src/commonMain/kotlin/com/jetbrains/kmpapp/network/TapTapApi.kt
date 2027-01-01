package com.jetbrains.kmpapp.network

import io.ktor.client.HttpClient
import io.ktor.client.call.body
import io.ktor.client.request.get
import io.ktor.client.request.header
import io.ktor.client.request.post
import io.ktor.client.request.setBody
import io.ktor.http.ContentType
import io.ktor.http.contentType
import kotlinx.serialization.Serializable

@Serializable
data class PaymentRequest(
    val merchant_id: String,
    val amount_minor: Int,
    val currency: String,
    val method: String,
    val reference: String? = null,
    val pay_code: String? = null
)

@Serializable
data class Payment(
    val id: String,
    val merchant_id: String,
    val amount_minor: Int,
    val currency: String,
    val method: String,
    val state: String,
    val provider: String
)

@Serializable
data class Merchant(
    val id: String,
    val name: String,
    val country: String,
)

class TapTapApi(
    private val client: HttpClient,
    private val baseUrl: String,
) {
    suspend fun getPayment(token: String, id: String): Payment {
        return client.get("$baseUrl/v1/payments/$id") {
            header("Authorization", "Bearer $token")
        }.body()
    }

    suspend fun createPayment(token: String, request: PaymentRequest): Payment {
        return client.post("$baseUrl/v1/payments") {
            header("Authorization", "Bearer $token")
            contentType(ContentType.Application.Json)
            setBody(request)
        }.body()
    }

    suspend fun getMerchant(merchantId: String, deviceToken: String): Merchant {
        return client.get("$baseUrl/v1/merchants/$merchantId") {
            header("Authorization", "Bearer $deviceToken")
        }.body()
    }
}
