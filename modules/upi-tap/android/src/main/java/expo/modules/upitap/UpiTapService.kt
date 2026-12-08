package expo.modules.upitap

import android.nfc.cardemulation.HostApduService
import android.os.Bundle

/**
 * Makes the phone answer like a read-only NFC Forum Type 4 Tag that holds one link.
 * A customer's phone that taps this phone reads the UPI payment link, the same link the QR shows.
 * No money moves here: the customer still pays in their own UPI app.
 */
class UpiTapService : HostApduService() {
  private var selected: ByteArray? = null

  override fun processCommandApdu(apdu: ByteArray?, extras: Bundle?): ByteArray {
    val ndef = UpiTapState.ndefFile ?: return NOT_FOUND
    if (apdu == null || apdu.size < 4) return WRONG_LENGTH
    val ins = apdu[1].toInt() and 0xFF
    val p1 = apdu[2].toInt() and 0xFF
    val p2 = apdu[3].toInt() and 0xFF

    if (ins == 0xA4) { // SELECT
      if (apdu.size < 5) return WRONG_LENGTH
      val lc = apdu[4].toInt() and 0xFF
      if (apdu.size < 5 + lc) return WRONG_LENGTH
      val data = apdu.copyOfRange(5, 5 + lc)
      if (p1 == 0x04) {
        if (!data.contentEquals(TAG_APP)) return NOT_FOUND
        selected = null
        return OK
      }
      selected = when {
        data.contentEquals(CC_ID) -> capabilityContainer(ndef.size)
        data.contentEquals(NDEF_ID) -> ndef
        else -> return NOT_FOUND
      }
      return OK
    }

    if (ins == 0xB0) { // READ BINARY
      val file = selected ?: return NOT_FOUND
      val offset = (p1 shl 8) or p2
      if (offset > file.size) return WRONG_OFFSET
      var le = if (apdu.size > 4) apdu[4].toInt() and 0xFF else 0
      if (le == 0) le = 256
      val end = minOf(file.size, offset + le)
      return file.copyOfRange(offset, end) + OK
    }

    return NOT_SUPPORTED // includes UPDATE BINARY: the tag is read-only
  }

  override fun onDeactivated(reason: Int) {
    selected = null
  }

  private fun capabilityContainer(ndefSize: Int): ByteArray = byteArrayOf(
    0x00, 0x0F,             // length of this container
    0x20,                   // mapping version 2.0
    0x00, 0x3B,             // largest read: 59 bytes
    0x00, 0x34,             // largest write (unused)
    0x04, 0x06,             // NDEF file control block
    0xE1.toByte(), 0x04,    // NDEF file id
    (ndefSize ushr 8).toByte(), ndefSize.toByte(),
    0x00,                   // anyone may read
    0xFF.toByte()           // nobody may write
  )

  private companion object {
    val TAG_APP = byteArrayOf(0xD2.toByte(), 0x76, 0x00, 0x00, 0x85.toByte(), 0x01, 0x01)
    val CC_ID = byteArrayOf(0xE1.toByte(), 0x03)
    val NDEF_ID = byteArrayOf(0xE1.toByte(), 0x04)
    val OK = byteArrayOf(0x90.toByte(), 0x00)
    val NOT_FOUND = byteArrayOf(0x6A, 0x82.toByte())
    val WRONG_LENGTH = byteArrayOf(0x67, 0x00)
    val WRONG_OFFSET = byteArrayOf(0x6B, 0x00)
    val NOT_SUPPORTED = byteArrayOf(0x6D, 0x00)
  }
}
