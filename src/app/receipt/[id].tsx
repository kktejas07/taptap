import { useLocalSearchParams } from 'expo-router';
import { useEffect, useState } from 'react';
import { Linking, Platform, ScrollView, Share, StyleSheet, Text, TextInput, View } from 'react-native';
import type { Receipt } from '../../lib/api';
import { formatMinor } from '../../lib/money';
import { useI18n } from '../../lib/i18n';
import { useSession } from '../../lib/session';
import { Button, colors } from '../../lib/ui';

/** Emails the receipt from the Tap Tap server (the address is used once and not stored), or shares the
 *  receipt link from the merchant's own phone by SMS or the share sheet. */
export default function ReceiptScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const { api } = useSession();
  const { t } = useI18n();
  const [gst, setGst] = useState(false);
  const [r, setR] = useState<Receipt | null>(null);
  const [to, setTo] = useState('');
  const [err, setErr] = useState('');
  const [busy, setBusy] = useState(false);
  const [sent, setSent] = useState('');

  useEffect(() => { api!.merchant().then((m) => setGst(m.gst_rate_bps !== null)).catch(() => {}); }, [api]);
  useEffect(() => { api!.receipt(id).then(setR).catch((e) => setErr(e.message)); }, [api, id]);
  if (err && !r) return <View style={s.wrap}><Text style={s.err}>{err}</Text></View>;
  if (!r) return <View style={s.wrap}><Text style={s.mute}>Loading…</Text></View>;

  const amount = formatMinor(r.amount_minor, r.currency);
  const text = `Receipt from ${r.merchant_name}: ${amount} paid. ${r.url}`;
  const digits = to.replace(/[^\d]/g, '');
  const isEmail = /^\S+@\S+\.\S+$/.test(to.trim());
  const sendEmail = async () => {
    setBusy(true); setErr(''); setSent('');
    try {
      await api!.emailReceipt(id, to.trim());
      setSent(`Receipt emailed to ${to.trim()}`);
      setTo('');
    } catch (e: any) { setErr(e.message ?? 'Could not send the email'); } finally { setBusy(false); }
  };
  const open = async (url: string) => {
    setErr('');
    try { await Linking.openURL(url); } catch { setErr('Could not open that app on this phone.'); }
  };

  return (
    <ScrollView contentContainerStyle={s.wrap} keyboardShouldPersistTaps="handled">
      <View style={s.card}>
        <Text style={s.shop}>{r.merchant_name}</Text>
        <Text style={s.amount}>{amount}</Text>
        <Text style={s.mute}>{r.method === 'card_tap' ? 'Card tap' : 'UPI'} · {new Date(r.paid_at).toLocaleString()}</Text>
        <Text style={s.mute}>Receipt no. {r.receipt_no}</Text>
      </View>
      <Text style={s.label}>Customer&apos;s email or mobile number</Text>
      <TextInput style={s.input} value={to} onChangeText={setTo} autoCapitalize="none" autoCorrect={false}
        keyboardType="email-address" placeholder="name@example.com or +91 98765 43210" placeholderTextColor="#8A93A8" />
      <Text style={s.mute}>Ask the customer first. The email address is used once and not saved.</Text>
      {!!sent && <Text style={s.ok}>{sent}</Text>}
      {!!err && <Text style={s.err}>{err}</Text>}
      <Button title="Email receipt" disabled={!isEmail} busy={busy} onPress={sendEmail} />
      <Button title="Send by SMS" kind="ghost" disabled={digits.length < 8}
        onPress={() => open(`sms:${to.trim()}${Platform.OS === 'ios' ? '&' : '?'}body=${encodeURIComponent(text)}`)} />
      <Button title="Open receipt to print or save as PDF" kind="ghost" onPress={() => open(r.url)} />
      {gst && <Button title={t('gstInvoice')} kind="ghost" onPress={() => open(r.url.replace(/\/?$/, '') + '/invoice')} />}
      <Button title="Share another way" kind="ghost" onPress={() => Share.share({ message: text }).catch(() => {})} />
    </ScrollView>
  );
}

const s = StyleSheet.create({
  wrap: { padding: 20, gap: 12 },
  card: { backgroundColor: colors.card, borderRadius: 22, padding: 22, alignItems: 'center', gap: 4, borderWidth: 1, borderColor: colors.line },
  shop: { fontSize: 20, fontWeight: '800', color: colors.ink },
  amount: { fontSize: 42, fontWeight: '800', color: colors.ink, letterSpacing: -1 },
  label: { fontWeight: '700', color: colors.ink, marginTop: 6 },
  input: { backgroundColor: '#fff', borderWidth: 1, borderColor: '#C5CBDC', borderRadius: 14, padding: 14, fontSize: 16, color: colors.ink },
  mute: { color: colors.mute, textAlign: 'center' },
  err: { color: colors.bad, textAlign: 'center' },
  ok: { color: colors.ok, textAlign: 'center', fontWeight: '700' },
});
