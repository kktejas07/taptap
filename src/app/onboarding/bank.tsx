import { router } from 'expo-router';
import { useState } from 'react';
import { Pressable, ScrollView, Text, View } from 'react-native';
import { useSession } from '../../lib/session';
import { Button, Field, colors, form } from '../../lib/ui';

/** Where payouts go. In India the simplest way is just a UPI ID; a bank account works everywhere. */
export default function Bank() {
  const { api, config } = useSession();
  const india = config?.country === 'IN';
  const [way, setWay] = useState<'upi' | 'bank'>(india ? 'upi' : 'bank');
  const [holder, setHolder] = useState('');
  const [upi, setUpi] = useState('');
  const [account, setAccount] = useState('');
  const [again, setAgain] = useState('');
  const [code, setCode] = useState('');
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  const mismatch = again.length > 0 && account !== again;
  const upiOk = /^[A-Za-z0-9._-]{2,64}@[A-Za-z][A-Za-z0-9]{1,30}$/.test(upi.trim());
  const bankOk = /^\d{6,20}$/.test(account) && account === again && code.trim().length >= 4;
  const valid = holder.trim().length > 1 && (way === 'upi' ? upiOk : bankOk);

  async function saveBank() {
    setBusy(true); setErr('');
    try {
      await api!.updateMerchant({ bank: way === 'upi'
        ? { holder: holder.trim(), upi_id: upi.trim() }
        : { holder: holder.trim(), account_number: account, code: code.trim() } });
      router.replace('/');
    } catch (e: any) { setErr(e.message ?? 'Could not save the payout details'); } finally { setBusy(false); }
  }

  return (
    <ScrollView contentContainerStyle={form.wrap} keyboardShouldPersistTaps="handled">
      <Text style={form.mute}>Step 2 of 2</Text>
      <Text style={form.h1}>Where should we send your money?</Text>
      {india && (
        <View style={{ flexDirection: 'row', gap: 8 }}>
          <Way label="UPI ID (quickest)" on={way === 'upi'} onPress={() => setWay('upi')} />
          <Way label="Bank account" on={way === 'bank'} onPress={() => setWay('bank')} />
        </View>
      )}
      <Field label="Name of the person or business" value={holder} onChangeText={setHolder} placeholder="As on the account" />
      {way === 'upi' ? (
        <Field label="UPI ID" value={upi} onChangeText={setUpi} autoCapitalize="none" keyboardType="email-address" placeholder="name@okhdfcbank" />
      ) : (
        <>
          <Field label="Account number" value={account} onChangeText={(t) => setAccount(t.replace(/\D/g, ''))} keyboardType="number-pad" secureTextEntry />
          <Field label="Confirm account number" value={again} onChangeText={(t) => setAgain(t.replace(/\D/g, ''))} keyboardType="number-pad" />
          {mismatch && <Text style={form.err}>The two account numbers do not match.</Text>}
          <Field label={india ? 'IFSC code' : 'Routing or bank code'} value={code} onChangeText={setCode} autoCapitalize="characters" placeholder={india ? 'Example: HDFC0001234' : ''} />
        </>
      )}
      <Text style={form.mute}>{way === 'upi' ? 'Your UPI ID is kept so payouts can reach you. ' : 'Tap Tap keeps only the last 4 digits. '}Your payment provider verifies it before any payout.</Text>
      {!!err && <Text style={form.err}>{err}</Text>}
      <Button title="Save" onPress={saveBank} busy={busy} disabled={!valid} />
      <Button title="Do this later" kind="ghost" onPress={() => router.replace('/')} />
    </ScrollView>
  );
}

function Way({ label, on, onPress }: { label: string; on: boolean; onPress: () => void }) {
  return (
    <Pressable accessibilityRole="button" accessibilityState={{ selected: on }} onPress={onPress}
      style={{ flex: 1, alignItems: 'center', paddingVertical: 12, borderRadius: 14, borderWidth: 1, borderColor: on ? colors.ink : '#C5CBDC', backgroundColor: on ? colors.ink : '#fff' }}>
      <Text style={{ fontWeight: '700', color: on ? '#fff' : colors.ink }}>{label}</Text>
    </Pressable>
  );
}
