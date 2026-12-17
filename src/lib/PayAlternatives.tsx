import { useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';
import { ApiFailure, newIdempotencyKey } from './api';
import { useSession } from './session';
import { Button } from './ui';

/**
 * What to offer when the current way of paying did not work, in order: card tap, then UPI / QR (India only).
 * `from` is what was tried already. `cancelId` is the bill still waiting on the customer: it is cancelled
 * first, so the same bill can never be paid twice.
 */
export function PayAlternatives({ amountMinor, from, showQr, cancelId, onCreated }: {
  amountMinor: number; from: 'taptap' | 'card_tap'; showQr: boolean; cancelId?: string; onCreated: (paymentId: string) => void;
}) {
  const { api, config } = useSession();
  const [busy, setBusy] = useState<'' | 'card_tap' | 'upi_qr'>('');
  const [cardOff, setCardOff] = useState(false);
  const [error, setError] = useState('');

  async function start(method: 'card_tap' | 'upi_qr') {
    if (!api) return;
    setBusy(method); setError('');
    try {
      if (cancelId) await api.cancelPayment(cancelId);
      const p = await api.createPayment(amountMinor, method, newIdempotencyKey());
      onCreated(p.id);
    } catch (e) {
      if (method === 'card_tap' && e instanceof ApiFailure && e.code === 'method_unavailable') setCardOff(true);
      else setError(e instanceof ApiFailure ? e.message : 'Something went wrong');
    } finally { setBusy(''); }
  }

  const upi = config?.country === 'IN' && (showQr || cardOff);
  return (
    <View style={s.wrap}>
      {from === 'taptap' && !cardOff && <Button title="Tap card or phone instead" kind="ghost" onDark onPress={() => start('card_tap')} busy={busy === 'card_tap'} />}
      {cardOff && <Text style={s.err}>Card tap is not set up on this phone yet. Use UPI / QR.</Text>}
      {upi && <Button title="Pay by UPI / QR instead" kind="ghost" onDark onPress={() => start('upi_qr')} busy={busy === 'upi_qr'} />}
      {!!error && <Text style={s.err}>{error}</Text>}
    </View>
  );
}

const s = StyleSheet.create({
  wrap: { gap: 10 },
  err: { color: '#FFD479', textAlign: 'center', fontWeight: '700' },
});
