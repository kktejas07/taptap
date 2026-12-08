package expo.modules.upitap

import android.content.pm.PackageManager
import android.nfc.NfcAdapter
import expo.modules.kotlin.modules.Module
import expo.modules.kotlin.modules.ModuleDefinition

class UpiTapModule : Module() {
  override fun definition() = ModuleDefinition {
    Name("UpiTap")

    // True when this phone has NFC switched on and can answer taps.
    Function("isSupported") {
      val context = appContext.reactContext
      if (context == null) {
        false
      } else {
        val adapter = NfcAdapter.getDefaultAdapter(context)
        adapter != null && adapter.isEnabled &&
          context.packageManager.hasSystemFeature(PackageManager.FEATURE_NFC_HOST_CARD_EMULATION)
      }
    }

    Function("start") { uri: String ->
      UpiTapState.offer(uri)
    }

    Function("stop") {
      UpiTapState.clear()
    }

    OnDestroy {
      UpiTapState.clear()
    }
  }
}
