import { useEffect, useState } from 'react';
import { ScrollView, Text, View } from 'react-native';
import { useI18n } from '../lib/i18n';
import { disablePush, enablePush, pushIsOn, type PushResult } from '../lib/push';
import { useSession } from '../lib/session';
import { Toggle, form } from '../lib/ui';

const ITEMS: [string, string][] = [
  ['paid', 'Tell me when a payment succeeds (push, email, SMS, WhatsApp)'],
  ['declined', 'Tell me when a payment fails'],
  ['refunds', 'Tell me when a refund completes or fails'],
  ['needs_review', 'Money that arrived after a cancel'],
  ['daily_summary', 'Sales, refunds and net for the day, by email'],
  ['news', 'A few times a month at most'],
];

export default function Notifications() {
  const { api } = useSession();
  const { t } = useI18n();
  const [push, setPush] = useState<PushResult | null>(null);
  const [prefs, setPrefs] = useState<Record<string, boolean> | null>(null);
  const [err, setErr] = useState('');

  useEffect(() => {
    let live = true;
    pushIsOn().then((on) => { if (live && on) setPush('on'); }).catch(() => {});
    api!.me().then((m) => { if (live) setPrefs(m.user?.notifications ?? {}); }).catch((e: any) => { if (live) setErr(e.message); });
    return () => { live = false; };
  }, [api]);

  async function set(key: string, value: boolean) {
    const before = prefs;
    setPrefs({ ...(prefs ?? {}), [key]: value }); setErr('');
    try { setPrefs((await api!.updateMe({ notifications: { [key]: value } })).notifications); }
    catch (e: any) { setPrefs(before); setErr(e.message ?? 'Could not save'); }
  }

  async function togglePush(on: boolean) {
    if (!on) { await disablePush(api!); setPush(null); return; }
    setPush(await enablePush(api!, true));
  }
  const pushNote: Record<string, string> = { denied: t('pushDenied'), no_project: t('pushNoProject'), web: t('pushWeb'), error: 'Could not switch alerts on. Try again.', on: t('pushOn') };

  return (
    <ScrollView contentContainerStyle={form.wrap}>
      <Text style={form.mute}>Your choices are saved to your account. Turn on alerts for this phone below.</Text>
      {!!err && <Text style={form.err}>{err}</Text>}
      <View style={form.card}>
        <Toggle title={t('pushTitle')} sub={t('pushSub')} value={push === 'on'} onChange={togglePush} last />
      </View>
      {push && <Text style={push === 'on' ? form.ok : form.mute}>{pushNote[push]}</Text>}
      <View style={form.card}>
        {prefs === null ? <Text style={[form.mute, { paddingVertical: 14 }]}>Loading…</Text>
          : ITEMS.map(([key, sub], i) => (
            <Toggle key={key} title={t(key as any)} sub={sub} value={!!prefs[key]} onChange={(v) => set(key, v)} last={i === ITEMS.length - 1} />
          ))}
      </View>
      <Text style={[form.mute, { textAlign: 'center' }]}>Security alerts cannot be turned off.</Text>
    </ScrollView>
  );
}
