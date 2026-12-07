import { router } from 'expo-router';
import { useEffect, useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { PaidArt, ShieldArt, TapArt } from '../lib/Art';
import { Logo } from '../lib/Logo';
import { hasSeenWelcome, markWelcomeSeen } from '../lib/storage';
import { Button, colors } from '../lib/ui';

const SLIDES = [
  { title: 'Your phone is the card machine', text: 'Take card taps and UPI payments with the phone you already own. No reader to buy or charge.' },
  { title: 'Money moves only when your customer pays in person', text: 'Tap Tap can never take money from anyone on its own.' },
  { title: 'See the day at a glance', text: 'Sales, refunds and net for today, split by card and UPI, as each payment lands.' },
];
const RULES: [boolean, string, string][] = [
  [true, 'Customer taps a card or scans the QR', 'The only way a payment starts'],
  [false, 'No automatic payments', 'Nothing is charged later or every month'],
  [false, 'No saved cards', 'No card is kept to be charged again'],
];

export default function Welcome() {
  const [i, setI] = useState(0);
  const [checked, setChecked] = useState(false);
  useEffect(() => { hasSeenWelcome().then((seen) => (seen ? router.replace('/sign-in') : setChecked(true))); }, []);
  if (!checked) return null;

  const finish = async () => { await markWelcomeSeen(); router.replace('/sign-in'); };
  const slide = SLIDES[i];
  return (
    <SafeAreaView style={s.wrap}>
      <Logo />
      <View style={s.mid}>
        <View style={s.art}>{i === 0 ? <TapArt /> : i === 1 ? <ShieldArt /> : <PaidArt />}</View>
        <Text style={[s.title, i === 1 && { fontSize: 30 }]}>{slide.title}</Text>
        <Text style={s.text}>{slide.text}</Text>
        {i === 1 && (
          <View style={s.card}>
            {RULES.map(([ok, title, sub], n) => (
              <View key={title} style={[s.rule, n < 2 && s.ruleLine]}>
                <View style={[s.badge, { backgroundColor: ok ? colors.brand : '#FDE3E3' }]}>
                  <Text style={{ color: ok ? '#fff' : '#8A1010', fontWeight: '800', fontSize: 18 }}>{ok ? '✓' : '✕'}</Text>
                </View>
                <View style={{ flex: 1 }}><Text style={s.ruleTitle}>{title}</Text><Text style={s.ruleSub}>{sub}</Text></View>
              </View>
            ))}
          </View>
        )}
        <View style={s.dots} accessibilityLabel={`Slide ${i + 1} of 3`}>
          {SLIDES.map((_, n) => <View key={n} style={[s.dot, n === i && { backgroundColor: colors.brand }]} />)}
        </View>
      </View>
      <View style={{ gap: 12 }}>
        <Button title={i < 2 ? 'Next' : 'Get started'} onPress={() => (i < 2 ? setI(i + 1) : finish())} />
        {i < 2 && <Button title="Skip" kind="ghost" onPress={finish} />}
      </View>
    </SafeAreaView>
  );
}

const s = StyleSheet.create({
  wrap: { flex: 1, padding: 22, backgroundColor: colors.bg, justifyContent: 'space-between' },
  mid: { alignItems: 'center', gap: 16 },
  art: { height: 190, alignItems: 'center', justifyContent: 'center' },
  title: { fontSize: 36, fontWeight: '800', color: colors.ink, textAlign: 'center', letterSpacing: -1 },
  text: { fontSize: 17, color: colors.mute, textAlign: 'center' },
  card: { alignSelf: 'stretch', backgroundColor: colors.card, borderRadius: 22, borderWidth: 1, borderColor: colors.line, paddingHorizontal: 16 },
  rule: { flexDirection: 'row', alignItems: 'center', gap: 12, paddingVertical: 12 },
  ruleLine: { borderBottomWidth: 1, borderBottomColor: colors.line },
  badge: { width: 38, height: 38, borderRadius: 19, alignItems: 'center', justifyContent: 'center' },
  ruleTitle: { fontWeight: '700', color: colors.ink, fontSize: 16 },
  ruleSub: { color: colors.mute, fontSize: 13 },
  dots: { flexDirection: 'row', gap: 8 },
  dot: { width: 10, height: 10, borderRadius: 5, backgroundColor: '#C5CBDC' },
});
