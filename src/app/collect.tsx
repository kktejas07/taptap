import { Redirect, router, useLocalSearchParams } from 'expo-router';
import { useState } from 'react';
import { Pressable, StyleSheet, Text, TextInput, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { ApiFailure, newIdempotencyKey } from '../lib/api';
import { formatMinor } from '../lib/money';
import { useSession } from '../lib/session';
import { Button, colors } from '../lib/ui';

/** Step between "Charge" and the payment: the customer's Tap Tap wallet first, then a card tap.
 *  UPI / QR is offered only after those do not work (on the payment screen, or here if card tap is not set up). */
export default function Collect() {
  const { amount, code: scanned } = useLocalSearchParams<{ amount?: string; code?: string }>();
  const { api, config } = useSession();
  const [typed, setTyped] = useState<string | null>(null);
  const [busy, setBusy] = useState<'' | 'wallet' | 'card' | 'upi'>('');
  const [error, setError] = useState('');
  const [cardOff, setCardOff] = useState(false);
  const [needsPayout, setNeedsPayout] = useState(false);
  const minor = Number(amount);
  const code = typed ?? (scanned && /^\d{6}$/.test(scanned) ? scanned : '');
  if (!config || !api || !Number.isInteger(minor) || minor <= 0) return <Redirect href="/" />;

  async function start(method: 'taptap' | 'card_tap' | 'upi_qr') {
    setBusy(method === 'taptap' ? 'wallet' : method === 'card_tap' ? 'card' : 'upi'); setError(''); setNeedsPayout(false);
    try {
      const p = await api!.createPayment(minor, method, newIdempotencyKey(), undefined, method === 'taptap' ? code : undefined);
      router.replace({ pathname: '/pay/[id]', params: { id: p.id } });
    } catch (e) {
      if (method === 'card_tap' && e instanceof ApiFailure && e.code === 'method_unavailable') setCardOff(true);
      else {
        setNeedsPayout(e instanceof ApiFailure && (e.code === 'payout_required' || e.code === 'payout_rejected'));
        setError(e instanceof ApiFailure ? (e.code === 'network' ? 'No internet connection. Check it and try again.' : e.message) : 'Something went wrong');
      }
    } finally { setBusy(''); }
  }

  return (
    <SafeAreaView style={s.wrap}>
      <View style={s.center}>
        <Text style={s.light}>Collecting</Text>
        <Text style={s.amount}>{formatMinor(minor, config.currency)}</Text>
      </View>

      <View style={s.card}>
        <Text style={s.h}>Customer has a Tap Tap wallet?</Text>
        <Text style={s.mute}>Type the 6-digit code from their phone, or scan it. They approve on their own phone.</Text>
        <TextInput accessibilityLabel="Customer's Tap Tap code" value={code} onChangeText={(v) => setTyped(v.replace(/\D/g, '').slice(0, 6))}
          keyboardType="number-pad" placeholder="6-digit code" placeholderTextColor="#8A93A8" style={s.input} />
        <Pressable accessibilityRole="button" onPress={() => router.push({ pathname: '/scan', params: { amount: String(minor) } })} style={{ alignSelf: 'center', padding: 6 }}>
          <Text style={s.link}>Scan their code</Text>
        </Pressable>
        <Button title="Pay with Tap Tap wallet" onPress={() => start('taptap')} busy={busy === 'wallet'} disabled={code.length !== 6} />
      </View>

      <View style={{ gap: 10 }}>
        {cardOff
          ? <Text style={s.warn}>
              {config.country === 'IN'
                ? 'Card tap in India needs a Razorpay POS machine (or a certified SoftPOS SDK). Use UPI / QR below.'
                : 'Card tap is not set up on this phone yet.'}
            </Text>
          : <Button title="No wallet: tap card or phone" onPress={() => start('card_tap')} busy={busy === 'card'} style={{ backgroundColor: '#fff' }} textColor={colors.ink} />}
        {config.country === 'IN' && (
          <Button
            title="Pay by UPI / QR"
            onPress={() => start('upi_qr')}
            busy={busy === 'upi'}
            kind={cardOff ? 'primary' : 'ghost'}
            onDark={!cardOff}
            style={cardOff ? { backgroundColor: '#fff' } : undefined}
            textColor={cardOff ? colors.ink : undefined}
          />
        )}
        {!!error && <Text style={s.warn}>{error}</Text>}
        {needsPayout && <Button title="Add payout details" kind="ghost" onDark onPress={() => router.push('/onboarding/bank')} />}
        <Button title="Back" kind="ghost" onDark onPress={() => router.back()} />
      </View>
    </SafeAreaView>
  );
}

const s = StyleSheet.create({
  wrap: { flex: 1, padding: 22, gap: 12, justifyContent: 'space-between', backgroundColor: colors.brand },
  center: { alignItems: 'center', gap: 4 },
  light: { color: '#fff', textAlign: 'center', fontSize: 15 },
  amount: { fontSize: 56, fontWeight: '800', color: '#fff', letterSpacing: -2 },
  card: { backgroundColor: '#fff', borderRadius: 28, padding: 20, gap: 10 },
  h: { fontSize: 20, fontWeight: '800', color: colors.ink, textAlign: 'center' },
  mute: { color: colors.mute, textAlign: 'center', fontSize: 14 },
  input: { backgroundColor: colors.bg, borderRadius: 14, height: 52, paddingHorizontal: 16, fontSize: 20, color: colors.ink, textAlign: 'center', letterSpacing: 4 },
  link: { color: colors.brand, fontWeight: '700', fontSize: 16 },
  warn: { color: '#FFD479', textAlign: 'center', fontWeight: '700' },
});
