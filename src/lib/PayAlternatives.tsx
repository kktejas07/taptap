import { useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';
import { ApiFailure } from './api';
import { useAttempts } from './attempt';
import { useSession } from './session';
import { Button, colors } from './ui';

/**
 * What to offer when the current way of paying did not work, in order: card tap, then UPI / QR (India only).
 * `from` is what was tried already. `cancelId` is the bill tried so far: it is closed first, and
 * nothing new is charged if money has reached it, so the same sale is not paid twice.
 */
export function PayAlternatives({ amountMinor, from, showQr, cancelId, onCreated, onDark = true }: {
  amountMinor: number; from: 'taptap' | 'card_tap'; showQr: boolean; cancelId?: string; onCreated: (paymentId: string) => void; onDark?: boolean;
}) {
  const { api, config } = useSession();
  const attempt = useAttempts();
  const [busy, setBusy] = useState<'' | 'card_tap' | 'upi_qr'>('');
  const [cardOff, setCardOff] = useState(false);
  const [error, setError] = useState('');

  async function start(method: 'card_tap' | 'upi_qr') {
    if (!api || busy) return;
    setBusy(method); setError('');
    try {
      const p = await attempt(`${method}:${amountMinor}`, async (key) => {
        if (cancelId) await api.closeBill(cancelId);
        return api.createPayment(amountMinor, method, key);
      });
      if (p) onCreated(p.id);
    } catch (e) {
      if (method === 'card_tap' && e instanceof ApiFailure && e.code === 'method_unavailable') setCardOff(true);
      else setError(e instanceof ApiFailure ? e.message : 'Something went wrong');
    } finally { setBusy(''); }
  }

  const err = [s.err, !onDark && { color: colors.bad }];
  const upi = config?.country === 'IN' && (showQr || cardOff);
  return (
    <View style={s.wrap}>
      {from === 'taptap' && !cardOff && <Button title="Tap card or phone instead" kind="ghost" onDark={onDark} onPress={() => start('card_tap')} busy={busy === 'card_tap'} disabled={!!busy} />}
      {cardOff && <Text style={err}>Card tap is not set up on this phone yet. Use UPI / QR.</Text>}
      {upi && <Button title="Pay by UPI / QR instead" kind="ghost" onDark={onDark} onPress={() => start('upi_qr')} busy={busy === 'upi_qr'} disabled={!!busy} />}
      {!!error && <Text style={err}>{error}</Text>}
    </View>
  );
}

const s = StyleSheet.create({
  wrap: { gap: 10 },
  err: { color: '#FFD479', textAlign: 'center', fontWeight: '700' },
});
