import { router, useLocalSearchParams } from 'expo-router';
import { useState } from 'react';
import { Platform, ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Logo } from '../../lib/Logo';
import { Button, colors } from '../../lib/ui';

/** Public page a phone camera opens from a customer's QR: https://<app>/pay/123456.
 *  It only shows the code so the shop can type or scan it. Nothing is charged from this page. */
export default function PayCode() {
  const { code } = useLocalSearchParams<{ code?: string }>();
  const value = (code ?? '').replace(/\D/g, '').slice(0, 6);
  const valid = value.length === 6;
  const [copied, setCopied] = useState(false);

  async function copy() {
    try {
      await globalThis.navigator?.clipboard?.writeText(value);
      setCopied(true);
    } catch { /* clipboard blocked: the code is selectable instead */ }
  }

  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: colors.bg }}>
      <ScrollView contentContainerStyle={s.wrap}>
        <View style={s.top}><Logo /></View>
        <View style={s.card}>
          <Text style={s.kicker}>Pay with Tap Tap</Text>
          <Text style={s.title}>{valid ? 'Show this code at the counter' : 'That code is not valid'}</Text>
          {valid ? (
            <>
              <Text selectable style={s.code}>{`${value.slice(0, 3)} ${value.slice(3)}`}</Text>
              <Text style={s.note}>The shop types or scans it. The code works once and changes every 2 minutes.</Text>
              {Platform.OS === 'web' && <Button title={copied ? 'Copied' : 'Copy code'} kind="ghost" onPress={copy} />}
            </>
          ) : (
            <Text style={s.note}>Ask the customer to open Pay with Tap Tap and show a fresh code.</Text>
          )}
          <Text style={s.fine}>Tap Tap keeps no card and no balance. You approve every payment on your own phone.</Text>
        </View>
        <View style={s.actions}>
          <Button title="Open the app" onPress={() => router.replace('/')} />
        </View>
      </ScrollView>
    </SafeAreaView>
  );
}

const s = StyleSheet.create({
  wrap: { padding: 20, gap: 18, flexGrow: 1, justifyContent: 'center', alignItems: 'center' },
  top: { width: '100%', maxWidth: 460, paddingVertical: 6 },
  card: { width: '100%', maxWidth: 460, backgroundColor: colors.card, borderWidth: 1, borderColor: colors.line, borderRadius: 24, padding: 28, alignItems: 'center', gap: 10 },
  kicker: { fontSize: 13, fontWeight: '700', letterSpacing: 1, textTransform: 'uppercase', color: colors.mute },
  title: { fontSize: 24, fontWeight: '800', color: colors.ink, textAlign: 'center', letterSpacing: -0.4 },
  code: { fontSize: 52, fontWeight: '800', letterSpacing: 10, color: colors.ink, marginVertical: 6 },
  note: { fontSize: 15, lineHeight: 22, color: colors.mute, textAlign: 'center' },
  fine: { fontSize: 13, lineHeight: 20, color: colors.mute, textAlign: 'center', marginTop: 10 },
  actions: { width: '100%', maxWidth: 460 },
});
