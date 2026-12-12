import { useCallback, useEffect, useState, type ReactNode } from 'react';
import { Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import type { AdminKyc, AdminOverview, AdminPayment, AdminShop, AdminTask, TapCase } from '../lib/api';
import { formatMinor } from '../lib/money';
import { useSession } from '../lib/session';
import { Button, Field, colors, form } from '../lib/ui';

/** Admin dashboard: every shop, ID check, payment, Tap case and internal to-do in one place.
 *  Only emails in TAPPAY_ADMIN_EMAILS can open it. Nothing here is visible to shops. */
type Tab = 'overview' | 'shops' | 'kyc' | 'payments' | 'tap' | 'tasks';

const TABS: { id: Tab; label: string }[] = [
  { id: 'overview', label: 'Overview' },
  { id: 'shops', label: 'Shops' },
  { id: 'kyc', label: 'KYC / ID checks' },
  { id: 'payments', label: 'Payments' },
  { id: 'tap', label: 'Tap cases' },
  { id: 'tasks', label: 'Tasks' },
];

export default function Admin() {
  const [tab, setTab] = useState<Tab>('overview');
  return (
    <ScrollView contentContainerStyle={[form.wrap, s.wrap]} keyboardShouldPersistTaps="handled">
      <ScrollView horizontal showsHorizontalScrollIndicator={false} style={{ flexGrow: 0 }} contentContainerStyle={s.tabRow}>
        {TABS.map((t) => (
          <Pressable key={t.id} accessibilityRole="tab" accessibilityState={{ selected: tab === t.id }} onPress={() => setTab(t.id)}
            style={[s.tab, tab === t.id && s.tabOn]}>
            <Text style={[s.tabText, tab === t.id && s.tabTextOn]}>{t.label}</Text>
          </Pressable>
        ))}
      </ScrollView>

      {tab === 'overview' && <Overview go={setTab} />}
      {tab === 'shops' && <Shops />}
      {tab === 'kyc' && <Kyc />}
      {tab === 'payments' && <Payments />}
      {tab === 'tap' && <TapPanel />}
      {tab === 'tasks' && <Tasks />}
    </ScrollView>
  );
}

/* ------------------------------------------------------------------------------------------------ */
/* Overview                                                                                          */
/* ------------------------------------------------------------------------------------------------ */

function Overview({ go }: { go: (t: Tab) => void }) {
  const { api } = useSession();
  const [ov, setOv] = useState<AdminOverview | null>(null);
  const [kyc, setKyc] = useState<{ pending: number; reviewed: number; rejected: number } | null>(null);
  const [tasks, setTasks] = useState<{ open: number; done: number } | null>(null);
  const [err, setErr] = useState('');

  useEffect(() => {
    let live = true;
    Promise.all([api!.adminOverview(), api!.adminKyc('all'), api!.adminTasks('all')])
      .then(([o, k, t]) => { if (!live) return; setOv(o); setKyc(k.counts); setTasks(t.counts); })
      .catch((e: any) => { if (live) setErr(e.message ?? 'Could not load'); });
    return () => { live = false; };
  }, [api]);

  if (err && !ov) return <Text style={form.err}>{err}</Text>;

  const totals: Record<string, { n: number; gross: number }> = {};
  ov?.days.forEach((d) => { const t = (totals[d.currency] ??= { n: 0, gross: 0 }); t.n += d.payments; t.gross += d.gross_minor; });

  return (
    <>
      {!!err && <Text style={form.err}>{err}</Text>}
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 10 }}>
        <Stat label="Active shops" value={String(ov?.shops ?? '–')} />
        <Stat label="Paused" value={String(ov?.suspended ?? '–')} />
        <Stat label="Payments to check" value={String(ov?.needs_review ?? '–')} warn={!!ov?.needs_review} />
        <Stat label="KYC waiting" value={String(kyc?.pending ?? '–')} warn={!!kyc?.pending} />
        <Stat label="Open tasks" value={String(tasks?.open ?? '–')} />
        <Stat label="Average rating" value={ov?.avg_rating ? ov.avg_rating.toFixed(1) : '–'} />
      </View>

      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
        <Button title="ID checks" kind="ghost" onPress={() => go('kyc')} style={s.jump} />
        <Button title="Payments" kind="ghost" onPress={() => go('payments')} style={s.jump} />
        <Button title="Tap cases" kind="ghost" onPress={() => go('tap')} style={s.jump} />
        <Button title="Tasks" kind="ghost" onPress={() => go('tasks')} style={s.jump} />
      </View>

      <Section title="Last 14 days">
        <View style={form.card}>
          {Object.keys(totals).length === 0 && <Text style={[form.mute, { paddingVertical: 14 }]}>No payments yet.</Text>}
          {Object.entries(totals).map(([cur, t], i, a) => (
            <Row key={cur} a={cur} b={`${t.n} payments`} c={formatMinor(t.gross, cur)} last={i === a.length - 1} />
          ))}
        </View>
      </Section>

      <Section title="What needs a person">
        <View style={form.card}>
          <Row a="Payments flagged for review" b="Look at the payment" c={String(ov?.needs_review ?? 0)} />
          <Row a="ID documents waiting" b="Approve or reject" c={String(kyc?.pending ?? 0)} />
          <Row a="Admin tasks open" b="Your team's to-dos" c={String(tasks?.open ?? 0)} last />
        </View>
      </Section>
    </>
  );
}

