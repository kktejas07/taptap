import type { Config } from './storage';

export type NextAction =
  | { type: 'show_qr'; intent_url?: string | null; qr_data?: string | null; image_url?: string | null }
  | { type: 'collect_tap'; sdk: string; simulated?: boolean }
  | { type: 'show_pos_tap'; sdk: string; order_id?: string; device_id?: string }
  | { type: 'await_customer' }
  | null;

export type Payment = {
  id: string; merchant_id: string; amount_minor: number; currency: string; method: string; state: string;
  provider: string; client_token: string | null; next_action: NextAction; reference: string | null;
  failure_reason: string | null; refunded_minor: number; needs_review: boolean; created_at?: string;
  refunds?: Refund[]; // only when one payment is fetched
};
export type Refund = { id: string; amount_minor: number; reason: string | null; state: 'pending' | 'succeeded' | 'failed' };

/** What can still be refunded: refunds the provider has not confirmed yet are already spoken for. */
export const refundable = (p: Payment) =>
  p.amount_minor - (p.refunds ? p.refunds.filter((r) => r.state !== 'failed').reduce((sum, r) => sum + r.amount_minor, 0) : p.refunded_minor);
export const refundPending = (p: Payment) =>
  (p.refunds ?? []).filter((r) => r.state === 'pending').reduce((sum, r) => sum + r.amount_minor, 0);

export class ApiFailure extends Error {
  constructor(public status: number, public code: string, message: string) { super(message); }
}

export type Merchant = {
  id: string; name: string; country: string; referral_code: string; business_type: string | null; address: string | null;
  tax_id: string | null; bank: { holder: string; last4: string | null; code: string | null; upi_id: string | null; status: string } | null;
  staff_charge_limit_minor: number | null; gst_rate_bps: number | null; status: string; id_review?: string | null; id_doc?: string | null;
};
export type User = { id: string; email: string; name: string | null; has_pin: boolean; notifications: Record<string, boolean>; is_admin?: boolean; phone_verified?: boolean; phone_masked?: string | null; id_review?: string | null; id_doc?: string | null; face_review?: string | null };
export type Me = { role: 'owner' | 'staff'; user?: User; label?: string | null; merchant: Merchant | null; face_check?: boolean };
export type Device = { id: string; label: string; added_at: string };
export type Daily = { currency: string; data: { date: string; payments_captured: number; gross_minor: number; refunded_minor: number; net_minor: number }[] };

const lostAnswer = () => new ApiFailure(0, 'network', 'Cannot reach the server. Check your connection.');

/** The answer as data. An answer that arrived cut short counts as lost: it says nothing about what happened. */
async function readAnswer<T>(res: Response): Promise<T> {
  const data = await res.json().catch(() => undefined);
  if (!res.ok) throw new ApiFailure(res.status, data?.error?.code ?? 'error', data?.error?.message ?? `Request failed (${res.status})`);
  if (data === undefined || data === null) throw lostAnswer();
  return data as T;
}

/** Calls that need no session: sign-in codes and joining a shop. */
export async function publicGet<T>(baseUrl: string, path: string): Promise<T> {
  let res: Response;
  try {
    res = await fetch(baseUrl.replace(/\/+$/, '') + path);
  } catch {
    throw lostAnswer();
  }
  return readAnswer<T>(res);
}

