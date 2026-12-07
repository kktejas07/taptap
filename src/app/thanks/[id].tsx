import { router, useLocalSearchParams } from 'expo-router';
import { useEffect, useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import type { Payment } from '../../lib/api';
import { LogoMark } from '../../lib/Logo';
import { formatMinor } from '../../lib/money';
import { useSession } from '../../lib/session';
import { Button, colors } from '../../lib/ui';

/** Shown to the customer after a sale: turn the phone around. */
export default function Thanks() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const { api } = useSession();
  const [p, setP] = useState<Payment | null>(null);
  useEffect(() => { api!.getPayment(id).then(setP).catch(() => {}); }, [api, id]);

  return (
    <SafeAreaView style={s.wrap}>
      <Text style={s.mute}>Turn the phone to your customer</Text>
      <View style={s.mid}>
        <LogoMark size={96} />
        <Text style={s.title}>Thank you!</Text>
        {p && <Text style={s.body}>Your payment of <Text style={{ fontWeight: '800' }}>{formatMinor(p.amount_minor, p.currency)}</Text> was received.</Text>}
        <Text style={s.mute}>Nothing was saved from your card or UPI app. Tap Tap cannot charge you again unless you tap or scan again.</Text>
      </View>
      <View style={{ gap: 12 }}>
        <Button title="Rate your visit" onPress={() => router.replace({ pathname: '/feedback/[id]', params: { id } })} />
        <Button title="Done" kind="ghost" onPress={() => router.replace('/')} />
      </View>
    </SafeAreaView>
  );
}

const s = StyleSheet.create({
  wrap: { flex: 1, padding: 22, backgroundColor: '#fff', justifyContent: 'space-between' },
  mid: { alignItems: 'center', gap: 16 },
  title: { fontSize: 52, fontWeight: '800', color: colors.ink, letterSpacing: -1.5 },
  body: { fontSize: 20, color: colors.ink, textAlign: 'center' },
  mute: { color: colors.mute, textAlign: 'center', fontSize: 15 },
});
