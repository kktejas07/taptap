import { router } from 'expo-router';
import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react';
import { Pressable, ScrollView, StyleSheet, Text, View, useWindowDimensions, type ScrollViewInstance } from 'react-native';
import { useToast } from '../lib/toast';
import type { AdminKyc, AdminOverview, AdminPayment, AdminShop, FaceNumbers, GatewayStatus, TapCase } from '../lib/api';
import { formatMinor } from '../lib/money';
import { useSession } from '../lib/session';
import { Button, Field, Toggle, colors, form } from '../lib/ui';

/** Admin dashboard: every shop, ID check, payment and Tap case in one place.
 *  Only emails in TAPPAY_ADMIN_EMAILS can open it. Nothing here is visible to shops. */
type Tab = 'overview' | 'shops' | 'kyc' | 'payments' | 'tap' | 'gateways';

const TABS: { id: Tab; label: string }[] = [
  { id: 'overview', label: 'Overview' },
  { id: 'shops', label: 'Shops' },
  { id: 'kyc', label: 'ID checks' },
  { id: 'payments', label: 'Payments' },
  { id: 'tap', label: 'Tap cases' },
  { id: 'gateways', label: 'Gateways' },
];

export default function Admin() {
  const { api, signOut } = useSession();
  const { width } = useWindowDimensions();
  const compact = width < 640;
  const [tab, setTab] = useState<Tab>('overview');
  const scroll = useRef<ScrollViewInstance>(null);
  const choose = (next: Tab) => {
    setTab(next);
    scroll.current?.scrollTo({ y: 0, animated: false });
  };
  const leave = async () => {
    try { await api?.logout(); } catch { /* sign out locally anyway */ }
    await signOut();
    router.replace('/');
  };
  return (
    <ScrollView ref={scroll} contentContainerStyle={[form.wrap, s.wrap]} keyboardShouldPersistTaps="handled">
      <View style={s.bar}>
        <Text accessibilityRole="link" onPress={() => { if (router.canGoBack()) router.back(); else router.replace('/'); }} style={s.barLink}>‹ Back to app</Text>
        <Text accessibilityRole="link" onPress={leave} style={[s.barLink, { color: colors.bad }]}>Sign out</Text>
      </View>
      <View style={s.tabRow}>
        {TABS.map((t) => (
          <Pressable key={t.id} accessibilityRole="tab" accessibilityState={{ selected: tab === t.id }} onPress={() => choose(t.id)}
            style={[s.tab, compact && s.tabCompact, tab === t.id && s.tabOn]}>
            <Text style={[s.tabText, tab === t.id && s.tabTextOn]}>{t.label}</Text>
          </Pressable>
        ))}
      </View>

      {tab === 'overview' && <Overview />}
      {tab === 'shops' && <Shops />}
      {tab === 'kyc' && <Kyc />}
      {tab === 'payments' && <Payments />}
      {tab === 'tap' && <TapPanel />}
      {tab === 'gateways' && <Gateways />}
    </ScrollView>
  );
}

/* ------------------------------------------------------------------------------------------------ */
/* Overview                                                                                          */
/* ------------------------------------------------------------------------------------------------ */

