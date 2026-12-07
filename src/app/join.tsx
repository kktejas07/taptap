import { router } from 'expo-router';
import { useState } from 'react';
import { ScrollView, Text, View } from 'react-native';
import { publicPost, type SignedIn } from '../lib/api';
import { useSession } from '../lib/session';
import { DEFAULT_API_URL } from '../lib/storage';
import { Button, Field, KV, form } from '../lib/ui';

export default function Join() {
  const { save } = useSession();
  const [baseUrl, setBaseUrl] = useState(DEFAULT_API_URL);
  const [code, setCode] = useState('');
  const [name, setName] = useState('');
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');

  async function join() {
    setBusy(true); setErr('');
    try {
      const url = baseUrl.trim();
      const r = await publicPost<SignedIn>(url, '/v1/join', { code, name: name.trim() });
      const m = r.merchant!;
      const res = await fetch(`${url.replace(/\/+$/, '')}/v1/limits?country=${m.country}`);
      const currency = (await res.json()).currency ?? '';
      await save({ baseUrl: url, deviceToken: r.token, merchantId: m.id, country: m.country, currency, role: 'staff' });
      router.replace('/');
    } catch (e: any) { setErr(e.message ?? 'Could not join the shop'); } finally { setBusy(false); }
  }

  return (
    <ScrollView contentContainerStyle={form.wrap} keyboardShouldPersistTaps="handled">
      <Text style={form.h1}>Enter the code from the shop owner</Text>
      <Text style={form.mute}>The owner finds it in Settings, under Staff phones. It works once and expires in 10 minutes.</Text>
      <Field label="Shop code" value={code} onChangeText={(t) => setCode(t.replace(/\D/g, '').slice(0, 6))} keyboardType="number-pad" placeholder="6 digits" />
      <Field label="Your name" value={name} onChangeText={setName} placeholder="Shown to the owner" />
      {!DEFAULT_API_URL && <Field label="Server address" value={baseUrl} onChangeText={setBaseUrl} autoCapitalize="none" keyboardType="url" placeholder="https://…" />}
      <View style={form.card}>
        <KV label="Take payments" value="Yes" />
        <KV label="See today and payments" value="Yes" />
        <KV label="Refund or change bank" value="Owner only" last />
      </View>
      {!!err && <Text style={form.err}>{err}</Text>}
      <Button title="Join shop" onPress={join} busy={busy} disabled={code.length !== 6 || !name.trim() || baseUrl.trim().length < 8} />
    </ScrollView>
  );
}
