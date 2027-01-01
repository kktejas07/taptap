import * as LocalAuthentication from 'expo-local-authentication';
import React, { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react';
import { useSegments } from 'expo-router';
import { AppState, Platform, StyleSheet, Text, View } from 'react-native';
import { useI18n } from './i18n';
import { useSession } from './session';
import { store } from './storage';
import { Button, colors } from './ui';

const KEY = 'tappay.applock';
const RELOCK_AFTER_MS = 30_000;

type Ctx = { enabled: boolean; supported: boolean; setEnabled: (on: boolean) => Promise<'ok' | 'unavailable' | 'failed'> };
const LockCtx = createContext<Ctx>({ enabled: false, supported: false, setEnabled: async () => 'unavailable' });
export const useAppLock = () => useContext(LockCtx);

async function available(): Promise<boolean> {
  if (Platform.OS === 'web') return false;
  try { return (await LocalAuthentication.hasHardwareAsync()) && (await LocalAuthentication.isEnrolledAsync()); } catch { return false; }
}
const ask = async (message: string) => {
  try { return (await LocalAuthentication.authenticateAsync({ promptMessage: message })).success; } catch { return false; }
};

/** Asks for fingerprint, face or the phone's screen lock when an owner opens the app, and again after the app
 *  has been in the background for 30 seconds. Staff and customer phones are not locked. Nothing is stored but the on/off choice. */
export function LockGate({ children }: { children: React.ReactNode }) {
  const segments = useSegments() as string[];
  const { config } = useSession();
  const { t } = useI18n();
  const [enabled, setOn] = useState(false);
  const [supported, setSupported] = useState(false);
  const [loaded, setLoaded] = useState(false);
  const [locked, setLocked] = useState(true);
  const left = useRef(0);
  const trying = useRef(false);

  useEffect(() => {
    Promise.all([store.get(KEY), available()]).then(([v, ok]) => { setOn(v === '1'); setSupported(ok); }).finally(() => setLoaded(true));
  }, []);

  const unlock = useCallback(async () => {
    if (trying.current) return;
    trying.current = true;
    try { if (await ask(t('unlockWhy'))) setLocked(false); } finally { trying.current = false; }
  }, [t]);

  const active = loaded && enabled && supported && config?.role === 'owner';
  useEffect(() => { if (active && locked) void unlock(); }, [active, locked, unlock]);
  useEffect(() => {
    const sub = AppState.addEventListener('change', (s) => {
      if (s === 'background' || s === 'inactive') left.current = left.current || Date.now();
      else if (s === 'active') { if (left.current && Date.now() - left.current > RELOCK_AFTER_MS) setLocked(true); left.current = 0; }
    });
    return () => sub.remove();
  }, []);

  const value = useMemo<Ctx>(() => ({
    enabled, supported,
    setEnabled: async (on) => {
      if (on) {
        if (!(await available())) return 'unavailable';
        if (!(await ask(t('appLock')))) return 'failed';
      }
      await store.set(KEY, on ? '1' : '0'); setOn(on); setLocked(false);
      return 'ok';
    },
  }), [enabled, supported, t]);

  // Privacy/support are public pages (also pre-rendered to static HTML): never hold them behind the lock gate.
  if (segments[0] === 'privacy' || segments[0] === 'support') return <LockCtx.Provider value={value}>{children}</LockCtx.Provider>;
  if (!loaded) return null;
  return (
    <LockCtx.Provider value={value}>
      {active && locked ? (
        <View style={s.wrap} accessibilityViewIsModal>
          <Text style={s.title}>{t('locked')}</Text>
          <Text style={s.sub}>{t('unlockWhy')}</Text>
          <Button title={t('unlock')} onPress={unlock} />
        </View>
      ) : children}
    </LockCtx.Provider>
  );
}

const s = StyleSheet.create({
  wrap: { flex: 1, backgroundColor: colors.bg, alignItems: 'stretch', justifyContent: 'center', padding: 28, gap: 14 },
  title: { fontSize: 28, fontWeight: '800', color: colors.ink, textAlign: 'center' },
  sub: { fontSize: 16, color: colors.mute, textAlign: 'center', marginBottom: 10 },
});
