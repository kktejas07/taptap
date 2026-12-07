import type { Config } from './storage';

export type NextAction =
  | { type: 'show_qr'; intent_url?: string | null; qr_data?: string | null; image_url?: string | null }
  | { type: 'collect_tap'; sdk: string }
  | null;

export type Payment = {
  id: string; merchant_id: string; amount_minor: number; currency: string; method: string; state: string;
  provider: string; client_token: string | null; next_action: NextAction; reference: string | null;
  failure_reason: string | null; refunded_minor: number; needs_review: boolean; created_at?: string;
};

export class ApiFailure extends Error {
  constructor(public status: number, public code: string, message: string) { super(message); }
}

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
      throw new ApiFailure(0, 'network', 'Cannot reach the server. Check your connection.');
    }
    const body = await res.json().catch(() => ({}));
    if (!res.ok) throw new ApiFailure(res.status, body?.error?.code ?? 'error', body?.error?.message ?? `Request failed (${res.status})`);
    return body as T;
  }

  createPayment(amountMinor: number, method: 'upi_qr' | 'card_tap', idempotencyKey: string, reference?: string) {
    return this.call<Payment>('/v1/payments', {
      method: 'POST', idempotencyKey,
      body: JSON.stringify({ merchant_id: this.cfg.merchantId, amount_minor: amountMinor, currency: this.cfg.currency, method, reference }),
    });
  }
  getPayment = (id: string) => this.call<Payment>(`/v1/payments/${id}`);
  cancelPayment = (id: string) => this.call<Payment>(`/v1/payments/${id}/cancel`, { method: 'POST' });
  listPayments = () => this.call<{ data: Payment[] }>(`/v1/payments?merchant_id=${this.cfg.merchantId}`).then((r) => r.data);
  connectionToken = () => this.call<{ secret: string; location_id: string | null }>(`/v1/terminal/connection_token?merchant_id=${this.cfg.merchantId}`, { method: 'POST' });
  summary = () => this.call<Summary>(`/v1/merchants/${this.cfg.merchantId}/summary`);
  merchant = () => this.call<{ id: string; name: string; country: string; referral_code: string }>(`/v1/merchants/${this.cfg.merchantId}`);
  receipt = (id: string) => this.call<Receipt>(`/v1/payments/${id}/receipt`);
  emailReceipt = (id: string, to: string) =>
    this.call<{ sent: boolean; remaining: number }>(`/v1/payments/${id}/receipt/email`, { method: 'POST', body: JSON.stringify({ to }) });
  sendFeedback = (id: string, body: { rating: number; tags: string[]; note?: string }) =>
    this.call<{ id: string }>(`/v1/payments/${id}/feedback`, { method: 'POST', body: JSON.stringify(body) });
  referral = () => this.call<Referral>(`/v1/merchants/${this.cfg.merchantId}/referral`);
  limits = (country: string) => this.call<{ currency: string; no_pin_limit_minor: number | null }>(`/v1/limits?country=${country}`);
}

/** One key per charge attempt; reused on retry so a double tap or flaky network never double-charges. */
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
