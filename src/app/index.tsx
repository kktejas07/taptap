import { Redirect, router, useLocalSearchParams } from 'expo-router';
import { useEffect, useRef, useState } from 'react';
import { Pressable, StyleSheet, Text, TextInput, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { ApiFailure, newIdempotencyKey } from '../lib/api';
import { formatMinor, toMinor } from '../lib/money';
import { useI18n } from '../lib/i18n';
import { useSession } from '../lib/session';
import { Logo } from '../lib/Logo';
import { Button, colors } from '../lib/ui';

type Method = 'taptap' | 'upi_qr' | 'card_tap';

export default function Charge() {
  const { ready, config, api } = useSession();
  const { t } = useI18n();
  const [amount, setAmount] = useState('');
  const [method, setMethod] = useState<Method>('card_tap');
  // The code comes from the scan screen (?code=) unless the shop types over it.
  const { code: scanned } = useLocalSearchParams<{ code?: string }>();
  const [typed, setTyped] = useState<string | null>(null);
  const payCode = typed ?? (scanned && /^\d{6}$/.test(scanned) ? scanned : '');
  const setPayCode = (v: string) => setTyped(v);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [offline, setOffline] = useState(false);
  const [more, setMore] = useState(false);
  const [testMode, setTestMode] = useState(false);
  const [needsPayout, setNeedsPayout] = useState(false);
  const baseUrl = config?.baseUrl;
  useEffect(() => {
    if (!baseUrl) return;
    let live = true;
    fetch(baseUrl.replace(/\/+$/, '') + '/health').then((r) => r.json()).then((h) => { if (live) setTestMode(!!h.test_mode); }).catch(() => {});
    return () => { live = false; };
  }, [baseUrl]);
  // Same key for the same (amount, method) attempt, so a retry after a timeout cannot double-charge.
  const attempt = useRef<{ sig: string; key: string } | null>(null);

  if (!ready) return null;
  if (!config || !api) return <Redirect href="/welcome" />;
  if (config.role === 'customer') return <Redirect href="/wallet" />;
  if (!config.merchantId) return <Redirect href="/start" />;

  const minor = toMinor(amount, config.currency);

  async function charge() {
    if (!minor || !api) return;
    setBusy(true); setError(''); setOffline(false); setNeedsPayout(false);
    const sig = `${minor}:${method}:${payCode}`;
    if (attempt.current?.sig !== sig) attempt.current = { sig, key: newIdempotencyKey() };
    try {
      let p;
      try {
        p = await api.createPayment(minor, method, attempt.current.key, undefined, method === 'taptap' ? payCode : undefined);
      } catch (e) {
        // Card tap is not available for this shop yet (for example in India): go straight to UPI / QR instead of failing.
        if (method === 'card_tap' && config!.country === 'IN' && e instanceof ApiFailure && e.code === 'method_unavailable') {
          p = await api.createPayment(minor, 'upi_qr', newIdempotencyKey());
        } else throw e;
      }
      attempt.current = null;
      setAmount(''); setTyped(null); router.setParams({ code: undefined });
      router.push({ pathname: '/pay/[id]', params: { id: p.id } });
    } catch (e) {
      setOffline(e instanceof ApiFailure && e.code === 'network');
      setNeedsPayout(e instanceof ApiFailure && (e.code === 'payout_required' || e.code === 'payout_rejected'));
      setError(e instanceof ApiFailure ? e.message : 'Something went wrong');
    } finally { setBusy(false); }
  }

  return (
    <SafeAreaView style={s.wrap}>
      <View style={s.top}><Logo /><Text style={s.cur}>{config.currency}</Text></View>
      <Text style={s.label}>{t('amountToCollect')}</Text>
      <Text style={[s.amount, !amount && { color: colors.mute }]} accessibilityLabel={`Amount ${amount || '0'}`}>{amount || '0'}</Text>
      {testMode && <Text style={s.test}>Test mode: payments here are practice only. No real money moves.</Text>}
      <View style={s.row}>
        <Chip label="Tap card or phone" on={method === 'card_tap'} onPress={() => setMethod('card_tap')} />
        {config.country === 'IN' && <Chip label={t('upiQr')} on={method === 'upi_qr'} onPress={() => setMethod('upi_qr')} />}
        <Chip label="More" on={more || method === 'taptap'} onPress={() => { setMore(!more); if (more && method === 'taptap') setMethod('card_tap'); }} />
      </View>
      {(more || method === 'taptap') && (
        <View style={s.row}>
          <Chip label={`${t('tapTap')} code`} on={method === 'taptap'} onPress={() => setMethod('taptap')} />
        </View>
      )}
      {method === 'taptap' && (
        <TextInput accessibilityLabel="Customer's Tap Tap code" value={payCode} onChangeText={(t) => setPayCode(t.replace(/\D/g, '').slice(0, 6))}
          keyboardType="number-pad" placeholder={t('customerCode')} placeholderTextColor="#8A93A8" style={s.code} />
      )}
      {method === 'taptap' && (
        <Pressable accessibilityRole="button" onPress={() => router.push('/scan')} style={s.scan}>
          <Text style={s.scanText}>{t('scanCode')}</Text>
        </Pressable>
      )}
      <View style={s.pad}>
        {KEYS.map((k) => (
          <Pressable key={k} accessibilityRole="button" accessibilityLabel={k === '<' ? 'Delete last digit' : k}
            onPress={() => setAmount((a) => press(a, k))} style={[s.key, k === '<' && { backgroundColor: '#E8EBF3' }]}>
            <Text style={s.keyText}>{k === '<' ? '⌫' : k}</Text>
          </Pressable>
        ))}
      </View>
      {offline
        ? <View style={s.offline}><Text style={s.offTitle}>{t('noInternet')}</Text><Text style={s.offText}>{t('noInternetHelp')}</Text></View>
        : !!error && <Text style={s.err}>{error}</Text>}
      {needsPayout && <Button title="Add payout details" kind="ghost" onPress={() => router.push('/onboarding/bank')} />}
      <Button title={minor ? `${t('charge')} ${formatMinor(minor, config.currency)}` : t('enterAmount')} onPress={charge} busy={busy} disabled={!minor || (method === 'taptap' && payCode.length !== 6)} />
      <View style={s.links}>
        <Button title={t('today')} kind="ghost" onPress={() => router.push('/today')} style={{ flex: 1 }} />
        <Button title={t('payments')} kind="ghost" onPress={() => router.push('/history')} style={{ flex: 1 }} />
        <Button title={t('settings')} kind="ghost" onPress={() => router.push('/settings')} style={{ flex: 1 }} />
      </View>
    </SafeAreaView>
  );
}

const KEYS = ['1', '2', '3', '4', '5', '6', '7', '8', '9', '.', '0', '<'];
function press(a: string, k: string): string {
  if (k === '<') return a.slice(0, -1);
  if (k === '.') return a.includes('.') ? a : (a || '0') + '.';
  if (a.includes('.') && a.split('.')[1].length >= 2) return a;
  if (a.length >= 9) return a;
  return a === '0' ? k : a + k;
}

function Chip({ label, on, onPress }: { label: string; on: boolean; onPress: () => void }) {
  return (
    <Pressable onPress={onPress} style={[s.chip, on && s.chipOn]}>
      <Text style={[s.chipText, on && { color: '#fff' }]}>{label}</Text>
    </Pressable>
  );
}

const s = StyleSheet.create({
  wrap: { flex: 1, padding: 20, gap: 12, backgroundColor: colors.bg, justifyContent: 'space-between' },
  test: { textAlign: 'center', color: '#8A5A00', backgroundColor: '#FFF4D6', borderRadius: 10, padding: 8, fontWeight: '700' },
  top: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' },
  cur: { color: colors.mute, fontSize: 15, fontWeight: '600' },
  label: { textAlign: 'center', color: colors.mute, fontSize: 15 },
  amount: { textAlign: 'center', fontSize: 64, fontWeight: '800', color: colors.ink, letterSpacing: -2 },
  pad: { flexDirection: 'row', flexWrap: 'wrap', gap: 10, justifyContent: 'space-between', direction: 'ltr' },
  key: { width: '31%', height: 54, borderRadius: 18, backgroundColor: colors.card, alignItems: 'center', justifyContent: 'center' },
  keyText: { fontSize: 26, fontWeight: '700', color: colors.ink },
  row: { flexDirection: 'row', gap: 10, justifyContent: 'center' },
  chip: { paddingVertical: 10, paddingHorizontal: 18, borderRadius: 999, borderWidth: 1, borderColor: colors.line, backgroundColor: '#fff' },
  chipOn: { backgroundColor: colors.ink, borderColor: colors.ink },
  chipText: { fontWeight: '600', color: colors.ink },
  err: { color: colors.bad, textAlign: 'center' },
  scan: { alignSelf: 'center', paddingVertical: 8, paddingHorizontal: 16 },
  scanText: { color: colors.brand, fontWeight: '700', fontSize: 16 },
  code: { backgroundColor: '#fff', borderWidth: 1, borderColor: '#C5CBDC', borderRadius: 14, height: 50, paddingHorizontal: 16, fontSize: 17, color: colors.ink, textAlign: 'center' },
  offline: { backgroundColor: '#E8EBF3', borderRadius: 16, padding: 14, gap: 2 },
  offTitle: { fontWeight: '800', color: colors.ink, fontSize: 16 },
  offText: { color: colors.ink, fontSize: 14 },
  links: { flexDirection: 'row', gap: 10, marginTop: 8 },
});
