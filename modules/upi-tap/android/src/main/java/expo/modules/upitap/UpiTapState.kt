package expo.modules.upitap

/** The payment link the phone is currently offering over NFC. Only held in memory. */
object UpiTapState {
  /** NDEF file of a Type 4 Tag: 2-byte length followed by one URI record. Null when nothing is offered. */
  @Volatile
  var ndefFile: ByteArray? = null
    private set

  fun offer(uri: String) {
    val payload = byteArrayOf(0x00) + uri.toByteArray(Charsets.UTF_8) // 0x00 = no URI prefix shortening
    val record = if (payload.size <= 255) {
      byteArrayOf(0xD1.toByte(), 0x01, payload.size.toByte(), 0x55) + payload
    } else {
      byteArrayOf(
        0xC1.toByte(), 0x01,
        (payload.size ushr 24).toByte(), (payload.size ushr 16).toByte(), (payload.size ushr 8).toByte(), payload.size.toByte(),
        0x55
      ) + payload
    }
    ndefFile = byteArrayOf((record.size ushr 8).toByte(), record.size.toByte()) + record
  }

  fun clear() {
    ndefFile = null
  }
}
