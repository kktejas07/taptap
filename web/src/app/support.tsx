import { Linking, ScrollView, Text, View } from 'react-native';
import { Link } from 'expo-router';
import { form } from '../lib/ui';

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

export default function Support() {
  return (
    <ScrollView contentContainerStyle={form.wrap}>
      <Text style={form.h1}>Tap Tap Support</Text>
      <Text style={form.mute}>Help for merchants using Tap Tap – Card &amp; UPI Pay in India</Text>

      <Text style={[form.h1, { fontSize: 22, marginTop: 18 }]}>Contact Us</Text>
      <Text style={form.body}>
        Email:{' '}
        <Text style={{ color: '#2447F9' }} onPress={() => Linking.openURL(`mailto:${SUPPORT_EMAIL}`)}>{SUPPORT_EMAIL}</Text>
      </Text>
      <Text style={form.mute}>Tap Tap staff will never ask for your sign-in code, device token, or owner PIN.</Text>

      <Text style={[form.h1, { fontSize: 22, marginTop: 18 }]}>Common Questions</Text>
      <View style={{ gap: 16 }}>
        {QA.map(([q, a]) => (
          <View key={q}>
            <Text style={[form.body, { fontWeight: '700' }]}>{q}</Text>
            <Text style={form.mute}>{a}</Text>
          </View>
        ))}
      </View>

      <View style={{ marginTop: 24 }}>
        <Link href="/privacy" style={{ color: '#2447F9', fontSize: 15 }}>Privacy Policy</Link>
      </View>
      <Text style={form.mute}>© 2027 AXISS Group</Text>
    </ScrollView>
  );
}