function Overview() {
  const { api } = useSession();
  const [ov, setOv] = useState<AdminOverview | null>(null);
  const [kyc, setKyc] = useState<{ pending: number; reviewed: number; rejected: number } | null>(null);
  const [recent, setRecent] = useState<AdminPayment[]>([]);
  const [err, setErr] = useState('');

  useEffect(() => {
    let live = true;
    Promise.all([api!.adminOverview(), api!.adminKyc('all'), api!.adminPayments({})])
      .then(([o, k, pay]) => { if (!live) return; setOv(o); setKyc(k.counts); setRecent(pay.slice(0, 5)); })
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
        <Stat label="Average rating" value={ov?.avg_rating ? ov.avg_rating.toFixed(1) : '–'} />
      </View>

      <Section title="Last 14 days">
        <View style={form.card}>
          {Object.keys(totals).length === 0 && <Text style={[form.mute, { paddingVertical: 14 }]}>No payments yet.</Text>}
          {Object.entries(totals).map(([cur, t], i, a) => (
            <Row key={cur} a={cur} b={`${t.n} payments`} c={formatMinor(t.gross, cur)} last={i === a.length - 1} />
          ))}
        </View>
      </Section>

      <Section title="Latest payments">
        <View style={form.card}>
          {recent.length === 0 && <Text style={[form.mute, { paddingVertical: 14 }]}>No payments yet.</Text>}
          {recent.map((p, i) => (
            <View key={p.payment_id} style={[{
              flexDirection: 'row', alignItems: 'center', gap: 12, paddingVertical: 12,
            }, i < recent.length - 1 && { borderBottomWidth: 1, borderBottomColor: colors.line }]}>
              <View style={{ flex: 1 }}>
                <Text style={{ fontWeight: '700', color: colors.ink }}>{p.shop}</Text>
                <Text style={form.mute}>{stateLabel(p.state)} · {shortDateTime(p.created_at)}</Text>
              </View>
              <Text style={{ fontWeight: '800', color: colors.ink }}>{formatMinor(p.amount_minor, p.currency)}</Text>
            </View>
          ))}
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
  const toast = useToast();
  const [shops, setShops] = useState<AdminShop[]>([]);
  const [q, setQ] = useState('');
  const [busy, setBusy] = useState('');
  const [codes, setCodes] = useState<Record<string, string>>({});

  const load = useCallback(async (query = '') => {
    try { setShops(await api!.adminMerchants(query)); }
    catch (e: any) { toast(e.message ?? 'Could not load'); }
  }, [api, toast]);

  useEffect(() => {
    let live = true;
    api!.adminMerchants('').then((r) => { if (live) setShops(r); })
      .catch((e: any) => { if (live) { toast(e.message ?? 'Could not load'); } });
    return () => { live = false; };
  }, [api, toast]);

  async function toggle(shop: AdminShop) {
    setBusy(shop.id);
    try {
      await api!.adminSetStatus(shop.id, shop.status === 'suspended' ? 'active' : 'suspended');
      toast(shop.status === 'suspended' ? `${shop.name} can take payments again` : `${shop.name} is paused`, 'ok');
      await load(q);
    }
    catch (e: any) { toast(e.message ?? 'Could not change status'); }
    finally { setBusy(''); }
  }

  async function shopCode(shop: AdminShop) {
    setBusy(shop.id);
    try {
      const r = await api!.adminJoinCode(shop.id);
      setCodes((c) => ({ ...c, [shop.id]: r.code }));
    } catch (e: any) { toast(e.message ?? 'Could not make a shop code'); }
    finally { setBusy(''); }
  }

  return (
    <>
      <Field label="Search by name" value={q} onChangeText={(v) => { setQ(v); void load(v); }} placeholder="Type a shop name" />
      <Text style={form.mute}>A shop code lets a staff phone join the shop. It works once and lasts 10 minutes.</Text>
      <View style={form.card}>
        {shops.length === 0 && <Text style={[form.mute, { paddingVertical: 14 }]}>No shops found.</Text>}
        {shops.map((shop, i) => (
          <View key={shop.id} style={[{ paddingVertical: 12, gap: 5 }, i < shops.length - 1 && { borderBottomWidth: 1, borderBottomColor: colors.line }]}>
            <View style={{ flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', gap: 10 }}>
              <Text style={{ fontWeight: '800', fontSize: 16, color: colors.ink, flexShrink: 1 }}>{shop.name}</Text>
              <Pill text={shop.status === 'suspended' ? 'Paused' : shop.status === 'closed' ? 'Closed' : 'Active'}
                tone={shop.status === 'suspended' || shop.status === 'closed' ? colors.bad : colors.ok} bg={shop.status === 'active' ? '#E7F3EE' : '#FBEAEA'} />
            </View>
            <Text style={form.mute}>{shop.business_type ?? 'Business'} · {shop.country} · payout: {shop.payout ? `${shop.payout === 'upi' ? 'UPI ID' : 'bank account'} (${shop.payout_status})` : 'not added'}</Text>
            <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
              <Pill text={kycLabel(shop)} tone={kycTone(shop)} bg={kycBg(shop)} />
              <Text style={form.mute}>Last 30 days: {shop.last_30d_payments} payments · {formatMinor(shop.last_30d_gross_minor, currencyFor(shop.country))}</Text>
            </View>
            <Text selectable style={[form.mute, { fontSize: 12 }]}>{shop.id} · referral {shop.referral_code}</Text>

            {codes[shop.id] ? (
              <View style={s.codeBox}>
                <Text selectable style={s.codeText}>{codes[shop.id].slice(0, 3)} {codes[shop.id].slice(3)}</Text>
                <Text style={s.codeHint}>On the staff phone: Join a shop with a code. Valid 10 minutes, one use.</Text>
              </View>
            ) : null}

            <View style={{ flexDirection: 'row', alignItems: 'center', gap: 18, flexWrap: 'wrap' }}>
              <Pressable accessibilityRole="button" disabled={busy === shop.id} onPress={() => shopCode(shop)}
                style={{ paddingVertical: 6, opacity: busy === shop.id ? 0.5 : 1 }}>
                <Text style={{ color: colors.brand, fontWeight: '700' }}>{codes[shop.id] ? 'Make a new shop code' : 'Show shop code'}</Text>
              </Pressable>
              {shop.status !== 'closed' && (
                <Pressable accessibilityRole="button" disabled={busy === shop.id} onPress={() => toggle(shop)} style={{ paddingVertical: 6, opacity: busy === shop.id ? 0.5 : 1 }}>
                  <Text style={{ color: shop.status === 'suspended' ? colors.brand : colors.bad, fontWeight: '700' }}>{shop.status === 'suspended' ? 'Resume payments' : 'Pause payments'}</Text>
                </Pressable>
              )}
            </View>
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
  const toast = useToast();
  const [all, setAll] = useState<AdminKyc[]>([]);
  const [counts, setCounts] = useState({ pending: 0, reviewed: 0, rejected: 0 });
  const [state, setState] = useState<'pending' | 'reviewed' | 'rejected' | 'all'>('pending');

  useEffect(() => {
    let live = true;
    api!.adminKyc('all')
      .then((r) => { if (live) { setAll(r.data); setCounts(r.counts); } })
      .catch((e: any) => { if (live) { toast(e.message ?? 'Could not load'); } });
    return () => { live = false; };
  }, [api, toast]);

  const shown = state === 'all' ? all : all.filter((m) => kycState(m) === state);

  return (
    <>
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
  const toast = useToast();
  const [rows, setRows] = useState<AdminPayment[]>([]);
  const [state, setState] = useState('all');
  const [q, setQ] = useState('');

  const load = useCallback(async (st: string, query: string) => {
    try { setRows(await api!.adminPayments({ state: st, q: query })); }
    catch (e: any) { toast(e.message ?? 'Could not load'); }
  }, [api, toast]);

  useEffect(() => {
    let live = true;
    api!.adminPayments({}).then((r) => { if (live) setRows(r); })
      .catch((e: any) => { if (live) { toast(e.message ?? 'Could not load'); } });
    return () => { live = false; };
  }, [api, toast]);

  return (
    <>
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
  const toast = useToast();
  const [cases, setCases] = useState<TapCase[]>([]);
  const [notes, setNotes] = useState<Record<string, string>>({});
  const [filter, setFilter] = useState<'pending_human' | 'approved' | 'rejected' | 'all'>('pending_human');
  const [busy, setBusy] = useState(false);

  const load = useCallback(async (status = filter) => {
    try { setCases(await api!.tapCases(status)); }
    catch (e: any) { toast(e.message ?? 'Could not load Tap'); }
  }, [api, filter, toast]);

  useEffect(() => {
    let live = true;
    api!.tapCases(filter).then((c) => { if (live) setCases(c); })
      .catch((e: any) => { if (live) { toast(e.message ?? 'Could not load Tap'); } });
    return () => { live = false; };
  }, [api, filter, toast]);

  async function run() {
    setBusy(true);
    try {
      const r = await api!.tapRun();
      toast(r.opened ? `Tap opened ${r.opened} new case${r.opened === 1 ? '' : 's'}.` : 'Tap found nothing new.', 'ok');
      await load();
    }
    catch (e: any) { toast(e.message ?? 'Could not run the audit'); } finally { setBusy(false); }
  }
  async function decide(c: TapCase, decision: 'approve' | 'reject') {
    try {
      await api!.tapDecide(c.id, decision, notes[c.id] ?? '');
      toast(decision === 'approve' ? 'Approved.' : 'Rejected.', 'ok');
      await load();
    } catch (e: any) {
      const m = e.message ?? 'Could not save your decision';
      toast(m);
      await load();
    }
  }
  const tone = (r: string) => (r === 'high' ? colors.bad : r === 'medium' ? '#B7791F' : colors.ok);

  return (
    <>
      <Text style={form.mute}>Tap checks payouts, ID documents, faces and shops, then recommends. It never changes anything by itself. You decide.</Text>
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
            <Text style={form.mute}>{c.kind === 'payout_verify' ? 'Check payout details' : c.kind === 'document_check' ? 'Check ID document' : c.kind === 'face_check' ? 'Face check' : 'Shop audit'} · Tap suggests: {c.recommendation === 'escalate' ? 'look closely' : c.recommendation}{c.decider === 'rules+model' ? ' (with a second opinion)' : ''}</Text>
            {c.reasons.map((r, j) => <Text key={j} style={{ color: colors.ink }}>• {r}</Text>)}
            {c.kind === 'face_check' && <FaceDetails f={c.features as FaceNumbers} />}
            {c.status === 'pending_human' ? (
              <>
                <Field label="Your note (needed if you go against Tap)" value={notes[c.id] ?? ''} onChangeText={(v) => setNotes((n) => ({ ...n, [c.id]: v }))} />
                <View style={{ flexDirection: 'row', gap: 10 }}>
                  <View style={{ flex: 1 }}><Button title={c.kind === 'payout_verify' ? 'Approve payout' : c.kind === 'document_check' ? 'ID looks fine' : c.kind === 'face_check' ? 'Face looks fine' : 'Keep active'} onPress={() => decide(c, 'approve')} /></View>
                  <View style={{ flex: 1 }}><Button title={c.kind === 'payout_verify' ? 'Reject payout' : c.kind === 'document_check' ? 'Reject ID' : c.kind === 'face_check' ? 'Reject face' : 'Pause shop'} kind="ghost" onPress={() => decide(c, 'reject')} /></View>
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
/* Gateways: Razorpay/Stripe keys (superadmin only)                                                   */
/* ------------------------------------------------------------------------------------------------ */

const SECRET_MASK = '••••••••••••••••';

function Gateways() {
  const { api } = useSession();
  const toast = useToast();
  const [st, setSt] = useState<GatewayStatus | null>(null);
  const [busy, setBusy] = useState('');
  const [rz, setRz] = useState({ key_id: '', key_secret: '', webhook_secret: '', pos_device_id: '', pos_store_id: '', pos_enabled: false });
  const [sp, setSp] = useState({ secret_key: '', webhook_secret: '' });
  const [al, setAl] = useState({ email_enabled: true, sms_enabled: true, whatsapp_enabled: true, push_enabled: true });
  const [dirty, setDirty] = useState<Record<string, boolean>>({});
  const [editing, setEditing] = useState<Record<string, boolean>>({});
  const [revealed, setRevealed] = useState<Record<string, boolean>>({});
  const [revealBusy, setRevealBusy] = useState<Record<string, boolean>>({});

  const applyStatus = useCallback((r: GatewayStatus) => {
    setSt(r);
    setRz({
      key_id: r.razorpay.key_id ?? '',
      key_secret: '',
      webhook_secret: '',
      pos_device_id: r.razorpay.pos_device_id ?? '',
      pos_store_id: r.razorpay.pos_store_id ?? '',
      pos_enabled: r.razorpay.pos_enabled,
    });
    setSp({ secret_key: '', webhook_secret: '' });
    setAl({
      email_enabled: r.alerts.email_enabled,
      sms_enabled: r.alerts.sms_enabled,
      whatsapp_enabled: r.alerts.whatsapp_enabled,
      push_enabled: r.alerts.push_enabled,
    });
    setDirty({});
    setEditing({});
    setRevealed({});
  }, []);

  useEffect(() => {
    let live = true;
    api!.adminGateways().then((r) => { if (live) applyStatus(r); })
      .catch((e: any) => { if (live) toast(e.message ?? 'Could not load gateways'); });
    return () => { live = false; };
  }, [api, applyStatus, toast]);

  function rawSecret(provider: 'razorpay' | 'stripe', field: 'key_secret' | 'webhook_secret' | 'secret_key') {
    if (provider === 'razorpay') return field === 'key_secret' ? rz.key_secret : field === 'webhook_secret' ? rz.webhook_secret : '';
    return field === 'secret_key' ? sp.secret_key : field === 'webhook_secret' ? sp.webhook_secret : '';
  }

  async function toggleSecret(
    provider: 'razorpay' | 'stripe',
    field: 'key_secret' | 'webhook_secret' | 'secret_key',
    isSaved: boolean,
    nextOpen: boolean,
  ) {
    const k = `${provider}.${field}`;
    if (!nextOpen) {
      setRevealed((v) => ({ ...v, [k]: false }));
      return;
    }
    const current = rawSecret(provider, field);
    // If the user already typed or previously fetched the value, reveal immediately.
    if (current || !isSaved || dirty[k]) {
      setRevealed((v) => ({ ...v, [k]: true }));
      return;
    }
    setRevealBusy((v) => ({ ...v, [k]: true }));
    try {
      const { value } = await api!.adminRevealGatewaySecret(provider, field);
      if (provider === 'razorpay') setRz((prev) => ({ ...prev, [field]: value }));
      else setSp((prev) => ({ ...prev, [field]: value }));
      setRevealed((v) => ({ ...v, [k]: true }));
    } catch (e: any) {
      toast(e.message ?? 'Could not reveal secret');
    } finally {
      setRevealBusy((v) => ({ ...v, [k]: false }));
    }
  }

  function secretValue(provider: 'razorpay' | 'stripe', field: 'key_secret' | 'webhook_secret' | 'secret_key', isSaved: boolean) {
    const k = `${provider}.${field}`;
    const raw = rawSecret(provider, field);
    if (raw) return raw;
    if (isSaved && !dirty[k] && !editing[k] && !revealed[k]) return SECRET_MASK;
    return '';
  }

  function secretPlaceholder(provider: 'razorpay' | 'stripe', field: 'key_secret' | 'webhook_secret' | 'secret_key', isSaved: boolean) {
    const k = `${provider}.${field}`;
    if (isSaved && editing[k]) return 'Enter new value (leave blank to keep)';
    return isSaved ? 'Saved — click eye to view' : 'Not set';
  }

  async function saveRazorpay(clear = false) {
    setBusy('razorpay');
    try {
      let body: Record<string, unknown>;
      if (clear) {
        body = { key_id: '', key_secret: '', webhook_secret: '', pos_device_id: '', pos_store_id: '' };
      } else {
        body = { pos_enabled: rz.pos_enabled };
        if (dirty['razorpay.key_id'] || (!st?.razorpay.key_id && rz.key_id)) body.key_id = rz.key_id;
        if (dirty['razorpay.pos_device_id'] || (!st?.razorpay.pos_device_id && rz.pos_device_id)) body.pos_device_id = rz.pos_device_id;
        if (dirty['razorpay.pos_store_id'] || (!st?.razorpay.pos_store_id && rz.pos_store_id)) body.pos_store_id = rz.pos_store_id;
        if (dirty['razorpay.key_secret'] && rz.key_secret !== SECRET_MASK) body.key_secret = rz.key_secret;
        if (dirty['razorpay.webhook_secret'] && rz.webhook_secret !== SECRET_MASK) body.webhook_secret = rz.webhook_secret;
      }
      applyStatus(await api!.adminSaveRazorpay(body));
      toast(clear ? 'Saved Razorpay keys cleared. Environment values apply again.' : 'Razorpay keys saved.', 'ok');
    } catch (e: any) { toast(e.message ?? 'Could not save Razorpay keys'); } finally { setBusy(''); }
  }

  async function saveStripe(clear = false) {
    setBusy('stripe');
    try {
      let body: Record<string, unknown>;
      if (clear) {
        body = { secret_key: '', webhook_secret: '' };
      } else {
        body = {};
        if (dirty['stripe.secret_key'] && sp.secret_key !== SECRET_MASK) body.secret_key = sp.secret_key;
        if (dirty['stripe.webhook_secret'] && sp.webhook_secret !== SECRET_MASK) body.webhook_secret = sp.webhook_secret;
      }
      applyStatus(await api!.adminSaveStripe(body));
      toast(clear ? 'Saved Stripe keys cleared. Environment values apply again.' : 'Stripe keys saved.', 'ok');
    } catch (e: any) { toast(e.message ?? 'Could not save Stripe keys'); } finally { setBusy(''); }
  }

  async function saveAlerts() {
    setBusy('alerts');
    try {
      const r = await api!.adminSaveAlerts({ ...al });
      setSt(r); setAl({ email_enabled: r.alerts.email_enabled, sms_enabled: r.alerts.sms_enabled, whatsapp_enabled: r.alerts.whatsapp_enabled, push_enabled: r.alerts.push_enabled });
      toast('Alert channel switches saved.', 'ok');
    } catch (e: any) { toast(e.message ?? 'Could not save alert switches'); } finally { setBusy(''); }
  }

  if (!st) return <Text style={form.mute}>Loading gateway status…</Text>;
  const src = (s: string) => s === 'settings' ? 'saved here' : s === 'environment' ? 'server environment' : 'not set';
  const boolPill = (on: boolean, yes = 'Set', no = 'Not set') => (
    <Pill text={on ? yes : no} tone={on ? colors.ok : colors.mute} bg={on ? '#E7F3EE' : '#EEF1F8'} />
  );
  return (
    <View style={gw.list}>
      <View style={gw.notice}>
        <Text style={gw.noticeText}>
          Keys saved here are encrypted on the server and override environment variables. Click the eye icon on any saved secret to reveal it (superadmin only).
        </Text>
      </View>

      {!st.encryption_ready && (
        <View style={gw.warnBox}>
          <Text style={gw.warnTitle}>Saving is turned off</Text>
          <Text style={gw.warnText}>
            Set TAPPAY_SETTINGS_ENCRYPTION_KEY on the server and redeploy, or configure keys via environment variables.
          </Text>
        </View>
      )}

      <Section title="Razorpay">
        <View style={[form.card, gw.card]}>
          <View style={gw.cardHead}>
            <View style={{ flex: 1, gap: 2 }}>
              <Text style={gw.cardTitle}>Razorpay</Text>
              <Text style={form.mute}>UPI QR and POS card tap (India)</Text>
            </View>
            <Pill
              text={st.razorpay.configured ? 'Connected' : 'Not connected'}
              tone={st.razorpay.configured ? colors.ok : colors.warn}
              bg={st.razorpay.configured ? '#E7F3EE' : '#FBF1DE'}
            />
          </View>

          <View style={gw.statusBox}>
            <View style={gw.statusRow}>
              <Text style={gw.statusLabel}>Key ID</Text>
              <Text style={gw.statusVal}>{st.razorpay.key_id_preview || '—'} ({src(st.razorpay.key_id_source)})</Text>
            </View>
            <View style={gw.statusRow}>
              <Text style={gw.statusLabel}>Key secret</Text>
              {boolPill(st.razorpay.key_secret_set)}
            </View>
            <View style={gw.statusRow}>
              <Text style={gw.statusLabel}>Webhook secret</Text>
              {boolPill(st.razorpay.webhook_secret_set)}
            </View>
            <View style={gw.statusRow}>
              <Text style={gw.statusLabel}>POS card tap</Text>
              <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6, justifyContent: 'flex-end' }}>
                {boolPill(st.razorpay.pos_enabled, 'On', 'Off')}
                <Pill text={`Device: ${st.razorpay.pos_device_set ? 'set' : 'not set'}`} />
                <Pill text={`Store: ${st.razorpay.pos_store_set ? 'set' : 'not set'}`} />
              </View>
            </View>
          </View>

          <View style={gw.fields}>
            <Field
              label="Key ID (rzp_test_… or rzp_live_…)"
              value={rz.key_id}
              onChangeText={(v) => { setRz({ ...rz, key_id: v.trim() }); setDirty((d) => ({ ...d, 'razorpay.key_id': true })); }}
              autoCapitalize="none"
              autoCorrect={false}
              placeholder="rzp_test_… or rzp_live_…"
            />
            <Field
              label="Key secret"
              value={secretValue('razorpay', 'key_secret', st.razorpay.key_secret_set)}
              onFocus={() => setEditing((e) => ({ ...e, 'razorpay.key_secret': true }))}
              onBlur={() => { if (!dirty['razorpay.key_secret']) setEditing((e) => ({ ...e, 'razorpay.key_secret': false })); }}
              onChangeText={(v) => {
                const clean = v.trim();
                if (clean === SECRET_MASK) return;
                setRz({ ...rz, key_secret: clean });
                setDirty((d) => ({ ...d, 'razorpay.key_secret': true }));
              }}
              autoCapitalize="none"
              autoCorrect={false}
              secureTextEntry
              revealed={!!revealed['razorpay.key_secret']}
              revealBusy={!!revealBusy['razorpay.key_secret']}
              onToggleReveal={(next) => toggleSecret('razorpay', 'key_secret', st.razorpay.key_secret_set, next)}
              placeholder={secretPlaceholder('razorpay', 'key_secret', st.razorpay.key_secret_set)}
            />
            <Field
              label="Webhook secret"
              value={secretValue('razorpay', 'webhook_secret', st.razorpay.webhook_secret_set)}
              onFocus={() => setEditing((e) => ({ ...e, 'razorpay.webhook_secret': true }))}
              onBlur={() => { if (!dirty['razorpay.webhook_secret']) setEditing((e) => ({ ...e, 'razorpay.webhook_secret': false })); }}
              onChangeText={(v) => {
                const clean = v.trim();
                if (clean === SECRET_MASK) return;
                setRz({ ...rz, webhook_secret: clean });
                setDirty((d) => ({ ...d, 'razorpay.webhook_secret': true }));
              }}
              autoCapitalize="none"
              autoCorrect={false}
              secureTextEntry
              revealed={!!revealed['razorpay.webhook_secret']}
              revealBusy={!!revealBusy['razorpay.webhook_secret']}
              onToggleReveal={(next) => toggleSecret('razorpay', 'webhook_secret', st.razorpay.webhook_secret_set, next)}
              placeholder={secretPlaceholder('razorpay', 'webhook_secret', st.razorpay.webhook_secret_set)}
            />
            <Field
              label="POS device ID (optional; per-shop device wins)"
              value={rz.pos_device_id}
              onChangeText={(v) => { setRz({ ...rz, pos_device_id: v.trim() }); setDirty((d) => ({ ...d, 'razorpay.pos_device_id': true })); }}
              autoCapitalize="none"
              autoCorrect={false}
              placeholder="Only if you have a Razorpay POS device"
            />
            <Field
              label="POS store ID (optional)"
              value={rz.pos_store_id}
              onChangeText={(v) => { setRz({ ...rz, pos_store_id: v.trim() }); setDirty((d) => ({ ...d, 'razorpay.pos_store_id': true })); }}
              autoCapitalize="none"
              autoCorrect={false}
              placeholder="Only for Razorpay POS Wireless/Wired"
            />
          </View>

          <View style={gw.toggleWrap}>
            <Toggle title="Razorpay POS card tap (India)" sub="Customer taps on the POS device" value={rz.pos_enabled} onChange={(v) => setRz({ ...rz, pos_enabled: v })} last />
          </View>

          <View style={gw.actions}>
            <Button title="Save Razorpay" onPress={() => saveRazorpay()} busy={busy === 'razorpay'} disabled={!st.encryption_ready} />
            <Button title="Clear saved Razorpay keys" kind="ghost" onPress={() => saveRazorpay(true)} busy={busy === 'razorpay'} disabled={!st.encryption_ready} />
          </View>
        </View>
      </Section>

      <Section title="Stripe">
        <View style={[form.card, gw.card]}>
          <View style={gw.cardHead}>
            <View style={{ flex: 1, gap: 2 }}>
              <Text style={gw.cardTitle}>Stripe</Text>
              <Text style={form.mute}>Card payments and Terminal</Text>
            </View>
            <Pill
              text={st.stripe.configured ? 'Connected' : 'Not connected'}
              tone={st.stripe.configured ? colors.ok : colors.warn}
              bg={st.stripe.configured ? '#E7F3EE' : '#FBF1DE'}
            />
          </View>

          <View style={gw.statusBox}>
            <View style={gw.statusRow}>
              <Text style={gw.statusLabel}>Secret key</Text>
              <Text style={gw.statusVal}>{st.stripe.secret_preview || '—'} ({src(st.stripe.secret_source)})</Text>
            </View>
            <View style={gw.statusRow}>
              <Text style={gw.statusLabel}>Webhook secret</Text>
              {boolPill(st.stripe.webhook_secret_set)}
            </View>
          </View>

          <View style={gw.fields}>
            <Field
              label="Secret key (sk_test_… or sk_live_…)"
              value={secretValue('stripe', 'secret_key', !!st.stripe.secret_preview)}
              onFocus={() => setEditing((e) => ({ ...e, 'stripe.secret_key': true }))}
              onBlur={() => { if (!dirty['stripe.secret_key']) setEditing((e) => ({ ...e, 'stripe.secret_key': false })); }}
              onChangeText={(v) => {
                const clean = v.trim();
                if (clean === SECRET_MASK) return;
                setSp({ ...sp, secret_key: clean });
                setDirty((d) => ({ ...d, 'stripe.secret_key': true }));
              }}
              autoCapitalize="none"
              autoCorrect={false}
              secureTextEntry
              revealed={!!revealed['stripe.secret_key']}
              revealBusy={!!revealBusy['stripe.secret_key']}
              onToggleReveal={(next) => toggleSecret('stripe', 'secret_key', !!st.stripe.secret_preview, next)}
              placeholder={secretPlaceholder('stripe', 'secret_key', !!st.stripe.secret_preview)}
            />
            <Field
              label="Webhook secret (whsec_…)"
              value={secretValue('stripe', 'webhook_secret', st.stripe.webhook_secret_set)}
              onFocus={() => setEditing((e) => ({ ...e, 'stripe.webhook_secret': true }))}
              onBlur={() => { if (!dirty['stripe.webhook_secret']) setEditing((e) => ({ ...e, 'stripe.webhook_secret': false })); }}
              onChangeText={(v) => {
                const clean = v.trim();
                if (clean === SECRET_MASK) return;
                setSp({ ...sp, webhook_secret: clean });
                setDirty((d) => ({ ...d, 'stripe.webhook_secret': true }));
              }}
              autoCapitalize="none"
              autoCorrect={false}
              secureTextEntry
              revealed={!!revealed['stripe.webhook_secret']}
              revealBusy={!!revealBusy['stripe.webhook_secret']}
              onToggleReveal={(next) => toggleSecret('stripe', 'webhook_secret', st.stripe.webhook_secret_set, next)}
              placeholder={secretPlaceholder('stripe', 'webhook_secret', st.stripe.webhook_secret_set)}
            />
          </View>

          <View style={gw.actions}>
            <Button title="Save Stripe" onPress={() => saveStripe()} busy={busy === 'stripe'} disabled={!st.encryption_ready} />
            <Button title="Clear saved Stripe keys" kind="ghost" onPress={() => saveStripe(true)} busy={busy === 'stripe'} disabled={!st.encryption_ready} />
          </View>
        </View>
      </Section>

      <Section title="Payment alerts">
        <View style={[form.card, gw.card]}>
          <Text style={form.mute}>
            For payment success, failure, approval requests, refunds and payout releases. A channel also needs its gateway configured on the server (email: Postal; SMS/WhatsApp: see README) — owners keep their own preferences on top of these switches. Sign-in codes and on-demand receipts are not affected.
          </Text>
          <View>
            <Toggle title={`Email alerts ${st.alerts.email_configured ? '' : '(mail server not configured)'}`} sub="Payment received, declined, refunds, releases" value={al.email_enabled} onChange={(v) => setAl({ ...al, email_enabled: v })} />
            <Toggle title={`SMS alerts ${st.alerts.sms_configured ? '' : '(SMS gateway not configured)'}`} sub="To the owner's verified phone number" value={al.sms_enabled} onChange={(v) => setAl({ ...al, sms_enabled: v })} />
            <Toggle title={`WhatsApp alerts ${st.alerts.whatsapp_configured ? '' : '(WhatsApp gateway not configured)'}`} sub="To the owner's verified phone number" value={al.whatsapp_enabled} onChange={(v) => setAl({ ...al, whatsapp_enabled: v })} />
            <Toggle title="Push alerts" sub="Expo push to shop and customer phones" value={al.push_enabled} onChange={(v) => setAl({ ...al, push_enabled: v })} last />
          </View>
          <Button title="Save alert switches" onPress={saveAlerts} busy={busy === 'alerts'} disabled={!st.encryption_ready} />
        </View>
      </Section>
    </View>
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
  bar: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', paddingVertical: 2 },
  barLink: { fontWeight: '700', color: colors.brand, fontSize: 15 },
  codeBox: { backgroundColor: colors.ink, borderRadius: 16, paddingVertical: 12, paddingHorizontal: 16, gap: 4, marginTop: 4 },
  codeText: { color: '#fff', fontWeight: '800', fontSize: 30, letterSpacing: 6 },
  codeHint: { color: '#D9DEEC', fontSize: 12 },
  tabRow: { flexDirection: 'row', flexWrap: 'wrap', gap: 8, paddingVertical: 2 },
  tab: { paddingVertical: 9, paddingHorizontal: 14, borderRadius: 999, borderWidth: 1, borderColor: colors.line, backgroundColor: '#fff', alignItems: 'center', justifyContent: 'center' },
  tabCompact: { flexGrow: 1, flexBasis: '30%' },
  tabOn: { backgroundColor: colors.ink, borderColor: colors.ink },
  tabText: { fontWeight: '700', color: colors.ink, fontSize: 14, textAlign: 'center' },
  tabTextOn: { color: '#fff' },
  chip: { paddingVertical: 9, paddingHorizontal: 14, borderRadius: 999, borderWidth: 1, borderColor: colors.line, backgroundColor: '#fff' },
  chipOn: { backgroundColor: colors.ink, borderColor: colors.ink },
  chipText: { fontWeight: '600', color: colors.ink, fontSize: 14 },
  pill: { paddingVertical: 3, paddingHorizontal: 9, borderRadius: 999 },
  pillText: { fontWeight: '800', fontSize: 12 },
});

const gw = StyleSheet.create({
  list: { gap: 14 },
  notice: { backgroundColor: '#EEF1F8', borderRadius: 16, paddingVertical: 12, paddingHorizontal: 16, borderWidth: 1, borderColor: colors.line },
  noticeText: { color: colors.mute, fontSize: 14, lineHeight: 20 },
  warnBox: { backgroundColor: '#FBEAEA', borderRadius: 16, paddingVertical: 12, paddingHorizontal: 16, borderWidth: 1, borderColor: '#F2C6C6', gap: 2 },
  warnTitle: { color: colors.bad, fontSize: 14, fontWeight: '800' },
  warnText: { color: '#7D1A1A', fontSize: 13, lineHeight: 19 },
  card: { paddingVertical: 18, gap: 16 },
  cardHead: { flexDirection: 'row', alignItems: 'flex-start', justifyContent: 'space-between', gap: 12 },
  cardTitle: { fontSize: 18, fontWeight: '800', color: colors.ink },
  statusBox: { backgroundColor: '#F7F8FC', borderRadius: 14, borderWidth: 1, borderColor: '#E6EAF2', paddingVertical: 10, paddingHorizontal: 14, gap: 8 },
  statusRow: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 10, flexWrap: 'wrap' },
  statusLabel: { color: colors.mute, fontSize: 13, fontWeight: '600' },
  statusVal: { color: colors.ink, fontSize: 13, fontWeight: '700', flexShrink: 1, textAlign: 'right' },
  fields: { gap: 12 },
  savedHint: { color: colors.ok, fontSize: 13, fontWeight: '600', lineHeight: 18 },
  toggleWrap: { borderTopWidth: 1, borderBottomWidth: 1, borderColor: colors.line },
  actions: { gap: 10 },
});

/** The measurements behind a face check, for the person who decides. */
function FaceDetails({ f }: { f: FaceNumbers }) {
  const n = (x: number | null) => (x === null ? 'none' : x.toFixed(2));
  return (
    <View style={{ gap: 2 }}>
      <Text style={form.mute}>Clear pictures: {f.usable} of {f.frames}</Text>
      <Text style={form.mute}>Head turn: from {n(f.turn_min)} to {n(f.turn_max)} (0 is straight ahead)</Text>
      {f.reference_given
        ? <Text style={form.mute}>Match to the ID photo (1 is the same picture): lowest {n(f.match_min)}, middle {n(f.match_median)}, highest {n(f.match_best)}. {f.match_frames} of {f.frames} reach {n(f.match_needed)}.</Text>
        : <Text style={form.mute}>Match to the ID photo: not compared</Text>}
    </View>
  );
}
