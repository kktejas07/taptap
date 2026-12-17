import { Redirect, router, useLocalSearchParams } from 'expo-router';
import { StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { formatMinor } from '../lib/money';
import { PayAlternatives } from '../lib/PayAlternatives';
import { Rings } from '../lib/Rings';
import { useSession } from '../lib/session';
import { Button, colors } from '../lib/ui';

/** Shown when this shop cannot take a card tap yet (for example India before a SoftPOS partner is set up). */
export default function TapUnavailable() {
  const { amount } = useLocalSearchParams<{ amount?: string }>();
  const { config } = useSession();
  const minor = Number(amount);
  if (!config || !Number.isInteger(minor) || minor <= 0) return <Redirect href="/" />;
  return (
    <SafeAreaView style={s.wrap}>
      <View style={s.center}>
        <Text style={s.light}>Collecting</Text>
        <Text style={s.amount}>{formatMinor(minor, config.currency)}</Text>
      </View>
      <View style={[s.center, { opacity: 0.55 }]}><Rings /></View>
      <View style={s.center}>
        <Text style={s.title}>Card tap is not set up on this phone yet</Text>
        <Text style={s.light}>Use the customer&apos;s Tap Tap wallet, or take the payment by UPI / QR.</Text>
      </View>
      <View style={{ gap: 10 }}>
        <PayAlternatives amountMinor={minor} showQr onCreated={(id) => router.replace({ pathname: '/pay/[id]', params: { id } })} />
        <Button title="Back" kind="ghost" onDark onPress={() => router.back()} />
      </View>
    </SafeAreaView>
  );
}

const s = StyleSheet.create({
  wrap: { flex: 1, padding: 22, gap: 12, justifyContent: 'space-between', backgroundColor: colors.brand },
  center: { alignItems: 'center', gap: 8 },
  light: { color: '#fff', textAlign: 'center', fontSize: 15 },
  amount: { fontSize: 56, fontWeight: '800', color: '#fff', letterSpacing: -2 },
  title: { fontSize: 24, fontWeight: '800', color: '#fff', textAlign: 'center' },
});
