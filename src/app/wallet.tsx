import { router } from 'expo-router';
import { useEffect, useState } from 'react';
import { ScrollView, StyleSheet, Text, TextInput, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import QRCode from 'react-native-qrcode-svg';
import type { SavedMethod, WalletRequest } from '../lib/api';
import { Logo } from '../lib/Logo';
import { formatMinor } from '../lib/money';
import { useSession } from '../lib/session';
import { PUBLIC_APP_URL } from '../lib/storage';
import { Button, colors, form } from '../lib/ui';

/** Pay with Tap Tap: show a short-lived code at the counter, then approve the exact amount here.
 *  Nothing is charged until the customer presses Approve. No balance is kept by Tap Tap. */
export default function Wallet() {
  const { api, config, signOut } = useSession();
  const [code, setCode] = useState('');
  const [codeNonce, setCodeNonce] = useState(0);
  const [requests, setRequests] = useState<WalletRequest[]>([]);
  const [history, setHistory] = useState<WalletRequest[]>([]);
  const [tick, setTick] = useState(0);
  const [busyId, setBusyId] = useState('');
  const [err, setErr] = useState('');
  const [admin, setAdmin] = useState(false);
  const [idReview, setIdReview] = useState<string | null>(null);
  const [faceReview, setFaceReview] = useState<string | null>(null);
  const [faceOn, setFaceOn] = useState(false);
  const [methods, setMethods] = useState<SavedMethod[]>([]);
  const [adding, setAdding] = useState<'' | 'card' | 'upi'>('');
  const [brand, setBrand] = useState('');
  const [last4, setLast4] = useState('');
  const [vpa, setVpa] = useState('');
  const [methodTick, setMethodTick] = useState(0);
  useEffect(() => {
    let live = true;
    api?.walletMethods().then((m) => { if (live) setMethods(m); }).catch(() => {});
    return () => { live = false; };
  }, [api, methodTick]);
  async function saveMethod() {
    setErr('');
    try {
      await api!.addMethod(adding === 'card' ? { kind: 'card', label: brand, last4 } : { kind: 'upi', upi_id: vpa });
      setAdding(''); setBrand(''); setLast4(''); setVpa(''); setMethodTick((n) => n + 1);
    } catch (e: any) { setErr(e.message ?? 'Could not save'); }
  }
  async function dropMethod(id: string) {
    try { await api!.removeMethod(id); setMethodTick((n) => n + 1); } catch (e: any) { setErr(e.message ?? 'Could not remove'); }
  }

  // The owner key is the same in customer mode, so an admin can open the dashboard from here too.
  useEffect(() => {
    let live = true;
    api?.me().then((m) => { if (live) { setAdmin(!!m.user?.is_admin); setIdReview(m.user?.id_review ?? null); setFaceReview(m.user?.face_review ?? null); setFaceOn(!!m.face_check); } }).catch(() => {});
    return () => { live = false; };
  }, [api]);

  // A fresh code now, and again shortly before it expires.
  useEffect(() => {
    let live = true;
    let timer: ReturnType<typeof setTimeout> | undefined;
    api!.walletCode().then((r) => {
      if (!live) return;
      setCode(r.code); setErr('');
      timer = setTimeout(() => setCodeNonce((n) => n + 1), Math.max(20, r.expires_in_seconds - 10) * 1000);
    }).catch((e: any) => { if (live) setErr(e.message); });
    return () => { live = false; if (timer) clearTimeout(timer); };
  }, [api, codeNonce]);

  // Watch for a shop's request every 3 seconds.
  useEffect(() => {
    let live = true;
    const load = () => Promise.all([api!.walletRequests(), api!.walletHistory()])
      .then(([r, h]) => { if (live) { setRequests(r); setHistory(h); } }).catch(() => {});
    load();
    const id = setInterval(load, 3000);
    return () => { live = false; clearInterval(id); };
  }, [api, tick]);

  async function decide(id: string, what: 'approve' | 'decline') {
    setBusyId(id + what); setErr('');
    try { await api!.walletDecide(id, what); setTick((t) => t + 1); setCodeNonce((n) => n + 1); }
    catch (e: any) { setErr(e.message ?? 'Something went wrong'); }
    finally { setBusyId(''); }
  }
  const leave = async () => { try { await api?.logout(); } catch { /* sign out locally anyway */ } await signOut(); router.replace('/'); };
  const isCustomer = config?.role === 'customer';

  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: colors.bg }}>
      <ScrollView contentContainerStyle={form.wrap}>
        <View style={s.top}>
          <Logo />
          <View style={s.who}>
            <Text style={form.mute}>{config?.email}</Text>
            <Text accessibilityRole="link" onPress={() => router.push('/settings')} style={s.link}>Settings</Text>
            {admin && <Text accessibilityRole="link" onPress={() => router.push('/admin')} style={s.link}>Admin dashboard</Text>}
          </View>
        </View>

        {requests.map((r) => (
          <View key={r.payment_id} style={s.request}>
            <Text style={s.light}>{r.shop} is asking for</Text>
            <Text style={s.amount}>{formatMinor(r.amount_minor, r.currency)}</Text>
            <Text style={s.light}>Check the shop and the amount. Nothing is paid until you approve.</Text>
            {r.has_method === false && <Text style={[s.light, { fontWeight: '800' }]}>Add a card or UPI ID below to pay with your wallet.</Text>}
            <Button title={`Approve ${formatMinor(r.amount_minor, r.currency)}`} onPress={() => decide(r.payment_id, 'approve')} disabled={r.has_method === false}
              busy={busyId === r.payment_id + 'approve'} style={{ backgroundColor: '#fff' }} textColor={colors.ink} />
            <Button title="Decline" kind="ghost" onDark onPress={() => decide(r.payment_id, 'decline')} busy={busyId === r.payment_id + 'decline'} />
          </View>
        ))}

        {requests.length === 0 && (
          <View style={s.card}>
            <Text style={s.h}>Show this code to pay</Text>
            {code ? <QRCode value={`${PUBLIC_APP_URL}/pay/${code}`} size={190} /> : <View style={{ height: 190 }} />}
            <Text selectable style={s.code}>{code ? `${code.slice(0, 3)} ${code.slice(3)}` : '··· ···'}</Text>
            <Text style={[form.mute, { textAlign: 'center' }]}>The shop types or scans it. The code works once and changes every 2 minutes.</Text>
            <Button title="New code" kind="ghost" onPress={() => setCodeNonce((n) => n + 1)} style={{ alignSelf: 'stretch' }} />
          </View>
        )}
        {!!err && <Text style={form.err}>{err}</Text>}

        <Text style={form.section}>Your ID</Text>
        <View style={form.card}>
          <Text style={[s.rowTitle, { paddingVertical: 10 }]}>{idReview === 'reviewed' ? 'ID checked' : idReview === 'rejected' ? 'ID could not be verified' : 'Not checked yet'}</Text>
          <Button title={idReview === 'reviewed' ? 'Check another ID' : 'Check my Aadhaar or PAN'} kind="ghost" onPress={() => router.push('/onboarding/documents')} />
          {faceOn && <Text style={[s.rowTitle, { paddingVertical: 10 }]}>{faceReview === 'reviewed' ? 'Face checked' : faceReview === 'rejected' ? 'Face check needs another go' : 'Face not checked yet'}</Text>}
          {faceOn && <Button title={faceReview === 'reviewed' ? 'Do the face check again' : 'Do the face check'} kind="ghost" onPress={() => router.push('/onboarding/face')} />}
        </View>

        <Text style={form.section}>Pay with</Text>
        <View style={form.card}>
          {methods.length === 0 && <Text style={[form.mute, { paddingVertical: 14 }]}>Nothing saved yet. Add a card or UPI ID to pay from your wallet.</Text>}
          {methods.map((m, i) => (
            <View key={m.id} style={[s.row, i < methods.length - 1 && { borderBottomWidth: 1, borderBottomColor: colors.line }]}>
              <Text style={s.rowTitle}>{m.kind === 'card' ? `${m.label} •••• ${m.last4}` : m.upi_id}</Text>
              <Text accessibilityRole="button" onPress={() => dropMethod(m.id)} style={s.link}>Remove</Text>
            </View>
          ))}
        </View>
        {adding ? (
          <View style={form.card}>
            {adding === 'card'
              ? <>
                  <TextInput value={brand} onChangeText={setBrand} placeholder="Card name, for example Visa" placeholderTextColor="#8A93A8" style={s.input} />
                  <TextInput value={last4} onChangeText={(v) => setLast4(v.replace(/\D/g, '').slice(0, 4))} keyboardType="number-pad" placeholder="Last 4 digits only" placeholderTextColor="#8A93A8" style={s.input} />
                </>
              : <TextInput value={vpa} onChangeText={setVpa} autoCapitalize="none" placeholder="name@bank" placeholderTextColor="#8A93A8" style={s.input} />}
            <Button title="Save" onPress={saveMethod} disabled={adding === 'card' ? last4.length !== 4 : vpa.length < 5} />
            <Button title="Cancel" kind="ghost" onPress={() => setAdding('')} />
          </View>
        ) : (
          <View style={{ flexDirection: 'row', gap: 10 }}>
            <Button title="Add card" kind="ghost" onPress={() => setAdding('card')} style={{ flex: 1 }} />
            <Button title="Add UPI ID" kind="ghost" onPress={() => setAdding('upi')} style={{ flex: 1 }} />
          </View>
        )}

        <Text style={form.section}>Recent</Text>
        <View style={form.card}>
          {history.length === 0 ? <Text style={[form.mute, { paddingVertical: 14 }]}>No payments yet.</Text> : history.slice(0, 8).map((h, i) => (
            <View key={h.payment_id} style={[s.row, i < Math.min(history.length, 8) - 1 && { borderBottomWidth: 1, borderBottomColor: colors.line }]}>
              <View><Text style={s.rowTitle}>{h.shop}</Text><Text style={form.mute}>{new Date(h.created_at).toLocaleString()}</Text></View>
              <View style={{ alignItems: 'flex-end' }}>
                <Text style={s.rowTitle}>{formatMinor(h.amount_minor, h.currency)}</Text>
                <Text style={[form.mute, h.state === 'captured' && { color: colors.ok }]}>{h.state === 'captured' ? 'Paid' : h.state.replace('_', ' ')}</Text>
              </View>
            </View>
          ))}
        </View>
        <Text style={[form.mute, { textAlign: 'center' }]}>Tap Tap keeps no balance and never sees your card number. You approve every payment yourself.</Text>
        {isCustomer
          ? <Button title="Sign out" kind="ghost" onPress={leave} />
          : <Button title="Back to my shop" kind="ghost" onPress={() => router.replace('/')} />}
      </ScrollView>
    </SafeAreaView>
  );
}

const s = StyleSheet.create({
  top: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'flex-start', gap: 12 },
  who: { alignItems: 'flex-end', gap: 2 },
  link: { color: colors.brand, fontWeight: '700', fontSize: 13 },
  card: { backgroundColor: colors.card, borderRadius: 28, borderWidth: 1, borderColor: colors.line, padding: 22, alignItems: 'center', gap: 12 },
  h: { fontSize: 22, fontWeight: '800', color: colors.ink },
  code: { fontSize: 40, fontWeight: '800', color: colors.ink, letterSpacing: 4 },
  request: { backgroundColor: colors.brand, borderRadius: 28, padding: 22, gap: 10 },
  light: { color: '#fff', textAlign: 'center', fontSize: 15 },
  amount: { color: '#fff', fontSize: 50, fontWeight: '800', textAlign: 'center', letterSpacing: -1.5 },
  row: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', paddingVertical: 12, gap: 12 },
  input: { backgroundColor: colors.bg, borderRadius: 14, height: 48, paddingHorizontal: 14, fontSize: 16, color: colors.ink, marginVertical: 4 },
  rowTitle: { fontWeight: '700', fontSize: 17, color: colors.ink },
});
