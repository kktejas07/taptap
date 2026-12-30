import { router, useLocalSearchParams } from 'expo-router';
import { useEffect, useState } from 'react';
import { ScrollView, Text, View } from 'react-native';
import { refundPending, refundable, type Payment } from '../../lib/api';
import { isUnclear, useAttempts } from '../../lib/attempt';
import { formatMinor, toMinor } from '../../lib/money';
import { useSession } from '../../lib/session';
import { Button, Field, KV, form } from '../../lib/ui';

export default function Refund() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const { api } = useSession();
  const attempt = useAttempts();
  const [p, setP] = useState<Payment | null>(null);
  const [hasPin, setHasPin] = useState(false);
  const [amount, setAmount] = useState('');
  const [reason, setReason] = useState('');
  const [pin, setPin] = useState('');
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  const [done, setDone] = useState('');

  useEffect(() => {
    let live = true;
    Promise.all([api!.getPayment(id), api!.me()]).then(([pay, me]) => {
      if (!live) return;
      setP(pay); setHasPin(!!me.user?.has_pin);
      setAmount((refundable(pay) / 100).toFixed(2));
    }).catch((e: any) => { if (live) setErr(e.message); });
    return () => { live = false; };
  }, [api, id]);

  if (!p) return <View style={form.wrap}><Text style={err ? form.err : form.mute}>{err || 'Loading…'}</Text></View>;
  const left = refundable(p);
  const minor = toMinor(amount, p.currency);
  const valid = !!minor && minor <= left && (!hasPin || pin.length >= 4);

  async function refund() {
    if (!minor) return;
    setBusy(true); setErr('');
    try {
      const r = await attempt(`refund:${minor}`, (key) => api!.refund(id, minor, key, reason.trim() || undefined, pin || undefined));
      if (!r) return;
      if (r.state === 'failed') { setErr('The refund did not go through. No money was sent back.'); return; }
      setDone(r.state === 'succeeded' ? `Refunded ${formatMinor(minor, p!.currency)}.` : `Refund of ${formatMinor(minor, p!.currency)} started. The provider will confirm it.`);
    } catch (e: any) {
      setErr(isUnclear(e) ? 'No answer from the server, so the refund may already have gone through. Press Refund again with the same amount: it will not be sent twice.' : e.message ?? 'Could not refund');
    } finally { setBusy(false); }
  }

  if (done) {
    return (
      <View style={[form.wrap, { justifyContent: 'center' }]}>
        <Text style={[form.h1, { textAlign: 'center' }]}>{done}</Text>
        <Text style={[form.mute, { textAlign: 'center' }]}>It goes back the way the customer paid and can take 5 to 7 working days.</Text>
        <Button title="Back to payment" onPress={() => router.replace({ pathname: '/pay/[id]', params: { id } })} />
      </View>
    );
  }
  return (
    <ScrollView contentContainerStyle={form.wrap} keyboardShouldPersistTaps="handled">
      <View style={form.card}>
        <KV label="Original payment" value={formatMinor(p.amount_minor, p.currency)} />
        <KV label="Already refunded" value={formatMinor(p.refunded_minor, p.currency)} />
        {refundPending(p) > 0 && <KV label="Refund on its way" value={formatMinor(refundPending(p), p.currency)} />}
        <KV label="Can refund up to" value={formatMinor(left, p.currency)} last />
      </View>
      <Field label={`Amount to refund (${p.currency})`} value={amount} onChangeText={setAmount} keyboardType="decimal-pad" />
      <Field label="Reason (optional)" value={reason} onChangeText={setReason} placeholder="For your own records" />
      {hasPin && <Field label="Owner PIN" value={pin} onChangeText={(t) => setPin(t.replace(/\D/g, '').slice(0, 6))} keyboardType="number-pad" secureTextEntry />}
      {!!minor && minor > left && <Text style={form.err}>That is more than can be refunded.</Text>}
      {!!err && <Text style={form.err}>{err}</Text>}
      <Button title={minor ? `Refund ${formatMinor(minor, p.currency)}` : 'Enter an amount'} onPress={refund} busy={busy} disabled={!valid} style={{ backgroundColor: '#D81F2A' }} />
      <Button title="Keep the payment" kind="ghost" onPress={() => router.back()} />
    </ScrollView>
  );
}
