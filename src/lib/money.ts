const EXPONENT: Record<string, number> = { JPY: 0, KRW: 0 };
export const exponent = (c: string) => EXPONENT[c.toUpperCase()] ?? 2;

/** "125.50" -> 12550 (minor units). Returns null for invalid input. */
export function toMinor(input: string, currency: string): number | null {
  const e = exponent(currency);
  const m = input.trim().match(new RegExp(`^\\d+(\\.\\d{0,${e}})?$`));
  if (!m || e === 0 && input.includes('.')) return null;
  const [whole, frac = ''] = input.trim().split('.');
  const minor = parseInt(whole, 10) * 10 ** e + (e ? parseInt(frac.padEnd(e, '0') || '0', 10) : 0);
  return Number.isSafeInteger(minor) && minor > 0 ? minor : null;
}

export function formatMinor(minor: number, currency: string): string {
  const e = exponent(currency);
  return new Intl.NumberFormat(undefined, { style: 'currency', currency, minimumFractionDigits: e, maximumFractionDigits: e }).format(minor / 10 ** e);
}

export const methodLabel = (method: string) => (method === 'card_tap' ? 'Card tap' : method === 'taptap' ? 'Tap Tap' : 'UPI');
