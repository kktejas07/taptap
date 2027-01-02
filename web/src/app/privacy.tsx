import { Linking, ScrollView, StyleSheet, Text, View } from 'react-native';
import { Link } from 'expo-router';
import { colors } from '../lib/ui';

export function generateMetadata() {
  return { title: 'Privacy Policy — Tap Tap' };
}

const SUPPORT_EMAIL = 'support@studentalumni.ai';

const SECTIONS: { title: string; bullets?: string[]; body?: string }[] = [
  {
    title: '1. Information We Collect',
    bullets: [
      'Merchant account & sign-in details: Merchant ID, business/shop name, country, and device authentication token used to connect your phone to your merchant account.',
      'Transaction & payment metadata: Payment ID, amount, currency (INR), payment method (such as UPI QR or Tap Tap wallet code), payment status, provider reference, and receipt details.',
      'What we do NOT store: Tap Tap does not store customer card numbers, CVVs, or UPI PINs.',
      "Camera access: When you choose to scan a customer's 6-digit Tap Tap code, the app uses your device camera solely to read the code in real time. Camera frames are not uploaded to our servers or stored as photos/videos.",
      'Email & business verification (web portal): If you onboard via the web app, we collect owner email, shop details, and the last 4 digits of the payout bank account as provided by you or our payment partner.',
    ],
  },
  {
    title: '2. How We Use Information',
    bullets: [
      'Authenticate your device and link it to your merchant account.',
      'Initiate, poll, verify, and display receipts for customer payments and refunds.',
      'Prevent fraud, abuse, and unauthorized access.',
      'Comply with Indian tax, accounting, and financial regulatory obligations.',
    ],
  },
  {
    title: '3. Sharing & Payment Partners',
    body: 'We share transaction details only as required to process payments and payouts with licensed payment gateway/processing partners (such as Razorpay) and infrastructure providers operating under confidentiality obligations, or when required by law. We do not sell personal data and do not run third-party advertising.',
  },
  {
    title: '4. Storage & Security',
    body: 'Network communication between the Tap Tap app and our API (https://taptap-api.studentalumni.ai) is encrypted over HTTPS/TLS. Device credentials are stored locally on your device so you stay connected to your merchant account until you sign out or remove the device.',
  },
  {
    title: '5. Data Retention & Deletion',
    body: `You can disconnect/sign out from the app under Settings at any time. To request deletion of your merchant account and personal data, email ${SUPPORT_EMAIL} or use the account deletion option in the web portal. Transaction and ledger records are retained for 8 years to satisfy tax, audit, and regulatory requirements.`,
  },
  {
    title: "6. Children's Privacy",
    body: 'Tap Tap is intended solely for adult merchants and businesses (18+) in India and is not directed at children.',
  },
  {
    title: '7. Your Rights & Grievance Officer (India)',
    body: `In accordance with the Digital Personal Data Protection Act, 2023 and applicable IT Rules, you may request access, correction, or deletion of your personal data, or raise a grievance, by contacting:\n\nGrievance Officer: Devender Vutukuru\nEmail: ${SUPPORT_EMAIL}`,
  },
  {
    title: '8. Changes to This Policy',
    body: 'We may update this Privacy Policy from time to time. Changes will be posted at this URL with an updated effective date.',
  },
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

export default function Privacy() {
  return (
    <ScrollView style={{ flex: 1, backgroundColor: colors.bg }} contentContainerStyle={s.page}>
      <View style={s.header}>
        <View style={s.containerRow}>
          <Logo />
          <View style={s.nav}>
            <Link href="/landing/" style={s.navLink}>Landing</Link>
            <Link href="/support" style={s.navLink}>Support</Link>
            <Link href="/" style={s.pill}>Open the app</Link>
          </View>
        </View>
      </View>

      <View style={s.main}>
        <Text style={s.title}>Privacy Policy</Text>
        <Text style={s.subtitle}>Tap Tap – Card & UPI Pay (India)</Text>
        <View style={s.meta}>
          <Text style={s.metaText}>Effective date: 1 January 2027</Text>
          <Text style={s.metaText}>Operator: AXISS Group</Text>
        </View>
        <Text style={s.body}>
          This Privacy Policy explains how AXISS Group (“Tap Tap”, “we”, “us”) collects, uses, stores, and protects
          information when you use the Tap Tap – Card & UPI Pay mobile application (package ID: com.axiss.tappay)
          and related web services in India.
        </Text>

        {SECTIONS.map((section) => (
          <View key={section.title} style={s.section}>
            <Text style={s.h2}>{section.title}</Text>
            {section.bullets?.map((bullet) => (
              <View key={bullet} style={s.bulletRow}>
                <Text style={s.bulletDot}>•</Text>
                <Text style={[s.body, s.bullet]}>{bullet}</Text>
              </View>
            ))}
            {section.body ? <Text style={s.body}>{section.body}</Text> : null}
          </View>
        ))}

        <View style={s.card}>
          <Text style={s.cardTitle}>Questions about this policy?</Text>
          <Text style={s.cardBody}>
            Email <Text style={s.link} onPress={() => Linking.openURL(`mailto:${SUPPORT_EMAIL}`)}>{SUPPORT_EMAIL}</Text>
            {' '}or visit <Link href="/support" style={s.link}>Support</Link>.
          </Text>
        </View>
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
  main: { width: '100%', maxWidth: 860, alignSelf: 'center', paddingTop: 56, paddingBottom: 72, paddingHorizontal: 24 },
  title: { fontSize: 52, lineHeight: 54, fontWeight: '900', color: colors.ink, letterSpacing: -1.5 },
  subtitle: { marginTop: 14, fontSize: 19, color: colors.mute },
  meta: { marginTop: 24, gap: 4 },
  metaText: { fontSize: 16, lineHeight: 24, fontWeight: '700', color: colors.ink },
  body: { marginTop: 18, fontSize: 17, lineHeight: 27, color: '#2B3658' },
  section: { marginTop: 42, borderTopWidth: 1, borderTopColor: colors.line, paddingTop: 28 },
  h2: { fontSize: 27, lineHeight: 32, fontWeight: '900', color: colors.ink, letterSpacing: -0.4 },
  bulletRow: { flexDirection: 'row', gap: 10, marginTop: 12 },
  bulletDot: { fontSize: 17, lineHeight: 27, color: colors.brand, fontWeight: '900' },
  bullet: { flex: 1, marginTop: 0 },
  card: {
    marginTop: 44,
    backgroundColor: colors.card,
    borderWidth: 1,
    borderColor: colors.line,
    borderRadius: 24,
    padding: 26,
  },
  cardTitle: { fontSize: 21, fontWeight: '900', color: colors.ink },
  cardBody: { marginTop: 10, fontSize: 16, lineHeight: 24, color: '#2B3658' },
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
