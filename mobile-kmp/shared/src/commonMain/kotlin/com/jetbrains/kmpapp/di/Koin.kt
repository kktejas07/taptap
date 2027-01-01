package com.jetbrains.kmpapp.di
import com.jetbrains.kmpapp.screens.connect.ConnectViewModel
import com.jetbrains.kmpapp.screens.collect.CollectViewModel
import com.jetbrains.kmpapp.screens.receipt.ReceiptViewModel
import com.jetbrains.kmpapp.screens.settings.SettingsViewModel
import com.jetbrains.kmpapp.screens.upi.UpiPaymentViewModel
import org.koin.core.module.dsl.factoryOf
import com.jetbrains.kmpapp.network.TapTapApi

import io.ktor.client.HttpClient
import io.ktor.client.plugins.contentnegotiation.ContentNegotiation
import io.ktor.http.ContentType
import io.ktor.serialization.kotlinx.json.json
import kotlinx.serialization.json.Json
import org.koin.core.context.startKoin
import org.koin.dsl.module
import org.koin.core.KoinApplication

val dataModule = module {
    single { TapTapApi(get(), "https://taptap-api.studentalumni.ai") }
    single {
        val json = Json { ignoreUnknownKeys = true }
        HttpClient {
            install(ContentNegotiation) {
                json(json, contentType = ContentType.Application.Json)
            }
        }
    }
}

val viewModelModule = module {
    factoryOf(::ConnectViewModel)
    factoryOf(::CollectViewModel)
    factoryOf(::ReceiptViewModel)
    factoryOf(::SettingsViewModel)
    factoryOf(::UpiPaymentViewModel)
}

fun initKoin(appDeclaration: KoinApplication.() -> Unit = {}) {
    startKoin {
        appDeclaration()
        modules(
            platformModule(),
            dataModule,
            viewModelModule,
        )
    }
}
