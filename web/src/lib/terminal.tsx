/**
 * Card tap on this phone through Stripe Terminal "Tap to Pay".
 *
 * Needs a custom dev build (the SDK is a native module, so it is not available in Expo Go), a Stripe account
 * with Terminal enabled for the merchant's country, a merchant location id (tml_...), and an NFC phone.
 * Written against @stripe/stripe-terminal-react-native 6.0.0 types and type-checked, but NEVER run on a device.
 * Where the SDK is missing (Expo Go, web) `useTapToPay().available` is false and the app falls back to UPI.
 */
import Constants, { ExecutionEnvironment } from 'expo-constants';
import React, { useCallback, useEffect, useRef } from 'react';
import { Platform } from 'react-native';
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

/** Hook used by the payment screen. Safe to call everywhere: without the SDK it reports unavailable.
 * Tap to Pay reads the card with NFC on this phone (Android and iPhone alike); unlike Bluetooth reader
 * discovery it needs no location permission, so nothing is asked for here and SDK errors surface as-is. */
export function useTapToPay() {
  const { api } = useSession();
  // The SDK hook can only be called under the provider, so split by whether the SDK exists (a constant).
  const terminal = sdk && api ? sdk.useStripeTerminal() : null;
  const initialized = useRef(false);
  const collecting = useRef(false);
  // The reader stays connected between sales, so what the SDK says counts, not what this screen did itself.
  const connected = !!terminal?.connectedReader;

  const cancel = useCallback(async () => {
    if (!terminal || !collecting.current) return;
    try { await terminal.cancelCollectPaymentMethod(); } catch { /* nothing was waiting for a card */ }
  }, [terminal]);
  // Leaving the screen frees the reader for the next sale.
  const latestCancel = useRef(cancel);
  useEffect(() => { latestCancel.current = cancel; }, [cancel]);
  useEffect(() => () => { void latestCancel.current(); }, []);

  const collect = useCallback(async (clientSecret: string, simulated = false): Promise<TapResult> => {
    if (!terminal || !api) return { ok: false, message: 'Card tap needs the full app build, not Expo Go.' };
    if (collecting.current) return { ok: true }; // already waiting for the card
    collecting.current = true;
    try {
      if (!initialized.current) {
        const init = await terminal.initialize();
        if (init.error) return { ok: false, message: init.error.message };
        initialized.current = true;
      }
      if (!connected) {
        const locationId = (await api.connectionToken()).location_id;
        if (!locationId) return { ok: false, message: 'This merchant has no Stripe Terminal location yet.' };
        const conn = await terminal.easyConnect({ discoveryMethod: 'tapToPay', locationId, ...(simulated ? { simulated: true } : {}) });
        if (conn.error && String(conn.error.code) !== 'ALREADY_CONNECTED_TO_READER') return { ok: false, message: conn.error.message };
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
    } finally { collecting.current = false; }
  }, [terminal, api, connected]);

  return { available: !!terminal, collect, cancel };
}
