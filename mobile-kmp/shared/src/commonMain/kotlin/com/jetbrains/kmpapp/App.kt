package com.jetbrains.kmpapp

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.navigation.NavHostController
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.rememberNavController
import androidx.navigation.toRoute
import com.jetbrains.kmpapp.screens.connect.ConnectScreen
import com.jetbrains.kmpapp.screens.home.HomeScreen
import com.jetbrains.kmpapp.screens.collect.CollectScreen
import com.jetbrains.kmpapp.screens.scan.QRScannerScreen
import com.jetbrains.kmpapp.screens.receipt.ReceiptScreen
import com.jetbrains.kmpapp.screens.settings.SettingsScreen
import com.jetbrains.kmpapp.screens.upi.UpiPaymentScreen
import kotlinx.serialization.Serializable

@Serializable
object ConnectDestination

@Serializable
data class HomeDestination(val merchantName: String)

@Serializable
data class CollectDestination(val amount: String, val code: String? = null)

@Serializable
data class ScanDestination(val amount: String)

@Serializable
data class ReceiptDestination(val paymentId: String)

@Serializable
data class UpiDestination(val paymentId: String)

@Serializable
object SettingsDestination

@Composable
fun App() {
    MaterialTheme(
        colorScheme = if (isSystemInDarkTheme()) darkColorScheme() else lightColorScheme()
    ) {
        Surface {
            val navController: NavHostController = rememberNavController()
            NavHost(navController = navController, startDestination = ConnectDestination) {
                composable<ConnectDestination> {
                    ConnectScreen(onConnected = { merchantName ->
                        navController.navigate(HomeDestination(merchantName)) {
                            popUpTo<ConnectDestination> { inclusive = true }
                        }
                    })
                }
                composable<HomeDestination> { backStackEntry ->
                    val dest = backStackEntry.toRoute<HomeDestination>()
                    HomeScreen(
                        merchantName = dest.merchantName,
                        onScanCode = { amount -> navController.navigate(ScanDestination(amount)) },
                        onTypeCode = { amount -> navController.navigate(CollectDestination(amount = amount, code = null)) },
                        onSettings = { navController.navigate(SettingsDestination) }
                    )
                }
                composable<ScanDestination> { backStackEntry ->
                    val dest = backStackEntry.toRoute<ScanDestination>()
                    QRScannerScreen(
                        onScanned = { code ->
                            navController.navigate(CollectDestination(amount = dest.amount, code = code)) {
                                popUpTo<ScanDestination> { inclusive = true }
                            }
                        },
                        onCancel = { navController.popBackStack() }
                    )
                }
                composable<CollectDestination> { backStackEntry ->
                    val dest = backStackEntry.toRoute<CollectDestination>()
                    CollectScreen(
                        amount = dest.amount,
                        initialCode = dest.code,
                        onSuccess = { paymentId ->
                            navController.navigate(ReceiptDestination(paymentId)) {
                                popUpTo<HomeDestination> { inclusive = false }
                            }
                        },
                        onUpiSuccess = { paymentId ->
                            navController.navigate(UpiDestination(paymentId)) {
                                popUpTo<HomeDestination> { inclusive = false }
                            }
                        },
                        onCancel = { navController.popBackStack() }
                    )
                }
                composable<UpiDestination> { backStackEntry ->
                    val dest = backStackEntry.toRoute<UpiDestination>()
                    UpiPaymentScreen(
                        paymentId = dest.paymentId,
                        onSuccess = { paymentId ->
                            navController.navigate(ReceiptDestination(paymentId)) {
                                popUpTo<UpiDestination> { inclusive = true }
                            }
                        },
                        onCancel = { navController.popBackStack() }
                    )
                }
                composable<ReceiptDestination> { backStackEntry ->
                    val dest = backStackEntry.toRoute<ReceiptDestination>()
                    ReceiptScreen(
                        paymentId = dest.paymentId,
                        onDone = {
                            navController.popBackStack<HomeDestination>(inclusive = false)
                        }
                    )
                }
                composable<SettingsDestination> {
                    SettingsScreen(
                        onSignedOut = {
                            navController.navigate(ConnectDestination) {
                                popUpTo(0) { inclusive = true }
                            }
                        },
                        onBack = { navController.popBackStack() }
                    )
                }
            }
        }
    }
}