/* ------------------------------------------------------------------------------------------------ */
/* Shops                                                                                             */
/* ------------------------------------------------------------------------------------------------ */

function Shops() {
  const { api } = useSession();
  const [shops, setShops] = useState<AdminShop[]>([]);
  const [q, setQ] = useState('');
  const [err, setErr] = useState('');
  const [busy, setBusy] = useState('');

  const load = useCallback(async (query = '') => {
    try { setShops(await api!.adminMerchants(query)); setErr(''); }
    catch (e: any) { setErr(e.message ?? 'Could not load'); }
  }, [api]);

  useEffect(() => {
    let live = true;
    api!.adminMerchants('').then((r) => { if (live) setShops(r); }).catch((e: any) => { if (live) setErr(e.message ?? 'Could not load'); });
    return () => { live = false; };
  }, [api]);

  async function toggle(s: AdminShop) {
    setBusy(s.id);
    try { await api!.adminSetStatus(s.id, s.status === 'suspended' ? 'active' : 'suspended'); await load(q); }
    catch (e: any) { setErr(e.message ?? 'Could not change status'); }
    finally { setBusy(''); }
  }

  return (
    <>
      {!!err && <Text style={form.err}>{err}</Text>}
      <Field label="Search by name" value={q} onChangeText={(v) => { setQ(v); void load(v); }} placeholder="Type a shop name" />
      <View style={form.card}>
        {shops.length === 0 && <Text style={[form.mute, { paddingVertical: 14 }]}>No shops found.</Text>}
        {shops.map((s, i) => (
          <View key={s.id} style={[{ paddingVertical: 12, gap: 5 }, i < shops.length - 1 && { borderBottomWidth: 1, borderBottomColor: colors.line }]}>
            <View style={{ flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', gap: 10 }}>
              <Text style={{ fontWeight: '800', fontSize: 16, color: colors.ink, flexShrink: 1 }}>{s.name}</Text>
              <Pill text={s.status === 'suspended' ? 'Paused' : s.status === 'closed' ? 'Closed' : 'Active'}
                tone={s.status === 'suspended' || s.status === 'closed' ? colors.bad : colors.ok} bg={s.status === 'active' ? '#E7F3EE' : '#FBEAEA'} />
            </View>
            <Text style={form.mute}>{s.business_type ?? 'Business'} · {s.country} · payout: {s.payout ? `${s.payout === 'upi' ? 'UPI ID' : 'bank account'} (${s.payout_status})` : 'not added'}</Text>
            <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
              <Pill text={kycLabel(s)} tone={kycTone(s)} bg={kycBg(s)} />
              <Text style={form.mute}>Last 30 days: {s.last_30d_payments} payments · {formatMinor(s.last_30d_gross_minor, currencyFor(s.country))}</Text>
            </View>
            {s.status !== 'closed' && (
              <Pressable accessibilityRole="button" disabled={busy === s.id} onPress={() => toggle(s)} style={{ alignSelf: 'flex-start', paddingVertical: 6, opacity: busy === s.id ? 0.5 : 1 }}>
                <Text style={{ color: s.status === 'suspended' ? colors.brand : colors.bad, fontWeight: '700' }}>{s.status === 'suspended' ? 'Resume payments' : 'Pause payments'}</Text>
              </Pressable>
            )}
          </View>
        ))}
      </View>
      <Button title="Refresh" kind="ghost" onPress={() => load(q)} />
    </>
  );
}

/* ------------------------------------------------------------------------------------------------ */
/* KYC / ID checks                                                                                   */
/* ------------------------------------------------------------------------------------------------ */

function Kyc() {
  const { api } = useSession();
  const [all, setAll] = useState<AdminKyc[]>([]);
  const [counts, setCounts] = useState({ pending: 0, reviewed: 0, rejected: 0 });
  const [state, setState] = useState<'pending' | 'reviewed' | 'rejected' | 'all'>('pending');
  const [err, setErr] = useState('');

  useEffect(() => {
    let live = true;
    api!.adminKyc('all')
      .then((r) => { if (live) { setAll(r.data); setCounts(r.counts); } })
      .catch((e: any) => { if (live) setErr(e.message ?? 'Could not load'); });
    return () => { live = false; };
  }, [api]);

  const shown = state === 'all' ? all : all.filter((m) => kycState(m) === state);

  return (
    <>
      {!!err && <Text style={form.err}>{err}</Text>}
      <Text style={form.mute}>The ID photo is deleted after the check. Only the document type, the last four characters and the result are kept. Tap opens a case when a document needs a person.</Text>
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
        {(['pending', 'reviewed', 'rejected', 'all'] as const).map((st) => (
          <Chip key={st} label={`${st === 'all' ? 'All' : st[0].toUpperCase() + st.slice(1)}${st === 'all' ? ` (${all.length})` : ` (${counts[st]})`}`}
            on={state === st} onPress={() => setState(st)} />
        ))}
      </View>
      <View style={form.card}>
        {shown.length === 0 && <Text style={[form.mute, { paddingVertical: 14 }]}>{state === 'pending' ? 'Nothing waiting for an ID check.' : 'No shops here.'}</Text>}
        {shown.map((m, i) => (
          <View key={m.id} style={[{ paddingVertical: 12, gap: 4 }, i < shown.length - 1 && { borderBottomWidth: 1, borderBottomColor: colors.line }]}>
            <View style={{ flexDirection: 'row', justifyContent: 'space-between', gap: 10, alignItems: 'center' }}>
              <Text style={{ fontWeight: '800', fontSize: 16, color: colors.ink, flexShrink: 1 }}>{m.name}</Text>
              <Pill text={kycState(m) === 'pending' ? (m.kyc_doc ? 'Waiting' : 'No document') : kycState(m) === 'reviewed' ? 'Checked' : 'Rejected'}
                tone={kycTone(m)} bg={kycBg(m)} />
            </View>
            <Text style={form.mute}>{m.kyc_doc ? `${m.kyc_doc.toUpperCase()}${m.kyc_last4 ? ` ···· ${m.kyc_last4}` : ''}` : 'No document uploaded yet'} · payout {m.payout_status ?? 'not added'}</Text>
            <Text style={form.mute}>{m.business_type ?? 'Business'} · {m.country} · joined {shortDate(m.created_at)}</Text>
          </View>
        ))}
      </View>
    </>
  );
}

/* ------------------------------------------------------------------------------------------------ */
/* Payments                                                                                          */
/* ------------------------------------------------------------------------------------------------ */

const PAYMENT_FILTERS: { id: string; label: string }[] = [
  { id: 'all', label: 'All' },
  { id: 'needs_review', label: 'Needs review' },
  { id: 'captured', label: 'Captured' },
  { id: 'partially_refunded', label: 'Part refunded' },
  { id: 'refunded', label: 'Refunded' },
  { id: 'declined', label: 'Declined' },
  { id: 'cancelled', label: 'Cancelled' },
];

function Payments() {
  const { api } = useSession();
  const [rows, setRows] = useState<AdminPayment[]>([]);
  const [state, setState] = useState('all');
  const [q, setQ] = useState('');
  const [err, setErr] = useState('');

  const load = useCallback(async (st: string, query: string) => {
    try { setRows(await api!.adminPayments({ state: st, q: query })); setErr(''); }
    catch (e: any) { setErr(e.message ?? 'Could not load'); }
  }, [api]);

  useEffect(() => {
    let live = true;
    api!.adminPayments({}).then((r) => { if (live) setRows(r); }).catch((e: any) => { if (live) setErr(e.message ?? 'Could not load'); });
    return () => { live = false; };
  }, [api]);

  return (
    <>
      {!!err && <Text style={form.err}>{err}</Text>}
      <Field label="Search a payment or shop" value={q} onChangeText={(v) => { setQ(v); void load(state, v); }} placeholder="Payment id, reference or shop name" />
      <ScrollView horizontal showsHorizontalScrollIndicator={false} style={{ flexGrow: 0 }} contentContainerStyle={{ gap: 8 }}>
        {PAYMENT_FILTERS.map((f) => <Chip key={f.id} label={f.label} on={state === f.id} onPress={() => { setState(f.id); void load(f.id, q); }} />)}
      </ScrollView>
      <View style={form.card}>
        {rows.length === 0 && <Text style={[form.mute, { paddingVertical: 14 }]}>No payments here.</Text>}
        {rows.map((p, i) => (
          <View key={p.payment_id} style={[{ paddingVertical: 12, gap: 3 }, i < rows.length - 1 && { borderBottomWidth: 1, borderBottomColor: colors.line }]}>
            <View style={{ flexDirection: 'row', justifyContent: 'space-between', gap: 10 }}>
              <Text style={{ fontWeight: '800', color: colors.ink, flexShrink: 1 }}>{p.shop}</Text>
              <Text style={{ fontWeight: '800', color: colors.ink }}>{formatMinor(p.amount_minor, p.currency)}</Text>
            </View>
            <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
              <Pill text={p.needs_review ? 'Needs review' : stateLabel(p.state)} tone={p.needs_review ? '#8A5A00' : stateTone(p.state)}
                bg={p.needs_review ? '#FBF1DE' : '#EEF1F8'} />
              <Text style={form.mute}>{p.method.replace('_', ' ')} · {shortDateTime(p.created_at)}</Text>
            </View>
            {!!p.refunded_minor && <Text style={form.mute}>Refunded {formatMinor(p.refunded_minor, p.currency)}</Text>}
            <Text style={[form.mute, { fontSize: 12 }]}>{p.payment_id}</Text>
          </View>
        ))}
      </View>
    </>
  );
}

/* ------------------------------------------------------------------------------------------------ */
/* Tap, the audit agent                                                                              */
/* ------------------------------------------------------------------------------------------------ */

function TapPanel() {
  const { api } = useSession();
  const [cases, setCases] = useState<TapCase[]>([]);
  const [notes, setNotes] = useState<Record<string, string>>({});
  const [filter, setFilter] = useState<'pending_human' | 'approved' | 'rejected' | 'all'>('pending_human');
  const [msg, setMsg] = useState('');
  const [err, setErr] = useState('');
  const [busy, setBusy] = useState(false);

  const load = useCallback(async (status = filter) => {
    try { setCases(await api!.tapCases(status)); setErr(''); }
    catch (e: any) { setErr(e.message ?? 'Could not load Tap'); }
  }, [api, filter]);

  useEffect(() => {
    let live = true;
    api!.tapCases(filter).then((c) => { if (live) setCases(c); }).catch((e: any) => { if (live) setErr(e.message ?? 'Could not load Tap'); });
    return () => { live = false; };
  }, [api, filter]);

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
    <>
      <Text style={form.mute}>Tap checks payouts, ID documents and shops, then recommends. It never changes anything by itself. You decide.</Text>
      {!!msg && <Text style={form.ok}>{msg}</Text>}
      {!!err && <Text style={form.err}>{err}</Text>}
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8, alignItems: 'center' }}>
        {([['pending_human', 'Waiting'], ['approved', 'Approved'], ['rejected', 'Rejected'], ['all', 'All']] as const).map(([id, label]) => (
          <Chip key={id} label={label} on={filter === id} onPress={() => setFilter(id)} />
        ))}
      </View>
      <Button title="Run audit now" kind="ghost" onPress={run} busy={busy} />
      <View style={form.card}>
        {cases.length === 0 && <Text style={[form.mute, { paddingVertical: 14 }]}>{filter === 'pending_human' ? 'No cases waiting.' : 'No cases.'}</Text>}
        {cases.map((c, i) => (
          <View key={c.id} style={[{ paddingVertical: 12, gap: 6 }, i < cases.length - 1 && { borderBottomWidth: 1, borderBottomColor: colors.line }]}>
            <View style={{ flexDirection: 'row', justifyContent: 'space-between', gap: 10 }}>
              <Text style={{ fontWeight: '800', fontSize: 16, color: colors.ink, flexShrink: 1 }}>{c.shop}</Text>
              <Text style={{ fontWeight: '800', color: tone(c.risk) }}>{c.risk.toUpperCase()} risk</Text>
            </View>
            <Text style={form.mute}>{c.kind === 'payout_verify' ? 'Check payout details' : c.kind === 'document_check' ? 'Check ID document' : 'Shop audit'} · Tap suggests: {c.recommendation === 'escalate' ? 'look closely' : c.recommendation}{c.decider === 'rules+model' ? ' (with a second opinion)' : ''}</Text>
            {c.reasons.map((r, j) => <Text key={j} style={{ color: colors.ink }}>• {r}</Text>)}
            {c.status === 'pending_human' ? (
              <>
                <Field label="Your note (needed if you go against Tap)" value={notes[c.id] ?? ''} onChangeText={(v) => setNotes((n) => ({ ...n, [c.id]: v }))} />
                <View style={{ flexDirection: 'row', gap: 10 }}>
                  <View style={{ flex: 1 }}><Button title={c.kind === 'payout_verify' ? 'Approve payout' : c.kind === 'document_check' ? 'ID looks fine' : 'Keep active'} onPress={() => decide(c, 'approve')} /></View>
                  <View style={{ flex: 1 }}><Button title={c.kind === 'payout_verify' ? 'Reject payout' : c.kind === 'document_check' ? 'Reject ID' : 'Pause shop'} kind="ghost" onPress={() => decide(c, 'reject')} /></View>
                </View>
              </>
            ) : (
              <Text style={form.mute}>Decided{c.decided_by ? ` by ${c.decided_by}` : ''} · {c.status.replace('_', ' ')}</Text>
            )}
          </View>
        ))}
      </View>
    </>
  );
}

