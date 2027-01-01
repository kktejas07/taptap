import { router, useLocalSearchParams } from 'expo-router';
import { useState } from 'react';
import { ScrollView, Text, View } from 'react-native';
import { publicPost, type SignedIn } from '../lib/api';
import { useSession } from '../lib/session';
import { Button, Field, form } from '../lib/ui';

export default function Code() {
  const { email, baseUrl, dev, as } = useLocalSearchParams<{ email: string; baseUrl: string; dev?: string; as?: string }>();
  const { save } = useSession();
  const [code, setCode] = useState(dev ?? '');
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  const [note, setNote] = useState('');

  async function verify() {
    setBusy(true); setErr('');
    try {
      const r = await publicPost<SignedIn>(baseUrl, '/v1/auth/verify', { email, code });
      const m = r.merchant;
      let currency = '';
      if (m) {
        const res = await fetch(`${baseUrl.replace(/\/+$/, '')}/v1/limits?country=${m.country}`);
        currency = (await res.json()).currency ?? '';
      }
      // The choice made on the sign-in screen decides where this account lands.
      if (as === 'customer') {
        await save({ baseUrl, deviceToken: r.token, merchantId: m?.id ?? '', country: m?.country ?? '', currency, role: 'customer', email });
        router.replace('/wallet');
        return;
      }
      await save({ baseUrl, deviceToken: r.token, merchantId: m?.id ?? '', country: m?.country ?? '', currency, role: 'owner', email });
      router.replace(m ? '/' : as === 'merchant' ? '/onboarding/business' : '/start');
    } catch (e: any) { setErr(e.message ?? 'Could not verify the code'); } finally { setBusy(false); }
  }
  async function resend() {
    setErr(''); setNote('');
    try {
      const r = await publicPost<{ dev_code?: string }>(baseUrl, '/v1/auth/start', { email });
      if (r.dev_code) setCode(r.dev_code);
      setNote('A new code is on its way.');
    } catch (e: any) { setErr(e.message ?? 'Could not send a new code'); }
  }

  return (
    <ScrollView contentContainerStyle={form.wrap} keyboardShouldPersistTaps="handled">
      <Text style={form.h1}>Enter the 6-digit code</Text>
      <Text style={form.mute}>We sent it to {email}. It works for 10 minutes.</Text>
      <Field label="Code" value={code} onChangeText={(t) => setCode(t.replace(/\D/g, '').slice(0, 6))} keyboardType="number-pad"
        placeholder="6 digits" style={{ letterSpacing: 8, fontSize: 24, fontWeight: '700' }} />
      {!!dev && <Text style={form.mute}>Test server: the code was filled in for you.</Text>}
      <Text style={form.body}>Tap Tap staff will never ask you for this code.</Text>
      {!!note && <Text style={form.ok}>{note}</Text>}
      {!!err && <Text style={form.err}>{err}</Text>}
      <View style={{ gap: 12, marginTop: 8 }}>
        <Button title="Verify and continue" onPress={verify} busy={busy} disabled={code.length !== 6} />
        <Button title="Send a new code" kind="ghost" onPress={resend} />
      </View>
    </ScrollView>
  );
}
