import { router } from 'expo-router';
import { useState } from 'react';
import { ScrollView, Text } from 'react-native';
import { useSession } from '../../lib/session';
import { Button, Field, form } from '../../lib/ui';

export default function Bank() {
  const { api, config } = useSession();
  const india = config?.country === 'IN';
  const [holder, setHolder] = useState('');
  const [account, setAccount] = useState('');
  const [again, setAgain] = useState('');
  const [code, setCode] = useState('');
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  const mismatch = again.length > 0 && account !== again;
  const valid = holder.trim().length > 1 && /^\d{6,20}$/.test(account) && account === again && code.trim().length >= 4;

  async function saveBank() {
    setBusy(true); setErr('');
    try {
      await api!.updateMerchant({ bank: { holder: holder.trim(), account_number: account, code: code.trim() } });
      router.replace('/');
    } catch (e: any) { setErr(e.message ?? 'Could not save the bank details'); } finally { setBusy(false); }
  }

  return (
    <ScrollView contentContainerStyle={form.wrap} keyboardShouldPersistTaps="handled">
      <Text style={form.mute}>Step 2 of 2</Text>
      <Text style={form.h1}>Where should we send your money?</Text>
      <Field label="Account holder name" value={holder} onChangeText={setHolder} placeholder="As on the bank account" />
      <Field label="Account number" value={account} onChangeText={(t) => setAccount(t.replace(/\D/g, ''))} keyboardType="number-pad" secureTextEntry />
      <Field label="Confirm account number" value={again} onChangeText={(t) => setAgain(t.replace(/\D/g, ''))} keyboardType="number-pad" />
      {mismatch && <Text style={form.err}>The two account numbers do not match.</Text>}
      <Field label={india ? 'IFSC code' : 'Routing or bank code'} value={code} onChangeText={setCode} autoCapitalize="characters" placeholder={india ? 'Example: HDFC0001234' : ''} />
      <Text style={form.mute}>Tap Tap keeps only the last 4 digits. Your payment provider verifies the account before any payout.</Text>
      {!!err && <Text style={form.err}>{err}</Text>}
      <Button title="Save bank account" onPress={saveBank} busy={busy} disabled={!valid} />
      <Button title="Do this later" kind="ghost" onPress={() => router.replace('/')} />
    </ScrollView>
  );
}
