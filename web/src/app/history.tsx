import { router } from 'expo-router';
import { useEffect, useState } from 'react';
import { FlatList, RefreshControl, StyleSheet, Text, TouchableOpacity, View } from 'react-native';
import type { Payment } from '../lib/api';
import { formatMinor, methodLabel } from '../lib/money';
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
      ListHeaderComponent={err ? <Text accessibilityRole="alert" style={s.err}>{err} This list may be out of date.</Text> : undefined}
      ListEmptyComponent={busy || err ? undefined : <Text style={s.empty}>No payments yet.</Text>}
      ListFooterComponent={rows.length >= 100 ? <Text style={s.empty}>The last 100 payments. For older ones, the owner can export sales in Settings, GST and accounting.</Text> : undefined}
      renderItem={({ item }) => (
        <TouchableOpacity style={s.row} onPress={() => router.push({ pathname: '/pay/[id]', params: { id: item.id } })}>
          <View>
            <Text style={s.amt}>{formatMinor(item.amount_minor, item.currency)}</Text>
            <Text style={s.sub}>{methodLabel(item.method)}{item.created_at ? ` · ${new Date(item.created_at).toLocaleString()}` : ''}</Text>
          </View>
          <Text style={[s.state, item.state === 'captured' && { color: colors.ok }, item.state === 'declined' && { color: colors.bad }, item.needs_review && { color: colors.warn }]}>{item.needs_review ? 'Needs a check' : item.state.replace('_', ' ')}</Text>
        </TouchableOpacity>
      )} />
  );
}

const s = StyleSheet.create({
  row: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', padding: 16, borderBottomWidth: 1, borderBottomColor: colors.line, backgroundColor: '#fff' },
  amt: { fontSize: 18, fontWeight: '600', color: colors.ink },
  sub: { color: colors.mute, marginTop: 2 },
  state: { fontWeight: '600', color: colors.mute, textTransform: 'capitalize' },
  err: { textAlign: 'center', color: colors.bad, padding: 14 },
  empty: { paddingHorizontal: 20, paddingBottom: 30, textAlign: 'center', color: colors.mute, marginTop: 40 },
});
