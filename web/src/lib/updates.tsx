import * as Updates from 'expo-updates';
import React, { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react';
import { ActivityIndicator, Modal, Platform, Pressable, StyleSheet, Text, View } from 'react-native';
import { colors } from './ui';

/**
 * In-app OTA update prompt (like games): checks the EAS Update channel on launch,
 * and if a JS-bundle update is available shows a card with Download → live progress → Restart.
 *
 * Native (Android/iOS binary) changes are never delivered this way — those still ship
 * through Play Store / App Store. The update must match the binary's runtimeVersion
 * (see `runtimeVersion` in app.json).
 */

type Phase = 'idle' | 'checking' | 'available' | 'downloading' | 'ready' | 'error';

type Ctx = {
  phase: Phase;
  progress: number;
  message: string;
  checkNow: () => Promise<void>;
  downloadNow: () => Promise<void>;
  restartNow: () => Promise<void>;
  dismiss: () => void;
  enabled: boolean;
};

const UpdateCtx = createContext<Ctx>({
  phase: 'idle',
  progress: 0,
  message: '',
  checkNow: async () => {},
  downloadNow: async () => {},
  restartNow: async () => {},
  dismiss: () => {},
  enabled: false,
});

export const useOtaUpdates = () => useContext(UpdateCtx);

const CHECK_DELAY_MS = 2500;
const isNative = Platform.OS !== 'web';

export function UpdateProvider({ children }: { children: React.ReactNode }) {
  const updates = Updates.useUpdates();
  const [phase, setPhase] = useState<Phase>('idle');
  const [dismissed, setDismissed] = useState(false);
  const [message, setMessage] = useState('');
  const busy = useRef(false);

  const checkNow = useCallback(async () => {
    if (!isNative || !Updates.isEnabled || busy.current) return;
    busy.current = true;
    setPhase('checking');
    try {
      const result = await Updates.checkForUpdateAsync();
      if (result.isAvailable) {
        setPhase('available');
        setDismissed(false);
        setMessage('');
      } else {
        setPhase('idle');
      }
    } catch {
      // Offline / dev build without a channel: stay silent, try again next launch.
      setPhase('idle');
    } finally {
      busy.current = false;
    }
  }, []);

  const downloadNow = useCallback(async () => {
    if (!isNative || !Updates.isEnabled || busy.current) return;
    busy.current = true;
    setPhase('downloading');
    setMessage('');
    try {
      await Updates.fetchUpdateAsync();
      setPhase('ready');
      setMessage('Update downloaded. Restart to finish installing.');
    } catch {
      setPhase('error');
      setMessage('Could not download the update. Check your connection and try again.');
    } finally {
      busy.current = false;
    }
  }, []);

  const restartNow = useCallback(async () => {
    try {
      await Updates.reloadAsync();
    } catch {
      setPhase('error');
      setMessage('Could not restart. Close and reopen Tap Tap to finish the update.');
    }
  }, []);

  const dismiss = useCallback(() => {
    setDismissed(true);
    if (phase !== 'downloading') setPhase('idle');
  }, [phase]);

  // Auto-check shortly after launch.
  useEffect(() => {
    if (!isNative || !Updates.isEnabled) return;
    const t = setTimeout(() => { void checkNow(); }, CHECK_DELAY_MS);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Reflect hook state (download progress / pending update) into our prompt phase.
  // Derived during render (no setState-in-effect): a downloaded update is ready to install,
  // and the hook's live downloadProgress drives the bar while downloading.
  const hookPhase: Phase = updates.isUpdatePending
    ? 'ready'
    : phase === 'available' && updates.isUpdateAvailable
      ? 'available'
      : phase;

  const progress = phase === 'downloading' ? (updates.downloadProgress ?? 0) : hookPhase === 'ready' ? 1 : 0;
  const effectivePhase: Phase = dismissed && hookPhase === 'available' ? 'idle' : hookPhase;

  const value: Ctx = {
    phase: effectivePhase,
    progress,
    message,
    checkNow,
    downloadNow,
    restartNow,
    dismiss,
    enabled: isNative && Updates.isEnabled,
  };

  return (
    <UpdateCtx.Provider value={value}>
      {children}
      <UpdatePrompt ctx={value} />
    </UpdateCtx.Provider>
  );
}

function UpdatePrompt({ ctx }: { ctx: Ctx }) {
  const { phase, progress, message, downloadNow, restartNow, dismiss } = ctx;
  const visible = phase === 'available' || phase === 'downloading' || phase === 'ready' || phase === 'error';
  if (!visible) return null;

  const pct = Math.round(Math.max(0, Math.min(1, progress)) * 100);

  return (
    <Modal visible transparent animationType="fade" onRequestClose={dismiss}>
      <View style={s.backdrop}>
        <View style={s.card}>
          <Text style={s.eyebrow}>Update available</Text>
          <Text style={s.title}>
            {phase === 'ready' ? 'Ready to install' : phase === 'error' ? 'Update paused' : 'A new version is ready'}
          </Text>
          <Text style={s.body}>
            {phase === 'available' && 'Tap Tap has a new update. Download it now — it only takes a moment and your sales stay safe.'}
            {phase === 'downloading' && 'Downloading the update… keep the app open.'}
            {phase === 'ready' && (message || 'Update downloaded. Restart to finish installing.')}
            {phase === 'error' && message}
          </Text>

          {phase === 'downloading' ? (
            <View style={s.progressWrap}>
              <View style={s.track}>
                <View style={[s.fill, { width: `${pct}%` }]} />
              </View>
              <View style={s.progressRow}>
                <ActivityIndicator size="small" color={colors.brand} />
                <Text style={s.progressText}>{pct}%</Text>
              </View>
            </View>
          ) : null}

          <View style={s.actions}>
            {phase === 'available' ? (
              <>
                <Pressable accessibilityRole="button" onPress={dismiss} style={[s.btn, s.btnGhost]}>
                  <Text style={[s.btnText, { color: colors.brand }]}>Later</Text>
                </Pressable>
                <Pressable accessibilityRole="button" onPress={downloadNow} style={[s.btn, s.btnPrimary]}>
                  <Text style={s.btnText}>Download update</Text>
                </Pressable>
              </>
            ) : null}

            {phase === 'downloading' ? (
              <Text style={s.hint}>Please wait…</Text>
            ) : null}

            {phase === 'ready' ? (
              <Pressable accessibilityRole="button" onPress={restartNow} style={[s.btn, s.btnPrimary, { flex: 1 }]}>
                <Text style={s.btnText}>Restart & install</Text>
              </Pressable>
            ) : null}

            {phase === 'error' ? (
              <>
                <Pressable accessibilityRole="button" onPress={dismiss} style={[s.btn, s.btnGhost]}>
                  <Text style={[s.btnText, { color: colors.brand }]}>Later</Text>
                </Pressable>
                <Pressable accessibilityRole="button" onPress={downloadNow} style={[s.btn, s.btnPrimary]}>
                  <Text style={s.btnText}>Try again</Text>
                </Pressable>
              </>
            ) : null}
          </View>
        </View>
      </View>
    </Modal>
  );
}

const s = StyleSheet.create({
  backdrop: { flex: 1, backgroundColor: 'rgba(15,26,61,0.45)', justifyContent: 'center', padding: 24 },
  card: { backgroundColor: '#fff', borderRadius: 24, padding: 26, gap: 12 },
  eyebrow: { fontSize: 13, fontWeight: '700', letterSpacing: 1, textTransform: 'uppercase', color: colors.brand },
  title: { fontSize: 26, lineHeight: 30, fontWeight: '900', color: colors.ink },
  body: { fontSize: 16, lineHeight: 24, color: '#2B3658' },
  progressWrap: { marginTop: 8, gap: 10 },
  track: { height: 10, borderRadius: 999, backgroundColor: colors.line, overflow: 'hidden' },
  fill: { height: '100%', backgroundColor: colors.brand, borderRadius: 999 },
  progressRow: { flexDirection: 'row', alignItems: 'center', gap: 10 },
  progressText: { fontSize: 15, fontWeight: '700', color: colors.ink },
  actions: { flexDirection: 'row', gap: 12, marginTop: 12 },
  btn: { minHeight: 52, borderRadius: 999, alignItems: 'center', justifyContent: 'center', paddingHorizontal: 20, flex: 1 },
  btnPrimary: { backgroundColor: colors.brand },
  btnGhost: { borderWidth: 1, borderColor: colors.brand },
  btnText: { color: '#fff', fontSize: 16, fontWeight: '700' },
  hint: { flex: 1, textAlign: 'center', color: colors.mute, fontSize: 15 },
});
