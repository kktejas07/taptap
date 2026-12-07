import { useEffect, useState } from 'react';
import { RefreshControl, ScrollView, Share, StyleSheet, Text, View } from 'react-native';
import type { Referral } from '../lib/api';
import { formatMinor } from '../lib/money';
import { useSession } from '../lib/session';
import { Button, colors } from '../lib/ui';

export default function Refer() {
  const { api } = useSession();
  const [r, setR] = useState<Referral | null>(null);
  const [busy, setBusy] = useState(true);
  const [err, setErr] = useState('');
  const [nonce, setNonce] = useState(0);
  useEffect(() => {
    let live = true;
    api!.referral()
      .then((data) => { if (live) { setR(data); setErr(''); } })
      .catch((e: any) => { if (live) setErr(e.message); })
      .finally(() => { if (live) setBusy(false); });
    return () => { live = false; };
  }, [api, nonce]);
  const load = () => { setBusy(true); setNonce((n) => n + 1); };

  const bonus = r?.bonus_minor ? formatMinor(r.bonus_minor, r.currency) : null;
  return (
    <ScrollView contentContainerStyle={s.wrap} refreshControl={<RefreshControl refreshing={busy} onRefresh={load} />}>
      {!!err && <Text style={s.err}>{err}</Text>}
      {r && (
        <>
          <Text style={s.title}>{bonus ? `Invite a shop. Get ${bonus}.` : 'Invite a shop to Tap Tap'}</Text>
          <Text style={s.body}>Share your code with another shop owner. It counts once they join and take their first payment.</Text>
          <View style={s.code}><Text style={s.mute}>Your code</Text><Text selectable style={s.codeText}>{r.code}</Text></View>
          <View style={s.stats}>
            <Stat n={String(r.joined)} label="Joined" />
            <Stat n={String(r.qualified)} label="First payment taken" />
            <Stat n={formatMinor(r.owed_minor, r.currency)} label="Bonus earned" />
          </View>
          <Button title="Share my code" onPress={() => Share.share({
            message: `I take card and UPI payments on my phone with Tap Tap. Join with my code ${r.code}.`,
          }).catch(() => {})} />
          <Text style={s.mute}>Bonuses are tracked here and paid out by Tap Tap separately.</Text>
        </>
      )}
    </ScrollView>
  );
}

function Stat({ n, label }: { n: string; label: string }) {
  return <View style={s.stat}><Text style={s.statN}>{n}</Text><Text style={s.mute}>{label}</Text></View>;
}

const s = StyleSheet.create({
  wrap: { padding: 20, gap: 16 },
  title: { fontSize: 36, fontWeight: '800', color: colors.ink, letterSpacing: -1 },
  body: { fontSize: 16, color: colors.ink },
  code: { backgroundColor: colors.card, borderWidth: 2, borderStyle: 'dashed', borderColor: '#C5CBDC', borderRadius: 16, padding: 16, alignItems: 'center', gap: 4 },
  codeText: { fontSize: 28, fontWeight: '800', color: colors.ink, letterSpacing: 2 },
  stats: { flexDirection: 'row', gap: 8 },
  stat: { flex: 1, backgroundColor: colors.card, borderRadius: 16, padding: 12, alignItems: 'center', gap: 2 },
  statN: { fontSize: 20, fontWeight: '800', color: colors.ink },
  mute: { color: colors.mute, textAlign: 'center', fontSize: 13 },
  err: { color: colors.bad, textAlign: 'center' },
});
