import { StatusBar } from 'expo-status-bar';
import { useCallback, useEffect, useState } from 'react';
import {
  ActivityIndicator,
  Platform,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from 'react-native';

const API_URL = (process.env.EXPO_PUBLIC_API_URL ?? '').trim().replace(/\/+$/, '');
const REQUEST_TIMEOUT_MS = 8000;

type Health =
  | { state: 'checking' }
  | { state: 'online'; latencyMs: number; statusCode: number }
  | { state: 'offline'; message: string };

const STATUS_META = {
  checking: { label: 'Checking', color: '#F4B740' },
  online: { label: 'Connected', color: '#2DD4A7' },
  offline: { label: 'Unavailable', color: '#FF6B6B' },
} as const;

const IS_ANDROID_EMULATOR_LOCALHOST =
  Platform.OS === 'android' && /^(https?:\/\/)?(localhost|127\.0\.0\.1)(:|\/|$)/.test(API_URL);

export default function App() {
  const [taps, setTaps] = useState(0);
  const [health, setHealth] = useState<Health>(
    API_URL
      ? { state: 'checking' }
      : { state: 'offline', message: 'No EXPO_PUBLIC_API_URL is configured.' },
  );

  const checkBackend = useCallback(async () => {
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);
    const startedAt = Date.now();

    try {
      const response = await fetch(`${API_URL}/health`, {
        headers: { Accept: 'application/json' },
        signal: controller.signal,
      });

      if (!response.ok) {
        setHealth({
          state: 'offline',
          message: `Backend answered with HTTP ${response.status}.`,
        });
        return;
      }

      setHealth({
        state: 'online',
        latencyMs: Date.now() - startedAt,
        statusCode: response.status,
      });
    } catch (error) {
      const timedOut = error instanceof Error && error.name === 'AbortError';
      setHealth({
        state: 'offline',
        message: timedOut
          ? `No response after ${REQUEST_TIMEOUT_MS / 1000}s.`
          : 'Could not reach the backend. Check the URL, HTTPS certificate, and CORS.',
      });
    } finally {
      clearTimeout(timeout);
    }
  }, []);

  const handleRetry = useCallback(() => {
    if (!API_URL) {
      return;
    }
    setHealth({ state: 'checking' });
    void checkBackend();
  }, [checkBackend]);

  useEffect(() => {
    if (!API_URL) {
      return;
    }
    // Runs once on mount. setHealth only happens after the request settles, so this is not a
    // synchronous state update; the lint rule cannot see through the async function boundary.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void checkBackend();
  }, [checkBackend]);

  const meta = STATUS_META[health.state];
  const detail =
    health.state === 'online'
      ? `HTTP ${health.statusCode} · ${health.latencyMs} ms round trip`
      : health.state === 'checking'
        ? API_URL
          ? `Calling ${API_URL}/health`
          : 'Waiting for a configured API URL.'
        : health.message;

  return (
    <View style={styles.root}>
      <StatusBar style="light" />
      <ScrollView
        contentContainerStyle={styles.scroll}
        alwaysBounceVertical={false}
        showsVerticalScrollIndicator={false}
      >
        <View style={styles.shell}>
          <View style={styles.header}>
            <View style={styles.badge}>
              <Text style={styles.badgeText}>EXPO · REACT NATIVE</Text>
            </View>
            <Text style={styles.title}>TapTap</Text>
            <Text style={styles.subtitle}>
              A tiny starter wired to your Dokploy-hosted API.
            </Text>
          </View>

          <Pressable
            accessibilityRole="button"
            accessibilityLabel="Tap to increase the counter"
            onPress={() => setTaps((count) => count + 1)}
            style={({ pressed }) => [styles.tapCard, pressed && styles.tapCardPressed]}
          >
            <Text style={styles.tapLabel}>TOTAL TAPS</Text>
            <Text style={styles.tapCount}>{taps}</Text>
            <View style={styles.tapButton}>
              <Text style={styles.tapButtonText}>TAP</Text>
            </View>
          </Pressable>

          <View style={styles.card}>
            <View style={styles.cardHeader}>
              <Text style={styles.cardTitle}>Backend status</Text>
              <View style={styles.statusPill}>
                {health.state === 'checking' ? (
                  <ActivityIndicator size="small" color={meta.color} />
                ) : (
                  <View style={[styles.dot, { backgroundColor: meta.color }]} />
                )}
                <Text style={[styles.statusText, { color: meta.color }]}>{meta.label}</Text>
              </View>
            </View>

            <Text style={styles.apiUrl} numberOfLines={1}>
              {API_URL || 'API URL not configured'}
            </Text>
            <Text style={styles.detail}>{detail}</Text>

            {IS_ANDROID_EMULATOR_LOCALHOST ? (
              <Text style={styles.hint}>
                Android emulators reach your computer at 10.0.2.2, not localhost.
              </Text>
            ) : null}

            <Pressable
              accessibilityRole="button"
              accessibilityLabel="Check the backend connection again"
              disabled={!API_URL || health.state === 'checking'}
              onPress={handleRetry}
              style={({ pressed }) => [
                styles.checkButton,
                (!API_URL || pressed || health.state === 'checking') && styles.checkButtonMuted,
              ]}
            >
              <Text style={styles.checkButtonText}>Check again</Text>
            </Pressable>
          </View>

          <Text style={styles.footer}>
            Runs on iOS, Android, and web. Point EXPO_PUBLIC_API_URL at your VPS to connect.
          </Text>
        </View>
      </ScrollView>
    </View>
  );
}

