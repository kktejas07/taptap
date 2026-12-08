import { useEffect, useState } from 'react';
import { ScrollView, Text, View } from 'react-native';
import type { Daily } from '../lib/api';
import { formatMinor } from '../lib/money';
import { useSession } from '../lib/session';
import { colors, form } from '../lib/ui';

export default function DailyTotals() {
  const { api } = useSession();
  const [d, setD] = useState<Daily | null>(null);
  const [err, setErr] = useState('');
  useEffect(() => {
    let live = true;
    api!.daily(7).then((r) => { if (live) setD(r); }).catch((e: any) => { if (live) setErr(e.message); });
    return () => { live = false; };
  }, [api]);

  return (
    <ScrollView contentContainerStyle={form.wrap}>
      <Text style={form.mute}>Net sales for the last 7 days (UTC days). When the money reaches your bank is set by your payment provider.</Text>
      {!!err && <Text style={form.err}>{err}</Text>}
      <View style={form.card}>
        {!d ? <Text style={[form.mute, { paddingVertical: 14 }]}>Loading…</Text> : d.data.map((row, i) => (
          <View key={row.date} style={[{ flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', paddingVertical: 13 }, i < d.data.length - 1 && { borderBottomWidth: 1, borderBottomColor: colors.line }]}>
            <View>
              <Text style={{ fontWeight: '700', fontSize: 18, color: colors.ink }}>{formatMinor(row.net_minor, d.currency)}</Text>
              <Text style={form.mute}>{new Date(row.date + 'T00:00:00Z').toLocaleDateString(undefined, { weekday: 'short', day: 'numeric', month: 'short', timeZone: 'UTC' })} · {row.payments_captured} payments</Text>
            </View>
            {row.refunded_minor > 0 && <Text style={form.mute}>{formatMinor(row.refunded_minor, d.currency)} refunded</Text>}
          </View>
        ))}
      </View>
    </ScrollView>
  );
}
