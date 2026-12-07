import { router } from 'expo-router';
import { useState } from 'react';
import { KeyboardAvoidingView, Platform, ScrollView, StyleSheet, Text, TextInput } from 'react-native';
import { TapPayApi } from '../lib/api';
import { useSession } from '../lib/session';
import { DEFAULT_API_URL } from '../lib/storage';
import { Button, colors } from '../lib/ui';

export default function Setup() {
  const { config, save, signOut } = useSession();
  const [baseUrl, setBaseUrl] = useState(config?.baseUrl ?? (DEFAULT_API_URL || 'http://10.0.2.2:3000'));
  const [deviceToken, setToken] = useState(config?.deviceToken ?? '');
  const [merchantId, setMerchant] = useState(config?.merchantId ?? '');
  const [country, setCountry] = useState(config?.country ?? 'IN');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  async function connect() {
    setBusy(true); setError('');
    try {
      const c = country.trim().toUpperCase();
      const probe = { baseUrl: baseUrl.trim(), deviceToken: deviceToken.trim(), merchantId: merchantId.trim(), country: c, currency: '' };
      const lim = await new TapPayApi(probe).limits(c); // also validates the URL
      await save({ ...probe, currency: lim.currency });
      router.replace('/');
    } catch (e: any) {
      setError(e.message ?? 'Could not connect');
    } finally { setBusy(false); }
  }

  return (
    <KeyboardAvoidingView style={{ flex: 1 }} behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
      <ScrollView contentContainerStyle={s.wrap} keyboardShouldPersistTaps="handled">
        <Text style={s.help}>Ask your admin for a device token. It is limited to this one merchant, expires, and cannot issue refunds.</Text>
        <Text style={s.label}>Server URL</Text>
        <TextInput style={s.input} value={baseUrl} onChangeText={setBaseUrl} autoCapitalize="none" autoCorrect={false} keyboardType="url" />
        <Text style={s.label}>Device token</Text>
        <TextInput style={s.input} value={deviceToken} onChangeText={setToken} autoCapitalize="none" autoCorrect={false} secureTextEntry />
        <Text style={s.label}>Merchant ID</Text>
        <TextInput style={s.input} value={merchantId} onChangeText={setMerchant} autoCapitalize="none" autoCorrect={false} />
        <Text style={s.label}>Country (2 letters)</Text>
        <TextInput style={s.input} value={country} onChangeText={setCountry} autoCapitalize="characters" maxLength={2} />
        {!!error && <Text style={s.err}>{error}</Text>}
        <Button title="Connect" onPress={connect} busy={busy} disabled={!baseUrl || !deviceToken || !merchantId || country.length !== 2} />
        {config && <Button title="Disconnect this phone" kind="ghost" onPress={async () => { await signOut(); }} style={{ marginTop: 12 }} />}
      </ScrollView>
    </KeyboardAvoidingView>
  );
}

const s = StyleSheet.create({
  wrap: { padding: 20, gap: 8 },
  help: { color: colors.mute, marginBottom: 8 },
  label: { fontWeight: '600', color: colors.ink, marginTop: 8 },
  input: { backgroundColor: '#fff', borderWidth: 1, borderColor: colors.line, borderRadius: 10, padding: 12, fontSize: 16 },
  err: { color: colors.bad, marginVertical: 8 },
});
