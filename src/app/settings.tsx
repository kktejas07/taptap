import Constants from 'expo-constants';
import { router } from 'expo-router';
import { useEffect, useState } from 'react';
import { Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { useSession } from '../lib/session';
import { Button, colors } from '../lib/ui';

export default function Settings() {
  const { api, config, signOut } = useSession();
  const [name, setName] = useState('');
  const [confirm, setConfirm] = useState(false);
  useEffect(() => { api?.merchant().then((m) => setName(m.name)).catch(() => {}); }, [api]);
  if (!config) return null;

  const initials = (name || 'Shop').split(/\s+/).map((w) => w[0]).slice(0, 2).join('').toUpperCase();
  return (
    <ScrollView contentContainerStyle={s.wrap}>
      <View style={s.head}>
        <View style={s.avatar}><Text style={s.avatarText}>{initials}</Text></View>
        <View style={{ flex: 1 }}>
          <Text style={s.name}>{name || 'Your shop'}</Text>
          <Text style={s.mute}>{config.country} · {config.currency} · Staff phone</Text>
        </View>
      </View>
      <View style={s.card}>
        <Row title="Today" sub="Sales, refunds and net" onPress={() => router.push('/today')} />
        <Row title="Payments" sub="Every sale taken on this shop" onPress={() => router.push('/history')} />
        <Row title="Refer a shop" sub="Share your code with another owner" onPress={() => router.push('/refer')} />
        <Row title="Connection" sub={config.baseUrl} onPress={() => router.push('/setup')} last />
      </View>
      <Text style={s.note}>This phone can take payments and see today. It cannot refund or change bank details. Tap Tap never takes a payment on its own.</Text>
      {confirm ? (
        <View style={{ gap: 10 }}>
          <Text style={s.warn}>Disconnect this phone from the shop? You will need a new device token to connect again.</Text>
          <Button title="Yes, disconnect" onPress={async () => { await signOut(); router.replace('/'); }} />
          <Button title="Keep connected" kind="ghost" onPress={() => setConfirm(false)} />
        </View>
      ) : <Button title="Disconnect this phone" kind="ghost" onPress={() => setConfirm(true)} />}
      <Text style={s.mute}>Tap Tap {Constants.expoConfig?.version ?? ''}</Text>
    </ScrollView>
  );
}

function Row({ title, sub, onPress, last }: { title: string; sub: string; onPress: () => void; last?: boolean }) {
  return (
    <Pressable accessibilityRole="button" onPress={onPress} style={[s.row, !last && s.line]}>
      <View style={{ flex: 1 }}><Text style={s.rowTitle}>{title}</Text><Text style={s.mute} numberOfLines={1}>{sub}</Text></View>
      <Text style={s.chev}>›</Text>
    </Pressable>
  );
}

const s = StyleSheet.create({
  wrap: { padding: 20, gap: 16 },
  head: { flexDirection: 'row', alignItems: 'center', gap: 14 },
  avatar: { width: 56, height: 56, borderRadius: 28, backgroundColor: colors.brand, alignItems: 'center', justifyContent: 'center' },
  avatarText: { color: '#fff', fontWeight: '800', fontSize: 20 },
  name: { fontSize: 21, fontWeight: '800', color: colors.ink },
  card: { backgroundColor: colors.card, borderRadius: 22, borderWidth: 1, borderColor: colors.line, paddingHorizontal: 18 },
  row: { flexDirection: 'row', alignItems: 'center', gap: 12, paddingVertical: 14, minHeight: 60 },
  line: { borderBottomWidth: 1, borderBottomColor: colors.line },
  rowTitle: { fontWeight: '700', fontSize: 17, color: colors.ink },
  chev: { fontSize: 26, color: colors.mute },
  mute: { color: colors.mute, fontSize: 14 },
  note: { color: colors.mute, fontSize: 14, textAlign: 'center' },
  warn: { color: colors.warn, textAlign: 'center' },
});