export async function publicPost<T>(baseUrl: string, path: string, body: unknown): Promise<T> {
  let res: Response;
  try {
    res = await fetch(baseUrl.replace(/\/+$/, '') + path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
  } catch {
    throw lostAnswer();
  }
  return readAnswer<T>(res);
}
export type SignedIn = { token: string; role: 'owner' | 'staff'; user?: User; merchant: Merchant | null };

export class TapPayApi {
  constructor(private cfg: Config) {}

  private async call<T>(path: string, init: RequestInit & { idempotencyKey?: string } = {}): Promise<T> {
    const headers: Record<string, string> = {
      Authorization: `Bearer ${this.cfg.deviceToken}`, 'Content-Type': 'application/json',
    };
    if (init.idempotencyKey) headers['Idempotency-Key'] = init.idempotencyKey;
    let res: Response;
    try {
      res = await fetch(this.cfg.baseUrl.replace(/\/$/, '') + path, { ...init, headers });
    } catch {
      throw lostAnswer();
    }
    return readAnswer<T>(res);
  }

  /** Close a bill before asking for the same money another way. Refuses if money has reached it, even after it was closed. */
  async closeBill(id: string): Promise<void> {
    await this.cancelPayment(id).catch(async (e) => {
      // Already closed (declined, or by an earlier try whose answer was lost) is fine. Paid or unknown is not.
      const bill = await this.getPayment(id);
      if (bill.needs_review) throw new ApiFailure(409, 'already_paid', 'Money already arrived for this bill. Do not charge again. Open it under Payments and check it first.');
      if (bill.state !== 'cancelled' && bill.state !== 'declined') throw e;
    });
  }

  createPayment(amountMinor: number, method: 'upi_qr' | 'card_tap' | 'taptap', idempotencyKey: string, reference?: string, payCode?: string) {
    return this.call<Payment>('/v1/payments', {
      method: 'POST', idempotencyKey,
      body: JSON.stringify({ merchant_id: this.cfg.merchantId, amount_minor: amountMinor, currency: this.cfg.currency, method, reference, pay_code: payCode }),
    });
  }
  simulate = (id: string, outcome: 'captured' | 'declined') => this.call<{ payment: Payment }>(`/v1/dev/payments/${id}/simulate`, { method: 'POST', body: JSON.stringify({ outcome }) });
  getPayment = (id: string) => this.call<Payment>(`/v1/payments/${id}`);
  cancelPayment = (id: string) => this.call<Payment>(`/v1/payments/${id}/cancel`, { method: 'POST' });
  listPayments = () => this.call<{ data: Payment[] }>(`/v1/payments?merchant_id=${this.cfg.merchantId}&limit=100`).then((r) => r.data);
  connectionToken = () => this.call<{ secret: string; location_id: string | null }>(`/v1/terminal/connection_token?merchant_id=${this.cfg.merchantId}`, { method: 'POST' });
  summary = () => this.call<Summary>(`/v1/merchants/${this.cfg.merchantId}/summary`);
  private send = <T,>(method: string, path: string, body?: unknown) =>
    this.call<T>(path, { method, body: body === undefined ? undefined : JSON.stringify(body) });
  merchant = () => this.call<Merchant>(`/v1/merchants/${this.cfg.merchantId}`);
  me = () => this.call<Me>('/v1/me');
  updateMe = (body: { name?: string; notifications?: Record<string, boolean> }) => this.send<User>('PATCH', '/v1/me', body);
  setPin = (pin: string, currentPin?: string) => this.send<{ has_pin: boolean }>('POST', '/v1/me/pin', { pin, current_pin: currentPin });
  deleteAccount = () => this.send<{ deleted: boolean }>('POST', '/v1/me/delete', { confirm: 'DELETE' });
  logout = () => this.send<unknown>('POST', '/v1/auth/logout');
  logoutAll = () => this.send<{ signed_out: number }>('POST', '/v1/auth/logout_all');
  createMerchant = (body: Record<string, unknown>) => this.send<Merchant>('POST', '/v1/merchants', body);
  updateMerchant = (body: Record<string, unknown>) => this.send<Merchant>('PATCH', `/v1/merchants/${this.cfg.merchantId}`, body);
  joinCode = () => this.send<{ code: string; expires_in_seconds: number }>('POST', `/v1/merchants/${this.cfg.merchantId}/join_codes`);
  devices = () => this.call<{ data: Device[] }>(`/v1/merchants/${this.cfg.merchantId}/devices`).then((r) => r.data);
  revokeDevice = (id: string) => this.send<unknown>('POST', `/v1/devices/${id}/revoke`);
  refund = (paymentId: string, amountMinor: number, idempotencyKey: string, reason?: string, pin?: string) =>
    this.call<Refund>('/v1/refunds', { method: 'POST', idempotencyKey, body: JSON.stringify({ payment_id: paymentId, amount_minor: amountMinor, reason, pin }) });
  walletCode = () => this.send<{ code: string; expires_in_seconds: number }>('POST', '/v1/wallet/code');
  walletRequests = () => this.call<{ data: WalletRequest[] }>('/v1/wallet/requests').then((r) => r.data);
  walletHistory = () => this.call<{ data: WalletRequest[] }>('/v1/wallet/history').then((r) => r.data);
  walletDecide = (id: string, what: 'approve' | 'decline') => this.send<WalletRequest>('POST', `/v1/wallet/requests/${id}/${what}`);
  walletMethods = () => this.call<{ data: SavedMethod[] }>('/v1/wallet/methods').then((r) => r.data);
  addMethod = (m: { kind: 'card' | 'upi'; label?: string; last4?: string; upi_id?: string }) => this.send<SavedMethod>('POST', '/v1/wallet/methods', m);
  removeMethod = (id: string) => this.send<{ ok: boolean }>('DELETE', `/v1/wallet/methods/${id}`);
  daily = (days = 7) => this.call<Daily>(`/v1/merchants/${this.cfg.merchantId}/daily?days=${days}`);
  receipt = (id: string) => this.call<Receipt>(`/v1/payments/${id}/receipt`);
  emailReceipt = (id: string, to: string) =>
    this.call<{ sent: boolean; remaining: number }>(`/v1/payments/${id}/receipt/email`, { method: 'POST', body: JSON.stringify({ to }) });
  sendFeedback = (id: string, body: { rating: number; tags: string[]; note?: string }) =>
    this.call<{ id: string }>(`/v1/payments/${id}/feedback`, { method: 'POST', body: JSON.stringify(body) });
  referral = () => this.call<Referral>(`/v1/merchants/${this.cfg.merchantId}/referral`);
  registerPush = (token: string, platform: 'android' | 'ios') => this.send<{ registered: boolean }>('POST', '/v1/push_token', { token, platform });
  unregisterPush = (token: string) => this.send<{ registered: boolean }>('DELETE', `/v1/push_token?token=${encodeURIComponent(token)}`);
  /** The sales file as text, for the Share sheet or a browser download. */
  async exportCsv(from: string, to: string): Promise<string> {
    let res: Response;
    try {
      res = await fetch(`${this.cfg.baseUrl.replace(/\/$/, '')}/v1/merchants/${this.cfg.merchantId}/export.csv?from=${from}&to=${to}`, { headers: { Authorization: `Bearer ${this.cfg.deviceToken}` } });
    } catch { throw lostAnswer(); }
    if (!res.ok) { const b = await res.json().catch(() => ({})); throw new ApiFailure(res.status, b?.error?.code ?? 'error', b?.error?.message ?? `Request failed (${res.status})`); }
    return res.text();
  }
  adminOverview = (days = 14) => this.call<AdminOverview>(`/v1/admin/overview?days=${days}`);
  adminMerchants = (q = '') => this.call<{ data: AdminShop[] }>(`/v1/admin/merchants?q=${encodeURIComponent(q)}`).then((r) => r.data);
  adminReview = () => this.call<{ data: AdminReview[] }>('/v1/admin/review').then((r) => r.data);
  adminSetStatus = (id: string, status: 'active' | 'suspended') => this.send<{ id: string; status: string }>('POST', `/v1/admin/merchants/${id}/status`, { status });
  adminJoinCode = (id: string) => this.send<{ code: string; expires_in_seconds: number }>('POST', `/v1/admin/merchants/${id}/join-code`, {});
  adminKyc = (state: 'all' | 'pending' | 'reviewed' | 'rejected' = 'all') =>
    this.call<{ counts: Record<'pending' | 'reviewed' | 'rejected', number>; data: AdminKyc[] }>(`/v1/admin/kyc?state=${state}`);
  adminPayments = (params: { q?: string; state?: string } = {}) => {
    const qs = new URLSearchParams();
    if (params.q) qs.set('q', params.q);
    if (params.state && params.state !== 'all') qs.set('state', params.state);
    return this.call<{ data: AdminPayment[] }>(`/v1/admin/payments?${qs.toString()}`).then((r) => r.data);
  };

  adminGateways = () => this.call<GatewayStatus>('/v1/admin/gateways');
  adminSaveRazorpay = (body: Record<string, unknown>) => this.send<GatewayStatus>('PUT', '/v1/admin/gateways/razorpay', body);
  adminSaveStripe = (body: Record<string, unknown>) => this.send<GatewayStatus>('PUT', '/v1/admin/gateways/stripe', body);
  adminSaveAlerts = (body: Record<string, unknown>) => this.send<GatewayStatus>('PUT', '/v1/admin/gateways/alerts', body);
  adminRevealGatewaySecret = (provider: 'razorpay' | 'stripe', field: 'key_secret' | 'webhook_secret' | 'secret_key') =>
    this.send<{ value: string }>('POST', `/v1/admin/gateways/${provider}/reveal`, { field });

  tapCases = (status = 'pending_human') => this.call<{ data: TapCase[] }>(`/v1/admin/tap/cases?status=${status}`).then((r) => r.data);
  tapRun = () => this.send<{ opened: number }>('POST', '/v1/admin/tap/run');
  tapDecide = (id: string, decision: 'approve' | 'reject', note: string) => this.send<TapCase>('POST', `/v1/admin/tap/cases/${id}/decide`, { decision, note });
  startPhone = (phone: string) => this.send<{ sent: boolean; dev_code?: string }>('POST', '/v1/me/phone/start', { phone });
  verifyPhone = (code: string) => this.send<{ phone_verified: boolean; phone_masked: string }>('POST', '/v1/me/phone/verify', { code });
  sendDocument = (doc_type: 'aadhaar' | 'pan' | 'passport', image_base64: string) =>
    this.send<{ received: boolean; message: string }>('POST', this.cfg.role === 'customer' || !this.cfg.merchantId ? '/v1/me/documents' : `/v1/merchants/${this.cfg.merchantId}/documents`, { doc_type, image_base64, consent: true });
  sendFace = (frames: string[], reference: string | null) =>
    this.send<{ received: boolean; message: string }>('POST', '/v1/me/face', { frames, reference_base64: reference, consent: true });
  limits = (country: string) => this.call<{ currency: string; no_pin_limit_minor: number | null }>(`/v1/limits?country=${country}`);
}

/** One key per charge or refund. Use it through `useAttempts`, which repeats the key when an answer was lost. */
export const newIdempotencyKey = () =>
  'idem-' + Date.now().toString(36) + '-' + Math.random().toString(36).slice(2, 12);

export type Summary = {
  date: string; currency: string | null; payments_captured: number; gross_minor: number; refunded_minor: number;
  net_minor: number; declined: number; unpaid: number; needs_review: number;
  rating_count: number; rating_avg: number | null;
  by_method: Record<string, { count: number; gross_minor: number }>;
};

export type Receipt = {
  receipt_no: string; url: string; merchant_name: string; amount_minor: number; currency: string; method: string;
  refunded_minor: number; paid_at: string;
};
export type Referral = { code: string; currency: string; bonus_minor: number | null; joined: number; qualified: number; owed_minor: number };
export type SavedMethod = { id: string; kind: 'card' | 'upi'; label: string; last4: string | null; upi_id: string | null };
export type WalletRequest = { has_method?: boolean; payment_id: string; shop: string; amount_minor: number; currency: string; state: string; created_at: string };

export type GatewayStatus = {
  encryption_ready: boolean;
  alerts: { email_enabled: boolean; email_configured: boolean; sms_enabled: boolean; sms_configured: boolean;
    whatsapp_enabled: boolean; whatsapp_configured: boolean; push_enabled: boolean };
  razorpay: { configured: boolean; key_id?: string; key_id_preview: string; key_id_source: string; key_secret_set: boolean;
    webhook_secret_set: boolean; pos_enabled: boolean; pos_device_set: boolean; pos_device_id?: string;
    pos_store_set: boolean; pos_store_id?: string };
  stripe: { configured: boolean; secret_preview: string; secret_source: string; webhook_secret_set: boolean };
};

export type AdminOverview = { shops: number; suspended: number; needs_review: number; avg_rating: number | null;
  days: { date: string; currency: string; payments: number; gross_minor: number }[] };
export type AdminShop = { id: string; name: string; country: string; business_type: string | null; status: string; referral_code: string; payout: 'upi' | 'bank' | null;
  payout_status: string | null; kyc_status: string | null; id_review: string | null; kyc_doc: string | null; kyc_last4: string | null;
  created_at: string; last_30d_payments: number; last_30d_gross_minor: number };
export type AdminKyc = { id: string; name: string; country: string; business_type: string | null; status: string;
  kyc_status: string | null; id_review: string | null; kyc_doc: string | null; kyc_last4: string | null;
  payout_status: string | null; created_at: string };
export type AdminPayment = { payment_id: string; merchant_id: string; shop: string; amount_minor: number; currency: string;
  method: string; state: string; refunded_minor: number; needs_review: boolean; created_at: string };
/** What a face check case holds: numbers only. */
export type FaceNumbers = { frames: number; usable: number; turn_min: number | null; turn_max: number | null; reference_given: boolean;
  match_min: number | null; match_median: number | null; match_best: number | null; match_frames: number; match_needed: number };
export type TapCase = { id: string; kind: 'payout_verify' | 'shop_audit' | 'document_check' | 'face_check'; shop: string | null; status: string; risk: 'low' | 'medium' | 'high';
  recommendation: 'approve' | 'reject' | 'escalate'; decider: string; reasons: string[]; features: Record<string, unknown>; note: string | null; decided_by: string | null; created_at: string };
export type AdminReview = { payment_id: string; shop: string; amount_minor: number; currency: string; state: string; created_at: string };
