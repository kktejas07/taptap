import { Redirect, router } from 'expo-router';
import { useEffect, useRef, useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { ApiFailure, newIdempotencyKey } from '../lib/api';
import { formatMinor, toMinor } from '../lib/money';
import { useI18n } from '../lib/i18n';
import { useSession } from '../lib/session';
import { Logo } from '../lib/Logo';
import { Button, colors } from '../lib/ui';

export default function Charge() {
  const { ready, config, api } = useSession();
  const { t } = useI18n();
  const [amount, setAmount] = useState('');
  // Every charge starts as a card or phone tap. The wallet and UPI / QR are offered on the tap screen.
  const method = 'card_tap' as const;
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [offline, setOffline] = useState(false);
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
    const sig = `${minor}:${method}`;
    if (attempt.current?.sig !== sig) attempt.current = { sig, key: newIdempotencyKey() };
    try {
      let p;
      try {
        p = await api.createPayment(minor, method, attempt.current.key);
      } catch (e) {
        // Card tap is not available for this shop yet: open the tap screen anyway, with the wallet and UPI / QR as the other ways.
        if (method === 'card_tap' && e instanceof ApiFailure && e.code === 'method_unavailable') {
          attempt.current = null;
          router.push({ pathname: '/tap', params: { amount: String(minor) } });
          setAmount('');
          return;
        }
        throw e;
      }
      attempt.current = null;
      setAmount('');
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
      <Button title={minor ? `${t('charge')} ${formatMinor(minor, config.currency)}` : t('enterAmount')} onPress={charge} busy={busy} disabled={!minor} />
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
  err: { color: colors.bad, textAlign: 'center' },
  offline: { backgroundColor: '#E8EBF3', borderRadius: 16, padding: 14, gap: 2 },
  offTitle: { fontWeight: '800', color: colors.ink, fontSize: 16 },
  offText: { color: colors.ink, fontSize: 14 },
  links: { flexDirection: 'row', gap: 10, marginTop: 8 },
});
