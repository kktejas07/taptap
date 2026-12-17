import { useState } from 'react';
import { StyleSheet, Text, TextInput, View } from 'react-native';
import { ApiFailure, newIdempotencyKey } from './api';
import { useSession } from './session';
import { Button, colors } from './ui';

/**
 * Other ways to take the same bill when a card tap is not possible or did not work:
 * the customer's Tap Tap wallet first, then UPI / QR (India only, and only once `showQr` is true).
 */
export function PayAlternatives({ amountMinor, showQr, onCreated }: {
  amountMinor: number; showQr: boolean; onCreated: (paymentId: string) => void;
}) {
  const { api, config } = useSession();
  const [wallet, setWallet] = useState(false);
  const [code, setCode] = useState('');
  const [busy, setBusy] = useState<'' | 'wallet' | 'upi'>('');
  const [error, setError] = useState('');

  async function start(method: 'taptap' | 'upi_qr') {
    if (!api) return;
    setBusy(method === 'taptap' ? 'wallet' : 'upi'); setError('');
    try {
      const p = await api.createPayment(amountMinor, method, newIdempotencyKey(), undefined, method === 'taptap' ? code : undefined);
      onCreated(p.id);
    } catch (e) { setError(e instanceof ApiFailure ? e.message : 'Something went wrong'); } finally { setBusy(''); }
  }

  return (
    <View style={s.wrap}>
      {wallet ? (
        <View style={s.box}>
          <Text style={s.hint}>Ask the customer for the 6-digit code in their Tap Tap wallet.</Text>
          <TextInput accessibilityLabel="Customer's Tap Tap code" value={code} onChangeText={(v) => setCode(v.replace(/\D/g, '').slice(0, 6))}
            keyboardType="number-pad" placeholder="6-digit code" placeholderTextColor="#8A93A8" style={s.input} />
          <Button title="Pay with Tap Tap wallet" onPress={() => start('taptap')} busy={busy === 'wallet'} disabled={code.length !== 6}
            style={{ backgroundColor: '#fff' }} textColor={colors.ink} />
        </View>
      ) : (
        <Button title="Customer has a Tap Tap wallet" kind="ghost" onDark onPress={() => setWallet(true)} />
      )}
      {showQr && config?.country === 'IN' && <Button title="Pay by UPI / QR instead" kind="ghost" onDark onPress={() => start('upi_qr')} busy={busy === 'upi'} />}
      {!!error && <Text style={s.err}>{error}</Text>}
    </View>
  );
}

const s = StyleSheet.create({
  wrap: { gap: 10 },
  box: { gap: 10, backgroundColor: 'rgba(255,255,255,0.12)', borderRadius: 20, padding: 14 },
  hint: { color: '#fff', textAlign: 'center', fontSize: 14 },
  input: { backgroundColor: '#fff', borderRadius: 14, height: 50, paddingHorizontal: 16, fontSize: 18, color: colors.ink, textAlign: 'center', letterSpacing: 4 },
  err: { color: '#FFD479', textAlign: 'center', fontWeight: '700' },
});
