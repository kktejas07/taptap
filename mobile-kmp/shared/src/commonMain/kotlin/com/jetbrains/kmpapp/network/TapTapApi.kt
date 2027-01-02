package com.jetbrains.kmpapp.network

import io.ktor.client.HttpClient
import io.ktor.client.call.body
import io.ktor.client.statement.bodyAsText
import io.ktor.client.request.get
import io.ktor.client.request.header
import io.ktor.client.request.post
import io.ktor.client.request.setBody
import io.ktor.http.ContentType
import io.ktor.http.contentType
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive

class ApiException(val status: Int, val code: String, message: String) : Exception(message)

private val errorJson = Json { ignoreUnknownKeys = true }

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
data class NextAction(
    val type: String? = null,
    val intent_url: String? = null,
    val qr_data: String? = null,
    val image_url: String? = null,
    val sdk: String? = null,
    val simulated: Boolean? = null
)

@Serializable
data class Payment(
    val id: String,
    val merchant_id: String,
    val amount_minor: Int,
    val currency: String,
    val method: String,
    val state: String,
    val provider: String,
    val client_token: String? = null,
    val next_action: NextAction? = null,
    val reference: String? = null,
    val failure_reason: String? = null
)

@Serializable
data class SimulateRequest(val outcome: String)

@Serializable
data class SimulateResponse(val outcome: String, val payment: Payment)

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
        val response = client.get("$baseUrl/v1/payments/$id") {
            header("Authorization", "Bearer $token")
        }
        if (!response.status.value.let { it in 200..299 }) throw apiError(response.status.value, response.bodyAsText())
        return response.body()
    }

    suspend fun createPayment(token: String, request: PaymentRequest, idempotencyKey: String): Payment {
        val response = client.post("$baseUrl/v1/payments") {
            header("Authorization", "Bearer $token")
            header("Idempotency-Key", idempotencyKey)
            contentType(ContentType.Application.Json)
            setBody(request)
        }
        if (!response.status.value.let { it in 200..299 }) throw apiError(response.status.value, response.bodyAsText())
        return response.body()
    }

    suspend fun simulatePayment(token: String, paymentId: String, outcome: String = "captured"): Payment {
        val response = client.post("$baseUrl/v1/dev/payments/$paymentId/simulate") {
            header("Authorization", "Bearer $token")
            contentType(ContentType.Application.Json)
            setBody(SimulateRequest(outcome))
        }
        if (!response.status.value.let { it in 200..299 }) throw apiError(response.status.value, response.bodyAsText())
        return response.body<SimulateResponse>().payment
    }

    suspend fun getMerchant(merchantId: String, deviceToken: String): Merchant {
        val response = client.get("$baseUrl/v1/merchants/$merchantId") {
            header("Authorization", "Bearer $deviceToken")
        }
        if (!response.status.value.let { it in 200..299 }) throw apiError(response.status.value, response.bodyAsText())
        return response.body()
    }

    private fun apiError(status: Int, body: String): ApiException {
        val message = try {
            val error = errorJson.parseToJsonElement(body).jsonObject["error"]?.jsonObject
            error?.get("message")?.jsonPrimitive?.content
                ?: error?.get("code")?.jsonPrimitive?.content
                ?: "Request failed ($status)"
        } catch (e: Exception) {
            "Request failed ($status)"
        }
        val code = try {
            errorJson.parseToJsonElement(body).jsonObject["error"]?.jsonObject?.get("code")?.jsonPrimitive?.content ?: "error"
        } catch (e: Exception) {
            "error"
        }
        return ApiException(status, code, message)
    }
}
