import { router } from 'expo-router';
import { useState } from 'react';
import { ScrollView, Text, View } from 'react-native';
import { useSession } from '../lib/session';
import { Button, Field, KV, form } from '../lib/ui';

export default function DeleteAccount() {
  const { api, signOut } = useSession();
  const [confirm, setConfirm] = useState('');
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');

  async function remove() {
    setBusy(true); setErr('');
    try { await api!.deleteAccount(); await signOut(); router.replace('/'); }
    catch (e: any) { setErr(e.message ?? 'Could not delete the account'); setBusy(false); }
  }
  return (
    <ScrollView contentContainerStyle={form.wrap} keyboardShouldPersistTaps="handled">
      <Text style={form.h1}>Delete your Tap Tap account?</Text>
      <Text style={form.body}>This cannot be undone. Read what happens first.</Text>
      <View style={form.card}>
        <KV label="Taking payments" value="Stops at once" />
        <KV label="Staff phones" value="Signed out" />
        <KV label="Your name, email and shop details" value="Removed" />
        <KV label="Payment and refund records" value="Kept as the law requires" last />
      </View>
      <Text style={form.mute}>Settle any money still owed to you with your payment provider before deleting.</Text>
      <Field label="Type DELETE to confirm" value={confirm} onChangeText={setConfirm} autoCapitalize="characters" placeholder="DELETE" />
      {!!err && <Text style={form.err}>{err}</Text>}
      <Button title="Delete my account" onPress={remove} busy={busy} disabled={confirm !== 'DELETE'} style={{ backgroundColor: '#D81F2A' }} />
      <Button title="Keep my account" kind="ghost" onPress={() => router.back()} />
    </ScrollView>
  );
}
