import { useCallback, useEffect, useState } from 'react';
import { Pressable, ScrollView, Text, View } from 'react-native';
import type { AdminOverview, AdminReview, AdminShop, TapCase } from '../lib/api';
import { formatMinor } from '../lib/money';
import { useSession } from '../lib/session';
import { Button, Field, colors, form } from '../lib/ui';

/** Admin dashboard: every shop, driver and mall in one place. Only emails in TAPPAY_ADMIN_EMAILS can open it. */
export default function Admin() {
  const { api } = useSession();
  const [ov, setOv] = useState<AdminOverview | null>(null);
  const [shops, setShops] = useState<AdminShop[]>([]);
  const [review, setReview] = useState<AdminReview[]>([]);
  const [q, setQ] = useState('');
  const [err, setErr] = useState('');

  const load = useCallback(async (query = '') => {
    try {
      const [o, s, r] = await Promise.all([api!.adminOverview(), api!.adminMerchants(query), api!.adminReview()]);
      setOv(o); setShops(s); setReview(r); setErr('');
    } catch (e: any) { setErr(e.message ?? 'Could not load'); }
  }, [api]);
  useEffect(() => {
    let live = true;
    Promise.all([api!.adminOverview(), api!.adminMerchants(''), api!.adminReview()])
      .then(([o, s, r]) => { if (live) { setOv(o); setShops(s); setReview(r); } })
      .catch((e: any) => { if (live) setErr(e.message ?? 'Could not load'); });
    return () => { live = false; };
  }, [api]);

  async function toggle(s: AdminShop) {
    try { await api!.adminSetStatus(s.id, s.status === 'suspended' ? 'active' : 'suspended'); await load(q); }
    catch (e: any) { setErr(e.message ?? 'Could not change status'); }
  }

  const totals: Record<string, { n: number; gross: number }> = {};
  ov?.days.forEach((d) => { const t = (totals[d.currency] ??= { n: 0, gross: 0 }); t.n += d.payments; t.gross += d.gross_minor; });

  if (err && !ov) return <View style={form.wrap}><Text style={form.err}>{err}</Text></View>;
  return (
    <ScrollView contentContainerStyle={[form.wrap, { maxWidth: 900, alignSelf: 'center', width: '100%' }]} keyboardShouldPersistTaps="handled">
      {!!err && <Text style={form.err}>{err}</Text>}
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 10 }}>
        <Stat label="Active shops" value={String(ov?.shops ?? '–')} />
        <Stat label="Paused" value={String(ov?.suspended ?? '–')} />
        <Stat label="Need a check" value={String(ov?.needs_review ?? '–')} warn={!!ov?.needs_review} />
        <Stat label="Average rating" value={ov?.avg_rating ? ov.avg_rating.toFixed(1) : '–'} />
      </View>
      <TapPanel />
      <Text style={form.section}>Last 14 days</Text>
      <View style={form.card}>
        {Object.keys(totals).length === 0 && <Text style={[form.mute, { paddingVertical: 14 }]}>No payments yet.</Text>}
        {Object.entries(totals).map(([cur, t], i, a) => (
          <Row key={cur} a={cur} b={`${t.n} payments`} c={formatMinor(t.gross, cur)} last={i === a.length - 1} />
        ))}
      </View>

      <Text style={form.section}>Payments that need a check</Text>
      <View style={form.card}>
        {review.length === 0 && <Text style={[form.mute, { paddingVertical: 14 }]}>Nothing waiting.</Text>}
        {review.map((r, i) => <Row key={r.payment_id} a={r.shop} b={new Date(r.created_at).toLocaleDateString()} c={formatMinor(r.amount_minor, r.currency)} last={i === review.length - 1} />)}
      </View>

      <Text style={form.section}>Shops, drivers and malls</Text>
      <Field label="Search by name" value={q} onChangeText={(v) => { setQ(v); void load(v); }} placeholder="Type a name" />
      <View style={form.card}>
        {shops.map((s, i) => (
          <View key={s.id} style={[{ paddingVertical: 12, gap: 4 }, i < shops.length - 1 && { borderBottomWidth: 1, borderBottomColor: colors.line }]}>
            <View style={{ flexDirection: 'row', justifyContent: 'space-between', gap: 10 }}>
              <Text style={{ fontWeight: '800', fontSize: 16, color: colors.ink, flexShrink: 1 }}>{s.name}</Text>
              <Text style={{ fontWeight: '700', color: s.status === 'suspended' ? colors.bad : colors.ok }}>{s.status === 'suspended' ? 'Paused' : s.status === 'closed' ? 'Closed' : 'Active'}</Text>
            </View>
            <Text style={form.mute}>{s.business_type ?? 'Business'} · {s.country} · payout: {s.payout ? `${s.payout === 'upi' ? 'UPI ID' : 'bank account'} (${s.payout_status})` : 'not added'}</Text>
            <Text style={form.mute}>Last 30 days: {s.last_30d_payments} payments · {formatMinor(s.last_30d_gross_minor, s.country === 'IN' ? 'INR' : s.country === 'AE' ? 'AED' : 'USD')}</Text>
            {s.status !== 'closed' && (
              <Pressable accessibilityRole="button" onPress={() => toggle(s)} style={{ alignSelf: 'flex-start', paddingVertical: 6 }}>
                <Text style={{ color: s.status === 'suspended' ? colors.brand : colors.bad, fontWeight: '700' }}>{s.status === 'suspended' ? 'Resume payments' : 'Pause payments'}</Text>
              </Pressable>
            )}
          </View>
        ))}
        {shops.length === 0 && <Text style={[form.mute, { paddingVertical: 14 }]}>No shops found.</Text>}
      </View>
      <Button title="Refresh" kind="ghost" onPress={() => load(q)} />
    </ScrollView>
  );
}

