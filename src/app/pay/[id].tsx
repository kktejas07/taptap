import { router, useLocalSearchParams } from 'expo-router';
import { useCallback, useEffect, useRef, useState } from 'react';
import { Animated, Easing, Image, Linking, ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import QRCode from 'react-native-qrcode-svg';
import { ApiFailure, newIdempotencyKey, type Payment } from '../../lib/api';
import { WavesIcon } from '../../lib/Art';
import { LogoMark } from '../../lib/Logo';
import { formatMinor } from '../../lib/money';
import { useSession } from '../../lib/session';
import { useTapToPay } from '../../lib/terminal';
import { useUpiTap } from '../../lib/upiTap';
import { Button, colors } from '../../lib/ui';

const FINAL = new Set(['captured', 'declined', 'cancelled', 'refunded', 'partially_refunded']);
const PAID = new Set(['captured', 'refunded', 'partially_refunded']);

export default function PaymentScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const { api, isOwner } = useSession();
  const [p, setP] = useState<Payment | null>(null);
  const [note, setNote] = useState('');
  const [offline, setOffline] = useState(false);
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
        setP(cur); setOffline(false);
        if (FINAL.has(cur.state) && !cur.needs_review) return; // outcome known: stop polling
        if (FINAL.has(cur.state) && cur.needs_review) return;
      } catch (e) {
        if (!stopped.current) setOffline(e instanceof ApiFailure && e.code === 'network');
      }
      timer = setTimeout(tick, 2000);
    };
    tick();
    return () => { stopped.current = true; clearTimeout(timer); };
  }, [api, id]);

  const startTap = useCallback(async () => {
    if (!p?.client_token) return;
    setNote('');
    const r = await tap.collect(p.client_token);
    if (!r.ok) setNote(r.message ?? 'Tap failed');
  }, [p, tap]);

  async function cancel() {
    try { setP(await api!.cancelPayment(id)); } catch (e) { setNote(e instanceof ApiFailure ? e.message : 'Could not cancel'); }
  }
  const home = () => router.replace('/');
  const [switching, setSwitching] = useState(false);
  // After a failed card tap, the same bill can be paid by UPI / QR in India.
  async function tryUpi() {
    if (!p) return;
    setSwitching(true);
    try {
      const np = await api!.createPayment(p.amount_minor, 'upi_qr', newIdempotencyKey());
      router.replace({ pathname: '/pay/[id]', params: { id: np.id } });
    } catch (e: any) { setNote(e?.message ?? 'Could not start UPI'); } finally { setSwitching(false); }
  }

  if (!p) {
    return <SafeAreaView style={[s.wrap, { backgroundColor: colors.bg, justifyContent: 'center' }]}>
      <Text style={s.mute}>{offline ? 'No internet connection. Trying again…' : 'Loading…'}</Text>
    </SafeAreaView>;
  }
  const amount = formatMinor(p.amount_minor, p.currency);

  // Money arrived after the bill was cancelled or declined.
  if (p.needs_review) {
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
          </View>
          <View style={s.darkCard}>
            <Row label="Method" value={p.method === 'card_tap' ? 'Card tap' : p.method === 'taptap' ? 'Tap Tap' : 'UPI'} />
            <Row label="Date" value={p.created_at ? new Date(p.created_at).toLocaleString() : ''} />
            <Row label="Reference" value={`…${p.id.slice(-8)}`} />
            <Row label="Refunded" value={formatMinor(p.refunded_minor, p.currency)} last />
          </View>
          <View style={{ gap: 10 }}>
            <Button title="New charge" onPress={home} style={{ backgroundColor: '#fff' }} textColor={colors.ink} />
            <Button title="Send receipt" kind="ghost" onDark onPress={() => router.push({ pathname: '/receipt/[id]', params: { id } })} />
            <Button title="Show thank-you to customer" kind="ghost" onDark onPress={() => router.push({ pathname: '/thanks/[id]', params: { id } })} />
            {isOwner && p.refunded_minor < p.amount_minor && <Button title="Refund" kind="ghost" onDark onPress={() => router.push({ pathname: '/refund/[id]', params: { id } })} />}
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
        {declined && p.method === 'card_tap' && p.currency === 'INR' && <Button title="Pay by UPI / QR instead" onPress={tryUpi} busy={switching} />}
        <Button title={declined ? 'Try again' : 'New charge'} kind={declined && p.method === 'card_tap' && p.currency === 'INR' ? 'ghost' : undefined} onPress={home} />
      </SafeAreaView>
    );
  }

  // Waiting for the customer: UPI QR or card tap.
  const action = p.next_action;
  return (
    <SafeAreaView style={[s.wrap, { backgroundColor: colors.brand }]}>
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
          <Text style={s.mute}>{offline ? 'No internet. Checking again…' : 'Waiting for the customer…'}</Text>
          {!!action.intent_url && <Button title="Open in UPI app" kind="ghost" onPress={() => Linking.openURL(action.intent_url!).catch(() => setNote('No UPI app found on this phone.'))} />}
        </View>
      )}

      {action?.type === 'await_customer' && (
        <View style={s.center}>
          <LogoMark size={110} onDark />
          <Text style={s.tapTitle}>Waiting for the customer to approve</Text>
          <Text style={s.light}>They see this amount on their own phone and tap Approve. {offline ? 'No internet. Checking again…' : ''}</Text>
        </View>
      )}

      {action?.type === 'collect_tap' && (
        <View style={s.center}>
          <Rings />
          <Text style={s.tapTitle}>Hold card near the back of this phone</Text>
          <Text style={s.light}>Contactless cards and phone wallets work.</Text>
          {tap.available
            ? <Button title="Start card tap" onPress={startTap} style={{ backgroundColor: '#fff', alignSelf: 'stretch' }} textColor={colors.ink} />
            : <Text style={s.light}>Card tap needs the full app build, not Expo Go. Use UPI QR for now.</Text>}
        </View>
      )}

      <View style={{ gap: 10 }}>
        {!!note && <Text style={[s.light, { fontWeight: '700' }]}>{note}</Text>}
        <Button title="Cancel payment" kind="ghost" onDark onPress={cancel} />
      </View>
    </SafeAreaView>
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

