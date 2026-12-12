import * as SecureStore from 'expo-secure-store';
import { Platform } from 'react-native';

/** `deviceToken` holds the session key: an owner key after email sign-in, or a staff device key. */
export type Config = {
  baseUrl: string; deviceToken: string; merchantId: string; country: string; currency: string;
  role?: 'owner' | 'staff' | 'customer'; email?: string;
};
const KEY = 'tappay.config';
const WELCOMED = 'tappay.welcomed';

/** Server URL baked in at build time (EXPO_PUBLIC_API_URL), used as the default on the Connect screen. */
export const DEFAULT_API_URL = (process.env.EXPO_PUBLIC_API_URL ?? '').trim().replace(/\/+$/, '');

/** Public web address of this app, used for QR codes and links that any phone camera can open. */
export const PUBLIC_APP_URL = (process.env.EXPO_PUBLIC_APP_URL ?? 'https://taptap.studentalumni.ai')
  .trim().replace(/\/+$/, '');

// Phones keep the device token in the OS keystore. The web build has no keystore, so it uses the browser's
// localStorage: fine for a short-lived, refund-less device token, but do not use shared computers.
export const store = {
  async get(key: string): Promise<string | null> {
    if (Platform.OS !== 'web') return SecureStore.getItemAsync(key);
    try { return globalThis.localStorage?.getItem(key) ?? null; } catch { return null; }
  },
  async set(key: string, value: string): Promise<void> {
    if (Platform.OS !== 'web') return SecureStore.setItemAsync(key, value);
    try { globalThis.localStorage?.setItem(key, value); } catch { /* storage blocked: stay signed in for this tab only */ }
  },
  async remove(key: string): Promise<void> {
    if (Platform.OS !== 'web') return SecureStore.deleteItemAsync(key);
    try { globalThis.localStorage?.removeItem(key); } catch { /* nothing to remove */ }
  },
};

export async function loadConfig(): Promise<Config | null> {
  const raw = await store.get(KEY);
  try { return raw ? (JSON.parse(raw) as Config) : null; } catch { return null; }
}
export const saveConfig = (c: Config) => store.set(KEY, JSON.stringify(c));
export const clearConfig = () => store.remove(KEY);
export const hasSeenWelcome = async () => (await store.get(WELCOMED)) === '1';
export const markWelcomeSeen = () => store.set(WELCOMED, '1');