/* ------------------------------------------------------------------------------------------------ */
/* Tasks (platform-internal)                                                                         */
/* ------------------------------------------------------------------------------------------------ */

function Tasks() {
  const { api } = useSession();
  const [rows, setRows] = useState<AdminTask[]>([]);
  const [counts, setCounts] = useState({ open: 0, done: 0 });
  const [status, setStatus] = useState<'open' | 'done' | 'all'>('open');
  const [title, setTitle] = useState('');
  const [notes, setNotes] = useState('');
  const [due, setDue] = useState('');
  const [err, setErr] = useState('');
  const [msg, setMsg] = useState('');
  const [busy, setBusy] = useState(false);

  const load = useCallback(async (st = status) => {
    try { const r = await api!.adminTasks(st); setRows(r.data); setCounts(r.counts); setErr(''); }
    catch (e: any) { setErr(e.message ?? 'Could not load tasks'); }
  }, [api, status]);

  useEffect(() => {
    let live = true;
    api!.adminTasks(status)
      .then((r) => { if (live) { setRows(r.data); setCounts(r.counts); } })
      .catch((e: any) => { if (live) setErr(e.message ?? 'Could not load tasks'); });
    return () => { live = false; };
  }, [api, status]);

  async function add() {
    if (!title.trim()) { setErr('Give the task a title'); return; }
    if (due && !/^\d{4}-\d{2}-\d{2}$/.test(due)) { setErr('Use a due date like 2026-12-31'); return; }
    setBusy(true); setErr(''); setMsg('');
    try {
      await api!.adminTaskCreate({ title: title.trim(), notes: notes.trim() || undefined, due_date: due || undefined });
      setTitle(''); setNotes(''); setDue(''); setMsg('Task added.');
      await load(status);
    } catch (e: any) { setErr(e.message ?? 'Could not add the task'); }
    finally { setBusy(false); }
  }

  async function toggle(t: AdminTask) {
    setErr(''); setMsg('');
    try { await api!.adminTaskUpdate(t.id, { status: t.status === 'open' ? 'done' : 'open' }); await load(status); }
    catch (e: any) { setErr(e.message ?? 'Could not update the task'); }
  }

  async function remove(t: AdminTask) {
    setErr(''); setMsg('');
    try { await api!.adminTaskDelete(t.id); await load(status); }
    catch (e: any) { setErr(e.message ?? 'Could not delete the task'); }
  }

  return (
    <>
      <Text style={form.mute}>Internal to-dos for the admin team. Shops never see them.</Text>
      {!!msg && <Text style={form.ok}>{msg}</Text>}
      {!!err && <Text style={form.err}>{err}</Text>}

      <Section title="Add a task">
        <View style={[form.card, { paddingVertical: 16, gap: 12 }]}>
          <Field label="What needs doing" value={title} onChangeText={setTitle} placeholder="For example: call the shop about its GSTIN" maxLength={160} />
          <Field label="Notes (optional)" value={notes} onChangeText={setNotes} placeholder="Anything the team should know" maxLength={1000}
            multiline style={{ height: 88, paddingTop: 12, textAlignVertical: 'top' }} />
          <Field label="Due date (optional)" value={due} onChangeText={setDue} placeholder="2026-12-31" autoCapitalize="none" maxLength={10} />
          <Button title="Add task" onPress={add} busy={busy} disabled={!title.trim()} />
        </View>
      </Section>

      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
        {([['open', `Open (${counts.open})`], ['done', `Done (${counts.done})`], ['all', 'All']] as const).map(([id, label]) => (
          <Chip key={id} label={label} on={status === id} onPress={() => setStatus(id)} />
        ))}
      </View>

      <View style={form.card}>
        {rows.length === 0 && <Text style={[form.mute, { paddingVertical: 14 }]}>{status === 'open' ? 'No open tasks. Nice.' : 'Nothing here.'}</Text>}
        {rows.map((t, i) => {
          const late = !!t.due_date && t.status === 'open' && t.due_date < new Date().toISOString().slice(0, 10);
          return (
            <View key={t.id} style={[{ paddingVertical: 12, gap: 4 }, i < rows.length - 1 && { borderBottomWidth: 1, borderBottomColor: colors.line }]}>
              <View style={{ flexDirection: 'row', alignItems: 'flex-start', gap: 10 }}>
                <Pressable accessibilityRole="checkbox" accessibilityState={{ checked: t.status === 'done' }} accessibilityLabel={t.title}
                  onPress={() => toggle(t)} style={[s.check, t.status === 'done' && s.checkOn]}>
                  {t.status === 'done' && <Text style={s.checkMark}>✓</Text>}
                </Pressable>
                <View style={{ flex: 1, gap: 2 }}>
                  <Text style={{ fontWeight: '700', fontSize: 16, color: colors.ink, textDecorationLine: t.status === 'done' ? 'line-through' : 'none' }}>{t.title}</Text>
                  {!!t.notes && <Text style={form.mute}>{t.notes}</Text>}
                  <Text style={[form.mute, late && { color: colors.bad, fontWeight: '700' }]}>
                    {t.due_date ? `Due ${t.due_date}${late ? ' · overdue' : ''}` : `Added ${shortDate(t.created_at)}`}
                    {t.shop ? ` · ${t.shop}` : ''}
                  </Text>
                </View>
                <Pressable accessibilityRole="button" accessibilityLabel={`Delete ${t.title}`} onPress={() => remove(t)} style={{ padding: 6 }}>
                  <Text style={{ color: colors.mute, fontWeight: '800' }}>×</Text>
                </Pressable>
              </View>
            </View>
          );
        })}
      </View>
      <Button title="Refresh" kind="ghost" onPress={() => load(status)} />
    </>
  );
}

