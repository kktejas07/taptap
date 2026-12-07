import { useEffect, useState } from 'react';
import { router } from 'expo-router';
import { RefreshControl, ScrollView, StyleSheet, Text, View } from 'react-native';
import type { Summary } from '../lib/api';
import { formatMinor } from '../lib/money';
import { useSession } from '../lib/session';
import { Button, colors } from '../lib/ui';

export default function Today() {
  const { api, config } = useSession();
  const [s, setS] = useState<Summary | null>(null);
  const [busy, setBusy] = useState(true);
  const [err, setErr] = useState('');
  const [nonce, setNonce] = useState(0);
  useEffect(() => {
    let live = true;
    api!.summary()
      .then((data) => { if (live) { setS(data); setErr(''); } })
      .catch((e: any) => { if (live) setErr(e.message); })
      .finally(() => { if (live) setBusy(false); });
    return () => { live = false; };
  }, [api, nonce]);
  const load = () => { setBusy(true); setNonce((n) => n + 1); };

  const cur = s?.currency ?? config?.currency ?? 'INR';
  const money = (n: number) => formatMinor(n, cur);
  return (
    <ScrollView contentContainerStyle={st.wrap} refreshControl={<RefreshControl refreshing={busy} onRefresh={load} />}>
      {!!err && <Text style={st.err}>{err}</Text>}
      {s && (
        <>
          <Text style={st.mute}>Net today (UTC day {s.date})</Text>
          <Text style={st.big}>{money(s.net_minor)}</Text>
          <Row label="Payments received" value={String(s.payments_captured)} />
          <Row label="Gross" value={money(s.gross_minor)} />
          <Row label="Refunded" value={money(s.refunded_minor)} />
          {Object.entries(s.by_method).map(([m, v]) => (
            <Row key={m} label={m === 'card_tap' ? 'Card tap' : 'UPI'} value={`${v.count} · ${money(v.gross_minor)}`} />
          ))}
          {s.rating_count > 0 && <Row label="Customer rating" value={`${s.rating_avg?.toFixed(1)} of 5 · ${s.rating_count} rated`} />}
          <Row label="Declined" value={String(s.declined)} />
          <Row label="Unpaid or cancelled" value={String(s.unpaid)} />
          {s.needs_review > 0 && <Text style={st.warn}>{s.needs_review} payment(s) flagged for review. Contact support.</Text>}
        </>
      )}
      <Button title="Refer a shop" kind="ghost" onPress={() => router.push('/refer')} style={{ marginTop: 20 }} />
    </ScrollView>
  );
}

function Row({ label, value }: { label: string; value: string }) {
  return <View style={st.row}><Text style={st.label}>{label}</Text><Text style={st.value}>{value}</Text></View>;
}

const st = StyleSheet.create({
  wrap: { padding: 20, gap: 4 },
  mute: { color: colors.mute, textAlign: 'center' },
  big: { fontSize: 44, fontWeight: '700', textAlign: 'center', color: colors.ink, marginBottom: 16 },
  row: { flexDirection: 'row', justifyContent: 'space-between', paddingVertical: 12, borderBottomWidth: 1, borderBottomColor: colors.line },
  label: { color: colors.ink, fontSize: 16 },
  value: { color: colors.ink, fontSize: 16, fontWeight: '600' },
  err: { color: colors.bad, textAlign: 'center' },
  warn: { color: colors.warn, marginTop: 16, textAlign: 'center' },
});
