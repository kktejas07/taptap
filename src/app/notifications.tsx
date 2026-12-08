import { useEffect, useState } from 'react';
import { ScrollView, Text, View } from 'react-native';
import { useSession } from '../lib/session';
import { Toggle, form } from '../lib/ui';

const ITEMS: [string, string, string][] = [
  ['payment_sound', 'Sound when a payment arrives', 'A short tone and the amount on screen'],
  ['declined', 'Declined payments', 'Tell me when a payment fails'],
  ['needs_review', 'Payments that need a check', 'Money that arrived after a cancel'],
  ['daily_summary', 'Daily summary', 'Sales, refunds and net for the day'],
  ['news', 'Tips and product news', 'A few times a month at most'],
];

export default function Notifications() {
  const { api } = useSession();
  const [prefs, setPrefs] = useState<Record<string, boolean> | null>(null);
  const [err, setErr] = useState('');

  useEffect(() => {
    let live = true;
    api!.me().then((m) => { if (live) setPrefs(m.user?.notifications ?? {}); }).catch((e: any) => { if (live) setErr(e.message); });
    return () => { live = false; };
  }, [api]);

  async function set(key: string, value: boolean) {
    const before = prefs;
    setPrefs({ ...(prefs ?? {}), [key]: value }); setErr('');
    try { setPrefs((await api!.updateMe({ notifications: { [key]: value } })).notifications); }
    catch (e: any) { setPrefs(before); setErr(e.message ?? 'Could not save'); }
  }

  return (
    <ScrollView contentContainerStyle={form.wrap}>
      <Text style={form.mute}>Your choices are saved to your account. Alerts on this phone start once push notifications are switched on for Tap Tap.</Text>
      {!!err && <Text style={form.err}>{err}</Text>}
      <View style={form.card}>
        {prefs === null ? <Text style={[form.mute, { paddingVertical: 14 }]}>Loading…</Text>
          : ITEMS.map(([key, title, sub], i) => (
            <Toggle key={key} title={title} sub={sub} value={!!prefs[key]} onChange={(v) => set(key, v)} last={i === ITEMS.length - 1} />
          ))}
      </View>
      <Text style={[form.mute, { textAlign: 'center' }]}>Security alerts cannot be turned off.</Text>
    </ScrollView>
  );
}
