package com.jetbrains.kmpapp.screens.scan

import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.interop.UIKitView
import androidx.compose.ui.unit.dp
import kotlinx.cinterop.CValue
import kotlinx.cinterop.ExperimentalForeignApi
import platform.AVFoundation.*
import platform.CoreGraphics.CGRect
import platform.Foundation.NSError
import platform.UIKit.UIView
import platform.darwin.NSObject
import platform.darwin.dispatch_get_main_queue

@OptIn(ExperimentalForeignApi::class)
@Composable
actual fun QRScannerScreen(
    onScanned: (String) -> Unit,
    onCancel: () -> Unit
) {
    var hasPermission by remember { mutableStateOf(false) }

    LaunchedEffect(Unit) {
        val status = AVCaptureDevice.authorizationStatusForMediaType(AVMediaTypeVideo)
        if (status == AVAuthorizationStatusAuthorized) {
            hasPermission = true
        } else if (status == AVAuthorizationStatusNotDetermined) {
            AVCaptureDevice.requestAccessForMediaType(AVMediaTypeVideo) { granted ->
                hasPermission = granted
            }
        }
    }

    if (hasPermission) {
        Box(modifier = Modifier.fillMaxSize()) {
            var session by remember { mutableStateOf<AVCaptureSession?>(null) }
            
            UIKitView(
                factory = {
                    val cameraContainer = UIView()
                    val captureSession = AVCaptureSession()
                    
                    val videoCaptureDevice = AVCaptureDevice.defaultDeviceWithMediaType(AVMediaTypeVideo)
                    
                    val videoInput = try {
                        AVCaptureDeviceInput(device = videoCaptureDevice!!, error = null)
                    } catch (e: Exception) {
                        null
                    }

                    if (videoInput != null && captureSession.canAddInput(videoInput)) {
                        captureSession.addInput(videoInput)
                    }

                    val metadataOutput = AVCaptureMetadataOutput()

                    if (captureSession.canAddOutput(metadataOutput)) {
                        captureSession.addOutput(metadataOutput)
                        
                        val delegate = object : NSObject(), AVCaptureMetadataOutputObjectsDelegateProtocol {
                            override fun captureOutput(
                                output: platform.AVFoundation.AVCaptureOutput,
                                didOutputMetadataObjects: List<*>,
                                fromConnection: platform.AVFoundation.AVCaptureConnection
                            ) {
                                for (metadataObject in didOutputMetadataObjects) {
                                    val readableObject = metadataObject as? AVMetadataMachineReadableCodeObject
                                    val stringValue = readableObject?.stringValue
                                    if (stringValue != null) {
                                        val code = extractTapTapCode(stringValue)
                                        if (code != null) {
                                            captureSession.stopRunning()
                                            onScanned(code)
                                            break
                                        }
                                    }
                                }
                            }
                        }
                        
                        metadataOutput.setMetadataObjectsDelegate(delegate, queue = dispatch_get_main_queue())
                        metadataOutput.metadataObjectTypes = listOf(AVMetadataObjectTypeQRCode)
                    }

                    val previewLayer = AVCaptureVideoPreviewLayer(session = captureSession)
                    previewLayer.videoGravity = AVLayerVideoGravityResizeAspectFill
                    cameraContainer.layer.addSublayer(previewLayer)
                    
                    captureSession.startRunning()
                    session = captureSession
                    
                    cameraContainer
                },
                modifier = Modifier.fillMaxSize(),
                update = { view ->
                    val layer = view.layer.sublayers?.firstOrNull() as? AVCaptureVideoPreviewLayer
                    layer?.frame = view.bounds
                }
            )
            
            DisposableEffect(Unit) {
                onDispose {
                    session?.stopRunning()
                }
            }

            Button(
                onClick = onCancel,
                modifier = Modifier
                    .align(Alignment.BottomCenter)
                    .padding(32.dp)
            ) {
                Text("Cancel")
            }
        }
    } else {
        Column(
            modifier = Modifier.fillMaxSize().padding(16.dp),
            horizontalAlignment = Alignment.CenterHorizontally,
            verticalArrangement = Arrangement.Center
        ) {
            Text("Camera permission is required to scan QR codes on iOS.")
            Spacer(modifier = Modifier.height(16.dp))
            TextButton(onClick = onCancel) {
                Text("Cancel")
            }
        }
    }
}

private fun extractTapTapCode(raw: String): String? {
    val direct = Regex("^(?:taptap:)?(\\d{6})$").find(raw)
    val link = Regex("/pay/(\\d{6})(?:[?#].*)?$").find(raw)
    return direct?.groupValues?.getOrNull(1) ?: link?.groupValues?.getOrNull(1)
}