/** Two expanding rings around the contactless symbol. */
function Rings() {
  const [a] = useState(() => new Animated.Value(0));
  const [b] = useState(() => new Animated.Value(0));
  useEffect(() => {
    const run = (v: Animated.Value, delay: number) => Animated.loop(Animated.sequence([
      Animated.delay(delay),
      Animated.timing(v, { toValue: 1, duration: 2400, easing: Easing.out(Easing.ease), useNativeDriver: true }),
    ]));
    const x = run(a, 0), y = run(b, 1200);
    x.start(); y.start();
    return () => { x.stop(); y.stop(); };
  }, [a, b]);
  const ring = (v: Animated.Value) => ({
    transform: [{ scale: v.interpolate({ inputRange: [0, 1], outputRange: [0.5, 1.15] }) }],
    opacity: v.interpolate({ inputRange: [0, 1], outputRange: [0.9, 0] }),
  });
  return (
    <View style={s.rings}>
      <Animated.View style={[s.ring, ring(a)]} />
      <Animated.View style={[s.ring, ring(b)]} />
      <View style={s.ringCore}><WavesIcon /></View>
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
  rings: { width: 260, height: 260, alignItems: 'center', justifyContent: 'center' },
  ring: { position: 'absolute', width: 260, height: 260, borderRadius: 130, borderWidth: 4, borderColor: '#fff' },
  ringCore: { width: 140, height: 140, borderRadius: 70, backgroundColor: '#fff', alignItems: 'center', justifyContent: 'center' },
});