const styles = StyleSheet.create({
  root: {
    flex: 1,
    backgroundColor: '#080B13',
  },
  scroll: {
    flexGrow: 1,
    alignItems: 'center',
    justifyContent: 'center',
    padding: 24,
  },
  shell: {
    width: '100%',
    maxWidth: 560,
    gap: 20,
  },
  header: {
    gap: 6,
    marginBottom: 4,
  },
  badge: {
    alignSelf: 'flex-start',
    borderWidth: 1,
    borderColor: 'rgba(91, 140, 255, 0.35)',
    backgroundColor: 'rgba(91, 140, 255, 0.12)',
    paddingHorizontal: 10,
    paddingVertical: 5,
    borderRadius: 999,
  },
  badgeText: {
    color: '#9DB4FF',
    fontSize: 11,
    fontWeight: '700',
    letterSpacing: 1,
  },
  title: {
    color: '#F8FAFC',
    fontSize: 46,
    fontWeight: '800',
    letterSpacing: -1.5,
  },
  subtitle: {
    color: '#94A3B8',
    fontSize: 15,
    lineHeight: 22,
  },
  tapCard: {
    backgroundColor: '#101827',
    borderRadius: 24,
    borderWidth: 1,
    borderColor: 'rgba(255, 255, 255, 0.08)',
    paddingVertical: 24,
    paddingHorizontal: 24,
    alignItems: 'center',
    gap: 6,
  },
  tapCardPressed: {
    backgroundColor: '#0D1422',
    transform: [{ scale: 0.99 }],
  },
  tapLabel: {
    color: '#7C8AA5',
    fontSize: 12,
    fontWeight: '700',
    letterSpacing: 2,
  },
  tapCount: {
    color: '#F8FAFC',
    fontSize: 72,
    fontWeight: '800',
    lineHeight: 84,
    fontVariant: ['tabular-nums'],
  },
  tapButton: {
    marginTop: 8,
    backgroundColor: '#5B8CFF',
    borderRadius: 999,
    paddingHorizontal: 40,
    paddingVertical: 14,
  },
  tapButtonText: {
    color: '#FFFFFF',
    fontSize: 16,
    fontWeight: '700',
    letterSpacing: 1.5,
  },
  card: {
    backgroundColor: '#101827',
    borderRadius: 20,
    borderWidth: 1,
    borderColor: 'rgba(255, 255, 255, 0.08)',
    padding: 20,
    gap: 10,
  },
  cardHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 12,
  },
  cardTitle: {
    color: '#E2E8F0',
    fontSize: 16,
    fontWeight: '700',
  },
  statusPill: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    backgroundColor: 'rgba(255, 255, 255, 0.05)',
    paddingHorizontal: 10,
    paddingVertical: 6,
    borderRadius: 999,
  },
  dot: {
    width: 8,
    height: 8,
    borderRadius: 999,
  },
  statusText: {
    fontSize: 12,
    fontWeight: '700',
  },
  apiUrl: {
    color: '#8FA3C7',
    fontSize: 12,
    fontFamily: Platform.select({ ios: 'Menlo', default: 'monospace' }),
  },
  detail: {
    color: '#94A3B8',
    fontSize: 13,
    lineHeight: 19,
  },
  hint: {
    color: '#F4B740',
    fontSize: 12,
    lineHeight: 18,
  },
  checkButton: {
    alignSelf: 'flex-start',
    marginTop: 2,
    paddingHorizontal: 14,
    paddingVertical: 9,
    borderRadius: 10,
    borderWidth: 1,
    borderColor: 'rgba(91, 140, 255, 0.35)',
    backgroundColor: 'rgba(91, 140, 255, 0.15)',
  },
  checkButtonMuted: {
    opacity: 0.6,
  },
  checkButtonText: {
    color: '#B9CBFF',
    fontSize: 13,
    fontWeight: '700',
  },
  footer: {
    color: '#5B6B85',
    fontSize: 12,
    lineHeight: 18,
    textAlign: 'center',
  },
});