/* ------------------------------------------------------------------------------------------------ */
/* Small pieces                                                                                      */
/* ------------------------------------------------------------------------------------------------ */

function Section({ title, children }: { title: string; children: ReactNode }) {
  return <><Text style={form.section}>{title}</Text>{children}</>;
}

function Chip({ label, on, onPress }: { label: string; on: boolean; onPress: () => void }) {
  return (
    <Pressable accessibilityRole="button" accessibilityState={{ selected: on }} onPress={onPress} style={[s.chip, on && s.chipOn]}>
      <Text style={[s.chipText, on && { color: '#fff' }]}>{label}</Text>
    </Pressable>
  );
}

function Pill({ text, tone = colors.mute, bg = '#EEF1F8' }: { text: string; tone?: string; bg?: string }) {
  return <View style={[s.pill, { backgroundColor: bg }]}><Text style={[s.pillText, { color: tone }]}>{text}</Text></View>;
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

function kycState(m: AdminKyc | AdminShop) {
  return m.id_review === 'reviewed' ? 'reviewed' : m.id_review === 'rejected' ? 'rejected' : 'pending';
}
function kycLabel(m: AdminKyc | AdminShop) {
  const st = kycState(m);
  return st === 'reviewed' ? 'ID checked' : st === 'rejected' ? 'ID rejected' : m.kyc_doc ? 'ID waiting' : 'ID not added';
}
function kycTone(m: AdminKyc | AdminShop) {
  const st = kycState(m);
  return st === 'reviewed' ? colors.ok : st === 'rejected' ? colors.bad : '#8A5A00';
}
function kycBg(m: AdminKyc | AdminShop) {
  const st = kycState(m);
  return st === 'reviewed' ? '#E7F3EE' : st === 'rejected' ? '#FBEAEA' : '#FBF1DE';
}
function currencyFor(country: string) {
  return country === 'IN' ? 'INR' : country === 'AE' ? 'AED' : country === 'GB' ? 'GBP' : 'USD';
}
function stateLabel(st: string) {
  return st.replace('_', ' ');
}
function stateTone(st: string) {
  if (st === 'captured') return colors.ok;
  if (st === 'refunded' || st === 'partially_refunded') return '#8A5A00';
  if (st === 'declined' || st === 'cancelled') return colors.bad;
  return colors.mute;
}
function shortDate(iso: string) {
  return new Date(iso).toLocaleDateString(undefined, { day: '2-digit', month: 'short' });
}
function shortDateTime(iso: string) {
  return new Date(iso).toLocaleString(undefined, { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' });
}

const s = StyleSheet.create({
  wrap: { maxWidth: 900, alignSelf: 'center', width: '100%' },
  tabRow: { gap: 8, paddingVertical: 2 },
  tab: { paddingVertical: 9, paddingHorizontal: 14, borderRadius: 999, borderWidth: 1, borderColor: colors.line, backgroundColor: '#fff' },
  tabOn: { backgroundColor: colors.ink, borderColor: colors.ink },
  tabText: { fontWeight: '700', color: colors.ink, fontSize: 14 },
  tabTextOn: { color: '#fff' },
  jump: { flexGrow: 1, flexBasis: 130, minHeight: 46 },
  chip: { paddingVertical: 9, paddingHorizontal: 14, borderRadius: 999, borderWidth: 1, borderColor: colors.line, backgroundColor: '#fff' },
  chipOn: { backgroundColor: colors.ink, borderColor: colors.ink },
  chipText: { fontWeight: '600', color: colors.ink, fontSize: 14 },
  pill: { paddingVertical: 3, paddingHorizontal: 9, borderRadius: 999 },
  pillText: { fontWeight: '800', fontSize: 12 },
  check: { width: 26, height: 26, borderRadius: 8, borderWidth: 2, borderColor: colors.line, alignItems: 'center', justifyContent: 'center', marginTop: 1 },
  checkOn: { backgroundColor: colors.ok, borderColor: colors.ok },
  checkMark: { color: '#fff', fontWeight: '900', fontSize: 15, lineHeight: 18 },
});
