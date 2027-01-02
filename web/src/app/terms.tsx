import { ScrollView, Text, View } from 'react-native';
import { Link } from 'expo-router';
import { form } from '../lib/ui';

const POINTS = [
  'Tap Tap takes a payment only when your customer taps or scans. There is no autopay.',
  'We do not store card numbers or UPI PINs.',
  'We keep your email, shop details, the last 4 digits of your bank account, and a record of each payment and refund.',
  'ID and face checks are optional, and a person makes the decision. The pictures are read once and not stored. We keep the type of ID, the last 4 characters of its number, the face measurements and the result, also after you delete your account.',
  'Your payment provider checks your business and pays out to your bank.',
  'You can delete your account in Settings at any time. Payment records are kept as the law requires.',
];

export default function Terms() {
  return (
    <ScrollView contentContainerStyle={form.wrap}>
      <Text style={form.h1}>Terms and privacy, in short</Text>
      <View style={{ gap: 10 }}>
        {POINTS.map((p) => <Text key={p} style={form.body}>•  {p}</Text>)}
      </View>
      <Text style={form.mute}>
        This is a plain-language summary. Read the full{' '}
        <Link href="/privacy" style={{ color: '#2447F9' }}>Privacy Policy</Link> and{' '}
        <Link href="/support" style={{ color: '#2447F9' }}>Support</Link> pages for details.
      </Text>
    </ScrollView>
  );
}