/** Tap, the audit agent. It reads the numbers and recommends; nothing changes until a person here decides. */
function TapPanel() {
  const { api } = useSession();
  const [cases, setCases] = useState<TapCase[]>([]);
  const [notes, setNotes] = useState<Record<string, string>>({});
  const [msg, setMsg] = useState('');
  const [err, setErr] = useState('');
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try { setCases(await api!.tapCases()); } catch (e: any) { setErr(e.message ?? 'Could not load Tap'); }
  }, [api]);
  useEffect(() => {
    let live = true;
    api!.tapCases().then((c) => { if (live) setCases(c); }).catch((e: any) => { if (live) setErr(e.message ?? 'Could not load Tap'); });
    return () => { live = false; };
  }, [api]);

  async function run() {
    setBusy(true); setErr(''); setMsg('');
    try { const r = await api!.tapRun(); setMsg(r.opened ? `Tap opened ${r.opened} new case${r.opened === 1 ? '' : 's'}.` : 'Tap found nothing new.'); await load(); }
    catch (e: any) { setErr(e.message ?? 'Could not run the audit'); } finally { setBusy(false); }
  }
  async function decide(c: TapCase, decision: 'approve' | 'reject') {
    setErr(''); setMsg('');
    try { await api!.tapDecide(c.id, decision, notes[c.id] ?? ''); setMsg(decision === 'approve' ? 'Approved.' : 'Rejected.'); await load(); }
    catch (e: any) { setErr(e.message ?? 'Could not save your decision'); await load(); }
  }
  const tone = (r: string) => (r === 'high' ? colors.bad : r === 'medium' ? '#B7791F' : colors.ok);

  return (
    <View style={{ gap: 8 }}>
      <Text style={form.section}>Tap agent: needs your approval</Text>
      <Text style={form.mute}>Tap checks payouts and shops and gives a recommendation. It never changes anything by itself. You decide.</Text>
      {!!msg && <Text style={form.ok}>{msg}</Text>}
      {!!err && <Text style={form.err}>{err}</Text>}
      <Button title="Run audit now" kind="ghost" onPress={run} busy={busy} />
      <View style={form.card}>
        {cases.length === 0 && <Text style={[form.mute, { paddingVertical: 14 }]}>No cases waiting.</Text>}
        {cases.map((c, i) => (
          <View key={c.id} style={[{ paddingVertical: 12, gap: 6 }, i < cases.length - 1 && { borderBottomWidth: 1, borderBottomColor: colors.line }]}>
            <View style={{ flexDirection: 'row', justifyContent: 'space-between', gap: 10 }}>
              <Text style={{ fontWeight: '800', fontSize: 16, color: colors.ink, flexShrink: 1 }}>{c.shop}</Text>
              <Text style={{ fontWeight: '800', color: tone(c.risk) }}>{c.risk.toUpperCase()} risk</Text>
            </View>
            <Text style={form.mute}>{c.kind === 'payout_verify' ? 'Check payout details' : c.kind === 'document_check' ? 'Check ID document' : 'Shop audit'} · Tap suggests: {c.recommendation === 'escalate' ? 'look closely' : c.recommendation}{c.decider === 'rules+model' ? ' (with a second opinion)' : ''}</Text>
            {c.reasons.map((r, j) => <Text key={j} style={{ color: colors.ink }}>• {r}</Text>)}
            <Field label="Your note (needed if you go against Tap)" value={notes[c.id] ?? ''} onChangeText={(v) => setNotes((n) => ({ ...n, [c.id]: v }))} />
            <View style={{ flexDirection: 'row', gap: 10 }}>
              <View style={{ flex: 1 }}><Button title={c.kind === 'payout_verify' ? 'Approve payout' : c.kind === 'document_check' ? 'ID looks fine' : 'Keep active'} onPress={() => decide(c, 'approve')} /></View>
              <View style={{ flex: 1 }}><Button title={c.kind === 'payout_verify' ? 'Reject payout' : c.kind === 'document_check' ? 'Reject ID' : 'Pause shop'} kind="ghost" onPress={() => decide(c, 'reject')} /></View>
            </View>
          </View>
        ))}
      </View>
    </View>
  );
}

function Stat({ label, value, warn }: { label: string; value: string; warn?: boolean }) {
  return (
    <View style={[form.card, { flexGrow: 1, flexBasis: 140, paddingVertical: 14 }]}>
      <Text style={form.mute}>{label}</Text>
      <Text style={{ fontSize: 30, fontWeight: '800', color: warn ? colors.bad : colors.ink }}>{value}</Text>
    </View>
  );
}
function Row({ a, b, c, last }: { a: string; b: string; c: string; last?: boolean }) {
  return (
    <View style={[{ flexDirection: 'row', justifyContent: 'space-between', gap: 10, paddingVertical: 12 }, !last && { borderBottomWidth: 1, borderBottomColor: colors.line }]}>
      <Text style={{ color: colors.ink, fontWeight: '700', flexShrink: 1 }}>{a}</Text>
      <Text style={form.mute}>{b}</Text>
      <Text style={{ color: colors.ink, fontWeight: '800' }}>{c}</Text>
    </View>
  );
}
