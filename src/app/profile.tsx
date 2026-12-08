import { useEffect, useState } from 'react';
import { ScrollView, Text, View } from 'react-native';
import { useSession } from '../lib/session';
import { Button, Field, colors, form } from '../lib/ui';

export default function Profile() {
  const { api, config } = useSession();
  const [name, setName] = useState('');
  const [loaded, setLoaded] = useState(false);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState('');
  const [err, setErr] = useState('');

  useEffect(() => {
    let live = true;
    api!.me().then((m) => { if (live) { setName(m.user?.name ?? ''); setLoaded(true); } }).catch((e: any) => { if (live) setErr(e.message); });
    return () => { live = false; };
  }, [api]);

  async function saveName() {
    setBusy(true); setErr(''); setMsg('');
    try { await api!.updateMe({ name: name.trim() }); setMsg('Saved.'); } catch (e: any) { setErr(e.message); } finally { setBusy(false); }
  }
  const initials = (name || config?.email || 'T').slice(0, 2).toUpperCase();
  return (
    <ScrollView contentContainerStyle={form.wrap} keyboardShouldPersistTaps="handled">
      <View style={{ alignItems: 'center' }}>
        <View style={{ width: 88, height: 88, borderRadius: 44, backgroundColor: colors.brand, alignItems: 'center', justifyContent: 'center' }}>
          <Text style={{ color: '#fff', fontWeight: '800', fontSize: 30 }}>{initials}</Text>
        </View>
      </View>
      <Field label="Your name" value={name} onChangeText={setName} editable={loaded} />
      <Field label="Email (used to sign in)" value={config?.email ?? ''} editable={false} style={{ backgroundColor: '#E8EBF3' }} />
      <Text style={form.mute}>To use a different email, sign out and sign in with the new one.</Text>
      {!!msg && <Text style={form.ok}>{msg}</Text>}
      {!!err && <Text style={form.err}>{err}</Text>}
      <Button title="Save changes" onPress={saveName} busy={busy} disabled={!loaded} />
    </ScrollView>
  );
}
