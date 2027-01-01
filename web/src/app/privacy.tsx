import { Linking, ScrollView, Text, View } from 'react-native';
import { Link } from 'expo-router';
import { form } from '../lib/ui';

export function generateMetadata() {
  return { title: 'Privacy Policy — Tap Tap' };
}

const SUPPORT_EMAIL = 'support@studentalumni.ai';

function H({ children }: { children: string }) {
  return <Text style={[form.h1, { fontSize: 22, marginTop: 18 }]}>{children}</Text>;
}

export default function Privacy() {
  return (
    <ScrollView contentContainerStyle={form.wrap}>
      <Text style={form.h1}>Privacy Policy</Text>
      <Text style={form.mute}>Tap Tap – Card &amp; UPI Pay (India)</Text>
      <Text style={form.body}>
        Effective date: 1 January 2027{'\n'}
        Operator: AXISS Group
      </Text>
      <Text style={form.body}>
        This Privacy Policy explains how AXISS Group (&quot;Tap Tap&quot;, &quot;we&quot;, &quot;us&quot;) collects, uses, stores, and protects
        information when you use the Tap Tap – Card &amp; UPI Pay mobile application (package ID: com.axiss.tappay)
        and related web services in India.
      </Text>

      <H>1. Information We Collect</H>
      <Text style={form.body}>• Merchant account &amp; sign-in details: Merchant ID, business/shop name, country, and device authentication token used to connect your phone to your merchant account.</Text>
      <Text style={form.body}>• Transaction &amp; payment metadata: Payment ID, amount, currency (INR), payment method (such as UPI QR or Tap Tap wallet code), payment status, provider reference, and receipt details.</Text>
      <Text style={form.body}>• What we do NOT store: Tap Tap does not store customer card numbers, CVVs, or UPI PINs.</Text>
      <Text style={form.body}>• Camera access: When you choose to scan a customer&apos;s 6-digit Tap Tap code, the app uses your device camera solely to read the code in real time. Camera frames are not uploaded to our servers or stored as photos/videos.</Text>
      <Text style={form.body}>• Email &amp; business verification (web portal): If you onboard via the web app, we collect owner email, shop details, and the last 4 digits of the payout bank account as provided by you or our payment partner.</Text>

      <H>2. How We Use Information</H>
      <Text style={form.body}>• Authenticate your device and link it to your merchant account.</Text>
      <Text style={form.body}>• Initiate, poll, verify, and display receipts for customer payments and refunds.</Text>
      <Text style={form.body}>• Prevent fraud, abuse, and unauthorized access.</Text>
      <Text style={form.body}>• Comply with Indian tax, accounting, and financial regulatory obligations.</Text>

      <H>3. Sharing &amp; Payment Partners</H>
      <Text style={form.body}>
        We share transaction details only as required to process payments and payouts with licensed payment
        gateway/processing partners (such as Razorpay) and infrastructure providers operating under confidentiality
        obligations, or when required by law. We do not sell personal data and do not run third-party advertising.
      </Text>

      <H>4. Storage &amp; Security</H>
      <Text style={form.body}>
        Network communication between the Tap Tap app and our API (https://taptap-api.studentalumni.ai) is encrypted
        over HTTPS/TLS. Device credentials are stored locally on your device so you stay connected to your merchant
        account until you sign out or remove the device.
      </Text>

      <H>5. Data Retention &amp; Deletion</H>
      <Text style={form.body}>
        You can disconnect/sign out from the app under Settings at any time. To request deletion of your merchant
        account and personal data, email{' '}
        <Text style={{ color: '#2447F9' }} onPress={() => Linking.openURL(`mailto:${SUPPORT_EMAIL}`)}>{SUPPORT_EMAIL}</Text>{' '}
        or use the account deletion option in the web portal. Transaction and ledger records are retained for 8 years
        to satisfy tax, audit, and regulatory requirements.
      </Text>

      <H>6. Children&apos;s Privacy</H>
      <Text style={form.body}>Tap Tap is intended solely for adult merchants and businesses (18+) in India and is not directed at children.</Text>

      <H>7. Your Rights &amp; Grievance Officer (India)</H>
      <Text style={form.body}>
        In accordance with the Digital Personal Data Protection Act, 2023 and applicable IT Rules, you may request
        access, correction, or deletion of your personal data, or raise a grievance, by contacting:{'\n\n'}
        Grievance Officer: Devender Vutukuru{'\n'}
        Email: <Text style={{ color: '#2447F9' }} onPress={() => Linking.openURL(`mailto:${SUPPORT_EMAIL}`)}>{SUPPORT_EMAIL}</Text>
      </Text>

      <H>8. Changes to This Policy</H>
      <Text style={form.body}>We may update this Privacy Policy from time to time. Changes will be posted at this URL with an updated effective date.</Text>

      <View style={{ marginTop: 24 }}>
        <Link href="/support" style={{ color: '#2447F9', fontSize: 15 }}>Support</Link>
      </View>
      <Text style={form.mute}>© 2027 AXISS Group</Text>
    </ScrollView>
  );
}
