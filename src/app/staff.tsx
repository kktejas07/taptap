import { useEffect, useState } from 'react';
import { Pressable, ScrollView, Text, View } from 'react-native';
import type { Device } from '../lib/api';
import { useSession } from '../lib/session';
import { Button, colors, form } from '../lib/ui';

export default function Staff() {
  const { api } = useSession();
  const [devices, setDevices] = useState<Device[] | null>(null);
  const [code, setCode] = useState('');
  const [nonce, setNonce] = useState(0);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');

  useEffect(() => {
    let live = true;
    api!.devices().then((d) => { if (live) setDevices(d); }).catch((e: any) => { if (live) setErr(e.message); });
    return () => { live = false; };
  }, [api, nonce]);

  async function newCode() {
    setBusy(true); setErr('');
    try { setCode((await api!.joinCode()).code); } catch (e: any) { setErr(e.message); } finally { setBusy(false); }
  }
  async function remove(id: string) {
    setErr('');
    try { await api!.revokeDevice(id); setNonce((n) => n + 1); } catch (e: any) { setErr(e.message); }
  }

  return (
    <ScrollView contentContainerStyle={form.wrap}>
      <Text style={form.h1}>Add a phone to this shop</Text>
      <Text style={form.mute}>On the other phone, open Tap Tap, choose Join a shop with a code and type this code. It works once and expires in 10 minutes.</Text>
      {code ? (
        <View style={{ backgroundColor: colors.ink, borderRadius: 22, padding: 24, alignItems: 'center', gap: 6 }}>
          <Text selectable style={{ color: '#fff', fontWeight: '800', fontSize: 48, letterSpacing: 6 }}>{code.slice(0, 3)} {code.slice(3)}</Text>
          <Text style={{ color: '#fff' }}>Expires in 10 minutes</Text>
        </View>
      ) : null}
      <Button title={code ? 'Make a new code' : 'Show a join code'} onPress={newCode} busy={busy} />
      <Text style={form.mute}>Staff phones can take payments and see today. They cannot refund or change the bank account.</Text>
      {!!err && <Text style={form.err}>{err}</Text>}
      <Text style={[form.section, { marginTop: 8 }]}>Phones on this shop</Text>
      <View style={form.card}>
        {devices === null ? <Text style={[form.mute, { paddingVertical: 14 }]}>Loading…</Text>
          : devices.length === 0 ? <Text style={[form.mute, { paddingVertical: 14 }]}>No staff phones yet.</Text>
          : devices.map((d, i) => (
            <View key={d.id} style={[{ flexDirection: 'row', alignItems: 'center', paddingVertical: 12, gap: 12 }, i < devices.length - 1 && { borderBottomWidth: 1, borderBottomColor: colors.line }]}>
              <View style={{ flex: 1 }}>
                <Text style={{ fontWeight: '700', fontSize: 17, color: colors.ink }}>{d.label}</Text>
                <Text style={form.mute}>Added {new Date(d.added_at).toLocaleDateString()}</Text>
              </View>
              <Pressable accessibilityRole="button" accessibilityLabel={`Remove ${d.label}`} onPress={() => remove(d.id)} style={{ padding: 12 }}>
                <Text style={{ color: '#8A1010', fontWeight: '700' }}>Remove</Text>
              </Pressable>
            </View>
          ))}
      </View>
    </ScrollView>
  );
}
