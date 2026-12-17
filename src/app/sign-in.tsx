import { router } from 'expo-router';
import { useState } from 'react';
import { Platform, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { publicGet, publicPost } from '../lib/api';
import { Logo } from '../lib/Logo';
import { DEFAULT_API_URL } from '../lib/storage';
import { Button, Field, colors, form } from '../lib/ui';

export default function SignIn() {
  const [baseUrl, setBaseUrl] = useState(DEFAULT_API_URL);
  const [showServer, setShowServer] = useState(!DEFAULT_API_URL);
  const [as, setAs] = useState<'customer' | 'merchant'>('merchant');
  const [email, setEmail] = useState('');
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  const [unknown, setUnknown] = useState(false);
  const valid = /^\S+@\S+\.\S+$/.test(email.trim()) && baseUrl.trim().length > 7;

  async function send(createShop = false) {
    setBusy(true); setErr('');
    const base = baseUrl.trim();
    const address = email.trim().toLowerCase();
    try {
      if (!createShop) {
        const { exists } = await publicGet<{ exists: boolean }>(base, `/v1/auth/exists?email=${encodeURIComponent(address)}`);
        if (!exists) { setUnknown(true); return; }
      }
      setUnknown(false);
      const r = await publicPost<{ sent: boolean; dev_code?: string }>(base, '/v1/auth/start', { email: address });
      router.push({ pathname: '/code', params: { email: address, baseUrl: base, dev: r.dev_code ?? '', as } });
    } catch (e: any) { setErr(e.message ?? 'Could not send the code'); } finally { setBusy(false); }
  }

  return (
    <SafeAreaView style={{ flex: 1 }}>
      <ScrollView contentContainerStyle={[form.wrap, { justifyContent: 'space-between' }]} keyboardShouldPersistTaps="handled">
        <Logo />
        <View style={{ gap: 16 }}>
          <Text style={[form.h1, { fontSize: 38 }]}>Sign in or sign up</Text>
          <View style={s.seg} accessibilityRole="radiogroup">
            {([['customer', 'Customer', 'Pay shops with Tap Tap'], ['merchant', 'Merchant', 'Take payments in your shop']] as const).map(([k, title, sub]) => (
              <Pressable key={k} accessibilityRole="radio" accessibilityState={{ selected: as === k }} onPress={() => { setAs(k); setUnknown(false); }} style={[s.opt, as === k && s.optOn]}>
                <Text style={[s.optTitle, as === k && { color: '#fff' }]}>{title}</Text>
                <Text style={[s.optSub, as === k && { color: '#DDE4FF' }]}>{sub}</Text>
              </Pressable>
            ))}
          </View>
          <Text style={form.mute}>Enter your email. We will send you a 6-digit code. There is no password to remember.</Text>
          <Field label="Email" value={email} onChangeText={(v) => { setEmail(v); setUnknown(false); }} autoCapitalize="none" keyboardType="email-address" placeholder="you@yourshop.com" />
          {showServer && <Field label="Server address" value={baseUrl} onChangeText={setBaseUrl} autoCapitalize="none" keyboardType="url" placeholder="https://…" />}
          {!!err && <Text style={form.err}>{err}</Text>}

          {unknown && (
            <View style={[form.card, { paddingVertical: 16, gap: 10 }]}>
              <Text style={form.label}>No account uses this email yet</Text>
              <Text style={form.mute}>
                Check the address for a typo. If it is right, we will create your {as} account after you enter the code.
              </Text>
              <Button title={`Send code and sign up as a ${as}`} onPress={() => send(true)} busy={busy} />
              <Button title="Use a different email" kind="ghost" onPress={() => setUnknown(false)} />
            </View>
          )}
        </View>
        <View style={{ gap: 12 }}>
          {!unknown && <Button title="Send code" onPress={() => send()} busy={busy} disabled={!valid} />}
          <Button title="Staff: join a shop with a code" kind="ghost" onPress={() => router.push('/join')} />
          <Text style={[form.mute, { textAlign: 'center' }]}>
            By continuing you agree to the <Text style={{ fontWeight: '700' }} onPress={() => router.push('/terms')}>terms and privacy policy</Text>.
            {!showServer && <Text onPress={() => setShowServer(true)}>  Change server</Text>}
          </Text>
          {Platform.OS === 'web' && <Text accessibilityRole="link" onPress={() => { globalThis.location?.assign('/landing/'); }} style={[form.mute, { textAlign: 'center', fontWeight: '700' }]}>What is Tap Tap?</Text>}
        </View>
      </ScrollView>
    </SafeAreaView>
  );
}

const s = StyleSheet.create({
  seg: { flexDirection: 'row', gap: 10 },
  opt: { flex: 1, borderRadius: 18, borderWidth: 1, borderColor: colors.line, backgroundColor: colors.card, padding: 14, gap: 2 },
  optOn: { backgroundColor: colors.brand, borderColor: colors.brand },
  optTitle: { fontSize: 18, fontWeight: '800', color: colors.ink },
  optSub: { fontSize: 13, color: colors.mute },
});
