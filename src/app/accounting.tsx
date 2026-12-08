import { useEffect, useState } from 'react';
import { Platform, Pressable, ScrollView, Share, Text, View } from 'react-native';
import { useI18n } from '../lib/i18n';
import { useSession } from '../lib/session';
import { Button, Field, colors, form } from '../lib/ui';

const RATES: { bps: number; label: string }[] = [
  { bps: 0, label: '0%' }, { bps: 500, label: '5%' }, { bps: 1200, label: '12%' }, { bps: 1800, label: '18%' }, { bps: 2800, label: '28%' },
];
const ymd = (d: Date) => d.toISOString().slice(0, 10);
const daysAgo = (n: number) => { const d = new Date(); d.setUTCDate(d.getUTCDate() - n); return ymd(d); };

/** Owner screen: GSTIN and GST rate (for invoices) and the sales export for the accountant. */
export default function Accounting() {
  const { api, config } = useSession();
  const { t } = useI18n();
  const [gstin, setGstin] = useState('');
  const [rate, setRate] = useState<number | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState('');
  const [err, setErr] = useState('');
  const india = config?.country === 'IN';

  useEffect(() => {
    let live = true;
    api!.merchant().then((m) => { if (live) { setGstin(m.tax_id ?? ''); setRate(m.gst_rate_bps); setLoaded(true); } })
      .catch((e: any) => { if (live) setErr(e.message); });
    return () => { live = false; };
  }, [api]);

  async function save() {
    setBusy(true); setErr(''); setMsg('');
    try {
      const id = gstin.trim().toUpperCase();
      await api!.updateMerchant({ tax_id: id || undefined });
      await api!.updateMerchant({ gst_rate_bps: rate === null ? -1 : rate });
      setGstin(id); setMsg(t('saved'));
    } catch (e: any) { setErr(e.message ?? 'Could not save'); } finally { setBusy(false); }
  }

  async function exportRange(from: string, to: string) {
    setBusy(true); setErr(''); setMsg('');
    try {
      const csv = await api!.exportCsv(from, to);
      const name = `tap-tap-sales-${from}-to-${to}.csv`;
      if (Platform.OS === 'web') {
        const url = URL.createObjectURL(new Blob([csv], { type: 'text/csv' }));
        const a = document.createElement('a'); a.href = url; a.download = name; a.click();
        setTimeout(() => URL.revokeObjectURL(url), 1000);
      } else {
        await Share.share({ title: name, message: csv });
      }
      setMsg(t('exportReady'));
    } catch (e: any) { setErr(e.message ?? 'Could not export'); } finally { setBusy(false); }
  }

  const now = new Date();
  const monthStart = ymd(new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), 1)));
  return (
    <ScrollView contentContainerStyle={form.wrap} keyboardShouldPersistTaps="handled">
      {!!msg && <Text style={form.ok}>{msg}</Text>}
      {!!err && <Text style={form.err}>{err}</Text>}

      {india && (
        <>
          <Text style={form.section}>GST</Text>
          <Field label={t('gstin')} value={gstin} onChangeText={(v) => setGstin(v.toUpperCase().replace(/[^0-9A-Z]/g, '').slice(0, 15))}
            autoCapitalize="characters" editable={loaded} placeholder="36ABCDE1234F1Z5" />
          <Text style={form.label}>{t('gstRate')}</Text>
          <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
            <Pill label={t('gstOff')} on={rate === null} onPress={() => setRate(null)} />
            {RATES.map((r) => <Pill key={r.bps} label={r.label} on={rate === r.bps} onPress={() => setRate(r.bps)} />)}
          </View>
          <Text style={form.mute}>{t('gstHelp')}</Text>
          <Button title={t('save')} onPress={save} busy={busy} disabled={!loaded || (rate !== null && gstin.length !== 15)} />
        </>
      )}

      <Text style={[form.section, { marginTop: 10 }]}>{t('exportTitle')}</Text>
      <Text style={form.mute}>{t('exportHelp')}</Text>
      <Button title={`${t('exportNow')}: ${t('today')}`} kind="ghost" busy={busy} onPress={() => exportRange(ymd(now), ymd(now))} />
      <Button title={`${t('exportNow')}: ${t('last7')}`} kind="ghost" busy={busy} onPress={() => exportRange(daysAgo(6), ymd(now))} />
      <Button title={`${t('exportNow')}: ${t('last30')}`} kind="ghost" busy={busy} onPress={() => exportRange(daysAgo(29), ymd(now))} />
      <Button title={`${t('exportNow')}: ${t('thisMonth')}`} kind="ghost" busy={busy} onPress={() => exportRange(monthStart, ymd(now))} />
    </ScrollView>
  );
}

function Pill({ label, on, onPress }: { label: string; on: boolean; onPress: () => void }) {
  return (
    <Pressable accessibilityRole="button" accessibilityState={{ selected: on }} onPress={onPress}
      style={{ paddingVertical: 10, paddingHorizontal: 16, borderRadius: 999, borderWidth: 1, borderColor: on ? colors.ink : colors.line, backgroundColor: on ? colors.ink : '#fff' }}>
      <Text style={{ fontWeight: '600', color: on ? '#fff' : colors.ink }}>{label}</Text>
    </Pressable>
  );
}
