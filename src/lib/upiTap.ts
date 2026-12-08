import { requireOptionalNativeModule } from 'expo';
import { useEffect, useState } from 'react';
import { Platform } from 'react-native';

type UpiTapModule = { isSupported(): boolean; start(uri: string): void; stop(): void };

// Only exists in an Android build of the app (not on the web, iPhone or Expo Go).
const native = Platform.OS === 'android' ? requireOptionalNativeModule<UpiTapModule>('UpiTap') : null;

/**
 * EXPERIMENT. While `uri` is a UPI payment link, this phone answers NFC taps with that link,
 * so a customer can tap their Android phone on it and skip scanning the QR.
 * UPI apps are only certified to read bank-issued tags, so they may ignore it. The QR stays on screen.
 * Returns true when the phone is offering the link.
 */
export function useUpiTap(uri: string | null | undefined): boolean {
  const [supported] = useState(() => { try { return !!native?.isSupported(); } catch { return false; } });
  const link = supported && uri && uri.toLowerCase().startsWith('upi://') ? uri : null;
  useEffect(() => {
    if (!link || !native) return;
    try { native.start(link); } catch { return; }
    return () => { try { native.stop(); } catch { /* nothing to stop */ } };
  }, [link]);
  return !!link;
}
