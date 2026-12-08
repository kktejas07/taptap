import { router } from 'expo-router';
import { useEffect, useState } from 'react';
import { FlatList, RefreshControl, StyleSheet, Text, TouchableOpacity, View } from 'react-native';
import type { Payment } from '../lib/api';
import { formatMinor } from '../lib/money';
import { useSession } from '../lib/session';
import { colors } from '../lib/ui';

export default function History() {
  const { api } = useSession();
  const [rows, setRows] = useState<Payment[]>([]);
  const [busy, setBusy] = useState(true);
  const [err, setErr] = useState('');
  const [nonce, setNonce] = useState(0);
  useEffect(() => {
    let live = true;
    api!.listPayments()
      .then((data) => { if (live) { setRows(data); setErr(''); } })
      .catch((e: any) => { if (live) setErr(e.message); })
      .finally(() => { if (live) setBusy(false); });
    return () => { live = false; };
  }, [api, nonce]);
  const load = () => { setBusy(true); setNonce((n) => n + 1); };

  return (
    <FlatList data={rows} keyExtractor={(r) => r.id} refreshControl={<RefreshControl refreshing={busy} onRefresh={load} />}
      ListEmptyComponent={<Text style={s.empty}>{err || 'No payments yet.'}</Text>}
      renderItem={({ item }) => (
        <TouchableOpacity style={s.row} onPress={() => router.push({ pathname: '/pay/[id]', params: { id: item.id } })}>
          <View>
            <Text style={s.amt}>{formatMinor(item.amount_minor, item.currency)}</Text>
            <Text style={s.sub}>{item.method === 'card_tap' ? 'Card tap' : item.method === 'taptap' ? 'Tap Tap' : 'UPI'}</Text>
          </View>
          <Text style={[s.state, item.state === 'captured' && { color: colors.ok }, item.state === 'declined' && { color: colors.bad }]}>{item.state.replace('_', ' ')}</Text>
        </TouchableOpacity>
      )} />
  );
}

const s = StyleSheet.create({
  row: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', padding: 16, borderBottomWidth: 1, borderBottomColor: colors.line, backgroundColor: '#fff' },
  amt: { fontSize: 18, fontWeight: '600', color: colors.ink },
  sub: { color: colors.mute, marginTop: 2 },
  state: { fontWeight: '600', color: colors.mute, textTransform: 'capitalize' },
  empty: { textAlign: 'center', color: colors.mute, marginTop: 40 },
});
