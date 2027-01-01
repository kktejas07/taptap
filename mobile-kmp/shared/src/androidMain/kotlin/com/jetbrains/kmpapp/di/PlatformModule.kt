package com.jetbrains.kmpapp.di

import com.jetbrains.kmpapp.storage.AndroidSecureStorage
import com.jetbrains.kmpapp.storage.SecureStorage
import org.koin.core.module.Module
import org.koin.dsl.module

actual fun platformModule(): Module = module {
    single<SecureStorage> { AndroidSecureStorage(get()) }
}
