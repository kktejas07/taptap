import { Redirect, router } from 'expo-router';
import { useEffect, useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { formatMinor, toMinor } from '../lib/money';
import { useI18n } from '../lib/i18n';
import { useSession } from '../lib/session';
import { Logo } from '../lib/Logo';
import { Button, colors } from '../lib/ui';

export default function Charge() {
  const { ready, config, api } = useSession();
  const { t } = useI18n();
  const [amount, setAmount] = useState('');
  const [testMode, setTestMode] = useState(false);
  const baseUrl = config?.baseUrl;
  useEffect(() => {
    if (!baseUrl) return;
    let live = true;
    fetch(baseUrl.replace(/\/+$/, '') + '/health').then((r) => r.json()).then((h) => { if (live) setTestMode(!!h.test_mode); }).catch(() => {});
    return () => { live = false; };
  }, [baseUrl]);

  if (!ready) return null;
  if (!config || !api) return <Redirect href="/welcome" />;
  if (config.role === 'customer') return <Redirect href="/wallet" />;
  if (!config.merchantId) return <Redirect href="/start" />;

  const minor = toMinor(amount, config.currency);

  // The amount is entered here; the way to pay is chosen on the next screen (wallet, then card tap, then UPI / QR).
  function charge() {
    if (!minor) return;
    router.push({ pathname: '/collect', params: { amount: String(minor) } });
    setAmount('');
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
      <Button title={minor ? `${t('charge')} ${formatMinor(minor, config.currency)}` : t('enterAmount')} onPress={charge} disabled={!minor} />
      <View style={s.links}>
        <Button title={t('today')} kind="ghost" onPress={() => router.push('/today')} style={s.link} />
        <Button title={t('payments')} kind="ghost" onPress={() => router.push('/history')} style={s.link} />
        <Button title={t('settings')} kind="ghost" onPress={() => router.push('/settings')} style={s.link} />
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
  link: { flex: 1, paddingHorizontal: 6 },
  // three keys and two 10 px gaps must fit the narrowest phones (320 px)
  key: { width: '30%', height: 54, borderRadius: 18, backgroundColor: colors.card, alignItems: 'center', justifyContent: 'center' },
  keyText: { fontSize: 26, fontWeight: '700', color: colors.ink },
  err: { color: colors.bad, textAlign: 'center' },
  offline: { backgroundColor: '#E8EBF3', borderRadius: 16, padding: 14, gap: 2 },
  offTitle: { fontWeight: '800', color: colors.ink, fontSize: 16 },
  offText: { color: colors.ink, fontSize: 14 },
  links: { flexDirection: 'row', gap: 10, marginTop: 8 },
});
