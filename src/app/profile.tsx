import { useEffect, useState } from 'react';
import { ScrollView, Text, View } from 'react-native';
import { useSession } from '../lib/session';
import { Button, Field, colors, form } from '../lib/ui';

export default function Profile() {
  const { api, config } = useSession();
  const [name, setName] = useState('');
  const [loaded, setLoaded] = useState(false);
  const [phoneOk, setPhoneOk] = useState<string | null>(null);
  const [phone, setPhone] = useState('');
  const [code, setCode] = useState('');
  const [sent, setSent] = useState(false);
  const [hint, setHint] = useState('');
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState('');
  const [err, setErr] = useState('');

  useEffect(() => {
    let live = true;
    api!.me().then((m) => { if (live) { setName(m.user?.name ?? ''); setPhoneOk(m.user?.phone_verified ? m.user.phone_masked ?? 'verified' : null); setLoaded(true); } }).catch((e: any) => { if (live) setErr(e.message); });
    return () => { live = false; };
  }, [api]);

  async function saveName() {
    setBusy(true); setErr(''); setMsg('');
    try { await api!.updateMe({ name: name.trim() }); setMsg('Saved.'); } catch (e: any) { setErr(e.message); } finally { setBusy(false); }
  }
  async function sendCode() {
    setBusy(true); setErr(''); setMsg('');
    try { const r = await api!.startPhone(phone.trim()); setSent(true); setHint(r.dev_code ? `Test code: ${r.dev_code}` : 'We emailed you a code.'); }
    catch (e: any) { setErr(e.message); } finally { setBusy(false); }
  }
  async function checkCode() {
    setBusy(true); setErr(''); setMsg('');
    try { const r = await api!.verifyPhone(code.trim()); setPhoneOk(r.phone_masked); setSent(false); setCode(''); setMsg('Phone verified.'); }
    catch (e: any) { setErr(e.message); } finally { setBusy(false); }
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
      <Text style={form.section}>Phone number</Text>
      {phoneOk ? <Text style={form.ok}>Verified: {phoneOk}</Text> : (
        <>
          <Text style={form.mute}>Add your phone number. We email you a code to confirm it. Use the country code, like +91.</Text>
          <Field label="Phone with country code" value={phone} onChangeText={setPhone} keyboardType="phone-pad" placeholder="+91 98765 43210" />
          {!sent ? <Button title="Send code" kind="ghost" onPress={sendCode} busy={busy} disabled={phone.trim().length < 6} /> : (
            <>
              <Text style={form.mute}>{hint}</Text>
              <Field label="Code" value={code} onChangeText={setCode} keyboardType="number-pad" />
              <Button title="Verify phone" onPress={checkCode} busy={busy} disabled={code.trim().length < 4} />
            </>
          )}
        </>
      )}
      {!!msg && <Text style={form.ok}>{msg}</Text>}
      {!!err && <Text style={form.err}>{err}</Text>}
      <Button title="Save changes" onPress={saveName} busy={busy} disabled={!loaded} />
    </ScrollView>
  );
}
