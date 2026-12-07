/**
 * Card tap on this phone through Stripe Terminal "Tap to Pay".
 *
 * Needs a custom dev build (the SDK is a native module, so it is not available in Expo Go), a Stripe account
 * with Terminal enabled for the merchant's country, a merchant location id (tml_...), and an NFC phone.
 * Written against @stripe/stripe-terminal-react-native 6.0.0 types and type-checked, but NEVER run on a device.
 * Where the SDK is missing (Expo Go, web) `useTapToPay().available` is false and the app falls back to UPI.
 */
import Constants, { ExecutionEnvironment } from 'expo-constants';
import React, { useCallback, useRef } from 'react';
import { PermissionsAndroid, Platform } from 'react-native';
import { useSession } from './session';

type Sdk = typeof import('@stripe/stripe-terminal-react-native');

function loadSdk(): Sdk | null {
  if (Platform.OS === 'web' || Constants.executionEnvironment === ExecutionEnvironment.StoreClient) return null;
  try {
    // eslint-disable-next-line @typescript-eslint/no-require-imports -- optional native module, loaded lazily
    return require('@stripe/stripe-terminal-react-native') as Sdk;
  } catch {
    return null;
  }
}
const sdk = loadSdk();

export type TapResult = { ok: boolean; message?: string };

/** Wrap the app once; renders children untouched when the SDK is unavailable or the phone is not connected. */
export function TerminalGate({ children }: { children: React.ReactNode }) {
  const { api } = useSession();
  const tokenProvider = useCallback(async () => (await api!.connectionToken()).secret, [api]);
  if (!sdk || !api) return <>{children}</>;
  const Provider = sdk.StripeTerminalProvider as unknown as React.ComponentType<{
    tokenProvider: () => Promise<string>; logLevel?: string; children?: React.ReactNode;
  }>;
  return <Provider tokenProvider={tokenProvider} logLevel="error">{children}</Provider>;
}

async function ensureAndroidPermission(): Promise<boolean> {
  if (Platform.OS !== 'android') return true;
  const r = await PermissionsAndroid.request(PermissionsAndroid.PERMISSIONS.ACCESS_FINE_LOCATION);
  return r === PermissionsAndroid.RESULTS.GRANTED;
}

/** Hook used by the payment screen. Safe to call everywhere: without the SDK it reports unavailable. */
export function useTapToPay() {
  const { api } = useSession();
  // The SDK hook can only be called under the provider, so split by whether the SDK exists (a constant).
  const terminal = sdk && api ? sdk.useStripeTerminal() : null;
  const initialized = useRef(false);
  const connected = useRef(false);

  const collect = useCallback(async (clientSecret: string): Promise<TapResult> => {
    if (!terminal || !api) return { ok: false, message: 'Card tap needs the full app build, not Expo Go.' };
    if (!(await ensureAndroidPermission())) return { ok: false, message: 'Location permission is required for card tap.' };
    try {
      if (!initialized.current) {
        const init = await terminal.initialize();
        if (init.error) return { ok: false, message: init.error.message };
        initialized.current = true;
      }
      if (!connected.current) {
        const locationId = (await api.connectionToken()).location_id;
        if (!locationId) return { ok: false, message: 'This merchant has no Stripe Terminal location yet.' };
        const conn = await terminal.easyConnect({ discoveryMethod: 'tapToPay', locationId });
        if (conn.error) return { ok: false, message: conn.error.message };
        connected.current = true;
      }
      const got = await terminal.retrievePaymentIntent(clientSecret);
      if (got.error || !got.paymentIntent) return { ok: false, message: got.error?.message ?? 'Could not load the payment' };
      const collected = await terminal.collectPaymentMethod({ paymentIntent: got.paymentIntent });
      if (collected.error || !collected.paymentIntent) return { ok: false, message: collected.error?.message ?? 'Tap was not completed' };
      const confirmed = await terminal.confirmPaymentIntent({ paymentIntent: collected.paymentIntent });
      if (confirmed.error) return { ok: false, message: confirmed.error.message };
      return { ok: true }; // the server learns the final result from Stripe's webhook
    } catch (e: any) {
      return { ok: false, message: e?.message ?? 'Card tap failed' };
    }
  }, [terminal, api]);

  return { available: !!terminal, collect };
}
