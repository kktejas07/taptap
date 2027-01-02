import { router, useLocalSearchParams } from 'expo-router';
import { useCallback, useEffect, useRef, useState } from 'react';
import { Image, Linking, ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import QRCode from 'react-native-qrcode-svg';
import { ApiFailure, refundPending, refundable, type Payment } from '../../lib/api';
import { useAttempts } from '../../lib/attempt';
import { PayAlternatives } from '../../lib/PayAlternatives';
import { PayCode } from '../../lib/PayCode';
import { Rings } from '../../lib/Rings';
import { LogoMark } from '../../lib/Logo';
import { formatMinor, methodLabel } from '../../lib/money';
import { useSession } from '../../lib/session';
import { useTapToPay } from '../../lib/terminal';
import { useUpiTap } from '../../lib/upiTap';
import { Button, colors, Screen } from '../../lib/ui';

const FINAL = new Set(['captured', 'declined', 'cancelled', 'refunded', 'partially_refunded']);
const PAID = new Set(['captured', 'refunded', 'partially_refunded']);

export default function PayRoute() {
  const { id } = useLocalSearchParams<{ id?: string | string[] }>();
  const raw = Array.isArray(id) ? (id[0] ?? '') : (id ?? '');
  if (/^\d{6}$/.test(raw)) return <PayCode code={raw} />;
  return <PaymentScreen id={raw} />;
}

function PaymentScreen({ id }: { id: string }) {
  const { api, isOwner } = useSession();
  const [p, setP] = useState<Payment | null>(null);
  const [note, setNote] = useState('');
  const [offline, setOffline] = useState(false);
  const [trouble, setTrouble] = useState(''); // the server answered, but refused or failed
  const [lost, setLost] = useState(false); // this phone may not see the payment any more: asking again is pointless
  const stopped = useRef(false);
  const tap = useTapToPay();
  const qr = p && !FINAL.has(p.state) && p.next_action?.type === 'show_qr' ? p.next_action : null;
  const upiTapOn = useUpiTap(qr ? qr.qr_data ?? qr.intent_url : null);

  useEffect(() => {
    stopped.current = false;
    let timer: ReturnType<typeof setTimeout>;
    const tick = async () => {
      try {
        const cur = await api!.getPayment(id);
        if (stopped.current) return;
        setP(cur); setOffline(false); setTrouble('');
        if (FINAL.has(cur.state)) return; // outcome known: stop polling
      } catch (e) {
        if (stopped.current) return;
        const failure = e instanceof ApiFailure ? e : null;
        setOffline(failure?.code === 'network');
        if (failure && [401, 403, 404].includes(failure.status)) {
          setLost(true);
          setTrouble(failure.status === 404 ? 'This payment was not found.' : 'This phone is no longer signed in to the shop, so it cannot see whether the bill was paid.');
          return;
        }
        setTrouble(failure?.code === 'network' ? '' : 'Could not check the payment. Trying again…');
      }
      timer = setTimeout(tick, 2000);
    };
    tick();
    return () => { stopped.current = true; clearTimeout(timer); };
  }, [api, id]);

  const startTap = useCallback(async () => {
    if (!p?.client_token) return;
    const r = await tap.collect(p.client_token, p.next_action?.type === 'collect_tap' ? !!p.next_action.simulated : false);
    setNote(r.ok ? '' : r.message ?? 'Tap failed');
  }, [p, tap]);

  // Start the phone's card reader as soon as the screen opens (real card tap only; test mode uses the button).
  const autoTried = useRef(false);
  useEffect(() => {
    if (autoTried.current || !p || p.provider === 'mock' || FINAL.has(p.state)) return;
    if (p.next_action?.type !== 'collect_tap' || !tap.available || !p.client_token) return;
    autoTried.current = true;
    tap.collect(p.client_token, !!p.next_action.simulated).then((r) => { if (!r.ok) setNote(r.message ?? 'Tap failed'); });
  }, [p, tap]);

  const [acting, setActing] = useState(false);
  async function simulateTap() {
    setNote(''); setActing(true);
    try { const r = await api!.simulate(id, 'captured'); setP(r.payment); } catch (e) { setNote(e instanceof ApiFailure ? e.message : 'Test payment failed'); } finally { setActing(false); }
  }

  async function cancel() {
    setNote(''); setActing(true);
    try { await tap.cancel(); setP(await api!.cancelPayment(id)); }
    catch (e) { setNote(e instanceof ApiFailure ? e.message : 'Could not cancel'); } finally { setActing(false); }
  }
  const home = () => router.replace('/');
  const [switching, setSwitching] = useState(false);
  const attempt = useAttempts();
  // After a failed card tap, the same bill can be paid by UPI / QR in India.
  async function tryUpi() {
    if (!p) return;
    setSwitching(true); setNote('');
    try {
      const np = await attempt('upi_qr', async (key) => { await api!.closeBill(p.id); return api!.createPayment(p.amount_minor, 'upi_qr', key); });
      if (np) router.replace({ pathname: '/pay/[id]', params: { id: np.id } });
    } catch (e: any) { setNote(e?.message ?? 'Could not start UPI'); } finally { setSwitching(false); }
  }

  if (lost) {
    return (
      <SafeAreaView style={[s.wrap, { backgroundColor: colors.bg }]}>
        <View style={[s.center, { flex: 1, justifyContent: 'center' }]}>
          <Text style={s.h1}>Cannot follow this payment</Text>
          <Text style={s.mute}>{trouble}</Text>
          <Text style={s.mute}>Check with the owner before you hand over goods or charge again. To use this phone again, sign out in Settings and sign in or join the shop.</Text>
        </View>
        <Button title="Open Settings" onPress={() => router.replace('/settings')} />
        <Button title="Back to charge" kind="ghost" onPress={home} />
      </SafeAreaView>
    );
  }
  if (!p) {
    return <SafeAreaView style={[s.wrap, { backgroundColor: colors.bg, justifyContent: 'center' }]}>
      <Text style={s.mute}>{offline ? 'No internet connection. Trying again…' : trouble || 'Loading…'}</Text>
    </SafeAreaView>;
  }
  const amount = formatMinor(p.amount_minor, p.currency);

  // Money arrived after the bill was cancelled or declined.
  if (p.needs_review && !PAID.has(p.state)) {
    return (
      <SafeAreaView style={[s.wrap, { backgroundColor: colors.bg }]}>
        <View style={s.center}>
          <View style={[s.badge, { backgroundColor: '#FFF0CC' }]}><Text style={[s.badgeText, { color: '#6B4A00' }]}>!</Text></View>
          <Text style={s.h1}>This payment needs a check</Text>
          <Text style={s.amountDark}>{amount}</Text>
          <Text style={s.mute}>The bill was {p.state}, but money arrived afterwards. It is recorded and flagged. Do not hand over goods until support confirms.</Text>
        </View>
        <Button title="Back to charge" onPress={home} />
      </SafeAreaView>
    );
  }

  if (PAID.has(p.state)) {
    return (
      <SafeAreaView style={[s.wrap, { backgroundColor: colors.ink }]}>
        <ScrollView contentContainerStyle={{ flexGrow: 1, justifyContent: 'space-between', gap: 20 }}>
          <View style={[s.center, { marginTop: 28 }]}>
            <LogoMark size={96} onDark />
            <Text style={s.paid}>{p.state === 'captured' ? 'Paid.' : 'Refunded'}</Text>
            <Text style={s.amountLight}>{amount}</Text>
            {p.provider === 'mock' && <Text style={{ color: '#FFD479', fontWeight: '700', textAlign: 'center', marginTop: 8 }}>Test payment. No real money moved.</Text>}
            {p.needs_review && <Text style={{ color: '#FFD479', fontWeight: '700', textAlign: 'center' }}>Needs a check: the customer or their bank questioned this payment, or a refund came back. Look at it with your payment provider before refunding.</Text>}
          </View>
          <View style={s.darkCard}>
            <Row label="Method" value={methodLabel(p.method)} />
            <Row label="Date" value={p.created_at ? new Date(p.created_at).toLocaleString() : ''} />
            <Row label="Reference" value={`…${p.id.slice(-8)}`} />
            <Row label="Refunded" value={formatMinor(p.refunded_minor, p.currency)} last={!refundPending(p)} />
            {refundPending(p) > 0 && <Row label="Refund on its way" value={formatMinor(refundPending(p), p.currency)} last />}
          </View>
          <View style={{ gap: 10 }}>
            <Button title="New charge" onPress={home} style={{ backgroundColor: '#fff' }} textColor={colors.ink} />
            <Button title="Send receipt" kind="ghost" onDark onPress={() => router.push({ pathname: '/receipt/[id]', params: { id } })} />
            <Button title="Show thank-you to customer" kind="ghost" onDark onPress={() => router.push({ pathname: '/thanks/[id]', params: { id } })} />
            {isOwner && refundable(p) > 0 && <Button title="Refund" kind="ghost" onDark onPress={() => router.push({ pathname: '/refund/[id]', params: { id } })} />}
          </View>
        </ScrollView>
      </SafeAreaView>
    );
  }

  if (p.state === 'declined' || p.state === 'cancelled') {
    const declined = p.state === 'declined';
    return (
      <SafeAreaView style={[s.wrap, { backgroundColor: colors.bg }]}>
        <View style={s.center}>
          <View style={[s.badge, { backgroundColor: declined ? '#FDE3E3' : '#E8EBF3' }]}><Text style={[s.badgeText, { color: declined ? '#8A1010' : colors.ink }]}>✕</Text></View>
          <Text style={s.h1}>{declined ? 'Payment declined' : 'Payment cancelled'}</Text>
          <Text style={s.amountDark}>{amount} was not charged</Text>
          <Text style={s.mute}>{declined
            ? `${p.failure_reason ? p.failure_reason + '. ' : ''}The customer's bank said no. This often means a wrong PIN, a daily limit or not enough balance. No money has moved.`
            : 'No money has moved. If the customer pays this bill later, it will be flagged for a check.'}</Text>
        </View>
        {declined && p.method === 'taptap' && <PayAlternatives amountMinor={p.amount_minor} from="taptap" cancelId={p.id} showQr onDark={false} onCreated={(nid) => router.replace({ pathname: '/pay/[id]', params: { id: nid } })} />}
        {declined && p.method === 'card_tap' && p.currency === 'INR' && <Button title="Pay by UPI / QR instead" onPress={tryUpi} busy={switching} />}
        {!!note && <Text style={[s.mute, { color: colors.bad, fontWeight: '700' }]}>{note}</Text>}
        <Button title={declined ? 'Try again' : 'New charge'} kind={declined && p.method === 'card_tap' && p.currency === 'INR' ? 'ghost' : undefined} onPress={home} />
      </SafeAreaView>
    );
  }

  // Waiting for the customer: UPI QR or card tap.
  const action = p.next_action;
  return (
    <Screen color={colors.brand} gap={16}>
      <View style={{ alignItems: 'center', gap: 4, marginTop: 8 }}>
        <Text style={s.light}>Collecting</Text>
        <Text style={s.amountBig}>{amount}</Text>
      </View>

      {action?.type === 'show_qr' && (
        <View style={s.qrCard}>
          {action.qr_data ?? action.intent_url
            ? <QRCode value={(action.qr_data ?? action.intent_url)!} size={220} />
            : action.image_url ? <Image source={{ uri: action.image_url }} style={{ width: 240, height: 240 }} resizeMode="contain" />
            : <Text style={s.mute}>No QR was returned. Cancel and try again.</Text>}
          <Text style={s.qrTitle}>Scan with any UPI app</Text>
          {upiTapOn && <Text style={s.mute}>Trial: the customer can also tap their Android phone on the back of this phone.</Text>}
          <Text style={s.mute}>{offline ? 'No internet. Checking again…' : trouble || 'Waiting for the customer…'}</Text>
          {p.provider === 'mock' ? (
            <>
              <Text style={s.mute}>Test mode: a real UPI app cannot pay this QR.</Text>
              <Button title="Simulate the customer's payment" onPress={simulateTap} busy={acting} />
            </>
          ) : !!action.intent_url && <Button title="Open in UPI app" kind="ghost" onPress={() => Linking.openURL(action.intent_url!).catch(() => setNote('No UPI app found on this phone.'))} />}
        </View>
      )}

      {action?.type === 'await_customer' && (
        <View style={s.center}>
          <LogoMark size={110} onDark />
          <Text style={s.tapTitle}>Waiting for the customer to approve</Text>
          <Text style={s.light}>They see this amount on their own phone and tap Approve. If they have no saved card or UPI ID, the app asks them to add one first. {offline ? 'No internet. Checking again…' : trouble}</Text>
        </View>
      )}

      {action?.type === 'show_pos_tap' && (
        <View style={s.center}>
          <Rings />
          <Text style={s.tapTitle}>Tap the card on the card machine</Text>
          <Text style={s.light}>The amount is on the machine screen. The customer taps their card there; this phone just shows the bill waiting.{offline ? ' No internet. Checking again…' : trouble && ` ${trouble}`}</Text>
        </View>
      )}

      {action?.type === 'collect_tap' && (
        <View style={s.center}>
          <Rings />
          <Text style={s.tapTitle}>{p.provider === 'mock' ? 'Test card tap' : tap.available ? 'Tap your card or phone' : 'Card tap unavailable here'}</Text>
          {p.provider === 'mock' ? (
            <>
              <Text style={s.light}>The server is in test mode (mock), so no real card or NFC tag is read here.</Text>
              <Text style={{ color: '#FFD479', fontWeight: '700', textAlign: 'center' }}>Switch TAPPAY_PROVIDER_MODE=live on the server to charge via Razorpay or Stripe.</Text>
              <Button title="Simulate the customer's tap" onPress={simulateTap} busy={acting} style={{ backgroundColor: '#fff', alignSelf: 'stretch' }} textColor={colors.ink} />
            </>
          ) : tap.available ? (
            <>
              <Text style={s.light}>Hold it near the back of this phone. Contactless cards and phone wallets work.</Text>
              <Button title="Try the tap again" kind="ghost" onDark onPress={startTap} />
            </>
          ) : (
            <Text style={s.light}>Phone NFC card tap needs the native app build (not Chrome or Expo Go).</Text>
          )}
        </View>
      )}

      <View style={{ gap: 10 }}>
        {(action?.type === 'collect_tap' || action?.type === 'await_customer' || action?.type === 'show_pos_tap') && (
          <PayAlternatives amountMinor={p.amount_minor} from={action.type === 'await_customer' ? 'taptap' : 'card_tap'} cancelId={p.id}
            showQr={action.type === 'collect_tap' ? (p.currency === 'INR' || !!note || (p.provider !== 'mock' && !tap.available)) : action?.type === 'show_pos_tap'}
            onCreated={(nid) => router.replace({ pathname: '/pay/[id]', params: { id: nid } })} />
        )}
        {!!note && <Text style={[s.light, { fontWeight: '700' }]}>{note}</Text>}
        <Button title="Cancel payment" kind="ghost" onDark onPress={cancel} busy={acting} />
      </View>
    </Screen>
  );
}

function Row({ label, value, last }: { label: string; value: string; last?: boolean }) {
  return (
    <View style={[s.row, !last && { borderBottomWidth: 1, borderBottomColor: '#2A3768' }]}>
      <Text style={{ color: '#C3CBE6', fontSize: 16 }}>{label}</Text>
      <Text style={{ color: '#fff', fontSize: 16, fontWeight: '700' }}>{value}</Text>
    </View>
  );
}

const s = StyleSheet.create({
  wrap: { flex: 1, padding: 22, justifyContent: 'space-between', gap: 16 },
  center: { alignItems: 'center', gap: 14 },
  mute: { color: colors.mute, textAlign: 'center', fontSize: 15 },
  light: { color: '#fff', textAlign: 'center', fontSize: 15 },
  h1: { fontSize: 34, fontWeight: '800', color: colors.ink, textAlign: 'center', letterSpacing: -1 },
  amountDark: { fontSize: 24, fontWeight: '700', color: colors.ink, textAlign: 'center' },
  amountBig: { fontSize: 56, fontWeight: '800', color: '#fff', letterSpacing: -2 },
  amountLight: { fontSize: 32, fontWeight: '700', color: '#fff' },
  paid: { fontSize: 72, fontWeight: '800', color: '#fff', letterSpacing: -2 },
  badge: { width: 108, height: 108, borderRadius: 54, alignItems: 'center', justifyContent: 'center' },
  badgeText: { fontSize: 52, fontWeight: '800' },
  darkCard: { backgroundColor: '#18265A', borderRadius: 24, paddingHorizontal: 20, paddingVertical: 4 },
  row: { flexDirection: 'row', justifyContent: 'space-between', paddingVertical: 14, gap: 12 },
  qrCard: { backgroundColor: '#fff', borderRadius: 32, padding: 24, alignItems: 'center', gap: 12 },
  qrTitle: { fontSize: 18, fontWeight: '700', color: colors.ink },
  tapTitle: { fontSize: 26, fontWeight: '800', color: '#fff', textAlign: 'center', letterSpacing: -0.5 },
});
