import { Linking, ScrollView, StyleSheet, Text, View } from 'react-native';
import { Link } from 'expo-router';
import { colors } from '../lib/ui';

export function generateMetadata() {
  return { title: 'Support — Tap Tap' };
}

const SUPPORT_EMAIL = 'support@studentalumni.ai';

const QA: [string, string][] = [
  ['A customer paid but I do not see it', 'Open Payments and refresh. If a payment shows a check warning, do not hand over goods until support confirms.'],
  ['A payment was declined', "The customer's bank refused it. No money moved. Try again or use UPI QR."],
  ['How do I refund?', 'Open the payment, choose Refund, and enter your owner PIN if set. Staff phones cannot issue refunds.'],
  ['When do I get my money?', 'Payout timing is set by your payment provider. Sales by day shows what each day earned.'],
  ['I lost a staff phone', 'Go to Settings, Staff phones and remove it. To be safe, use Security to sign out of all phones.'],
  ['Can Tap Tap charge a customer automatically?', 'No. Every payment requires the customer to tap or scan in person. There is no autopay and no saved card.'],
];

function Logo() {
  return (
    <View style={s.logo}>
      <View style={[s.dot, { backgroundColor: colors.brand }]} />
      <View style={[s.dot, s.dotOverlap, { backgroundColor: colors.accent }]} />
      <Text style={s.wordmark}>tap tap</Text>
    </View>
  );
}

export default function Support() {
  return (
    <ScrollView style={{ flex: 1, backgroundColor: colors.bg }} contentContainerStyle={s.page}>
      <View style={s.header}>
        <View style={s.containerRow}>
          <Logo />
          <View style={s.nav}>
            <Link href="/landing/" style={s.navLink}>Landing</Link>
            <Link href="/privacy" style={s.navLink}>Privacy Policy</Link>
            <Link href="/" style={s.pill}>Open the app</Link>
          </View>
        </View>
      </View>

      <View style={s.main}>
        <Text style={s.title}>Tap Tap Support</Text>
        <Text style={s.subtitle}>Help for merchants using Tap Tap – Card & UPI Pay in India</Text>

        <View style={s.card}>
          <Text style={s.cardTitle}>Contact Us</Text>
          <Text style={s.cardBody}>
            Email <Text style={s.link} onPress={() => Linking.openURL(`mailto:${SUPPORT_EMAIL}`)}>{SUPPORT_EMAIL}</Text>
          </Text>
          <Text style={[s.cardBody, s.muted]}>Tap Tap staff will never ask for your sign-in code, device token, or owner PIN.</Text>
        </View>

        <Text style={s.h2}>Common Questions</Text>
        <View style={s.grid}>
          {QA.map(([q, a], index) => (
            <View key={q} style={[s.qaCard, index === QA.length - 1 && s.qaCardDark]}>
              <Text style={[s.qaTitle, index === QA.length - 1 && { color: '#fff' }]}>{q}</Text>
              <Text style={[s.qaBody, index === QA.length - 1 && { color: '#D5DAEA' }]}>{a}</Text>
            </View>
          ))}
        </View>

        <Text style={s.body}>
          Read our <Link href="/privacy" style={s.link}>Privacy Policy</Link> for how merchant and payment data is handled.
        </Text>
      </View>

      <View style={s.footer}>
        <View style={s.containerRow}>
          <Logo />
          <Text style={s.footerText}>© 2027 AXISS Group</Text>
        </View>
      </View>
    </ScrollView>
  );
}

const s = StyleSheet.create({
  page: { flexGrow: 1, backgroundColor: colors.bg },
  header: {
    backgroundColor: 'rgba(245,246,250,0.92)',
    borderBottomWidth: 1,
    borderBottomColor: colors.line,
    paddingVertical: 14,
    paddingHorizontal: 24,
  },
  containerRow: {
    width: '100%',
    maxWidth: 1160,
    alignSelf: 'center',
    flexDirection: 'row',
    flexWrap: 'wrap',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 16,
  },
  logo: { flexDirection: 'row', alignItems: 'center', gap: 10 },
  dot: { width: 26, height: 26, borderRadius: 13 },
  dotOverlap: { marginLeft: -17, opacity: 0.85 },
  wordmark: { fontSize: 24, fontWeight: '900', color: colors.ink, letterSpacing: -0.5 },
  nav: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: 22 },
  navLink: { color: colors.ink, fontSize: 15, fontWeight: '500' },
  pill: {
    backgroundColor: colors.ink,
    color: '#fff',
    paddingVertical: 11,
    paddingHorizontal: 20,
    borderRadius: 999,
    fontWeight: '700',
    overflow: 'hidden',
  },
  main: { width: '100%', maxWidth: 1160, alignSelf: 'center', paddingTop: 56, paddingBottom: 72, paddingHorizontal: 24 },
  title: { fontSize: 52, lineHeight: 54, fontWeight: '900', color: colors.ink, letterSpacing: -1.5 },
  subtitle: { marginTop: 14, fontSize: 19, lineHeight: 27, color: colors.mute },
  card: {
    marginTop: 34,
    backgroundColor: colors.card,
    borderWidth: 1,
    borderColor: colors.line,
    borderRadius: 24,
    padding: 26,
  },
  cardTitle: { fontSize: 24, fontWeight: '900', color: colors.ink },
  cardBody: { marginTop: 12, fontSize: 17, lineHeight: 25, color: '#2B3658' },
  muted: { color: colors.mute },
  h2: { marginTop: 48, fontSize: 36, lineHeight: 40, fontWeight: '900', color: colors.ink, letterSpacing: -0.8 },
  grid: { flexDirection: 'row', flexWrap: 'wrap', gap: 20, marginTop: 24 },
  qaCard: {
    flexBasis: 320,
    flexGrow: 1,
    backgroundColor: colors.card,
    borderWidth: 1,
    borderColor: colors.line,
    borderRadius: 24,
    padding: 26,
  },
  qaCardDark: { backgroundColor: colors.ink, borderColor: colors.ink },
  qaTitle: { fontSize: 20, lineHeight: 25, fontWeight: '900', color: colors.ink },
  qaBody: { marginTop: 10, fontSize: 16, lineHeight: 24, color: '#2B3658' },
  body: { marginTop: 28, fontSize: 17, lineHeight: 27, color: '#2B3658' },
  link: { color: colors.brand, fontWeight: '700' },
  footer: {
    backgroundColor: colors.card,
    borderTopWidth: 1,
    borderTopColor: colors.line,
    paddingVertical: 28,
    paddingHorizontal: 24,
  },
  footerText: { fontSize: 15, color: colors.mute },
});
