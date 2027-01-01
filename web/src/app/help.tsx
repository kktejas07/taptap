import { useState } from 'react';
import { Pressable, ScrollView, Text, View } from 'react-native';
import { colors, form } from '../lib/ui';

const QA: [string, string][] = [
  ['A customer paid but I do not see it', 'Open Payments and pull down to refresh. If it shows a check warning, do not hand over goods until support confirms.'],
  ['A payment was declined', "The customer's bank refused it. No money moved. Try again or use UPI QR."],
  ['How do I refund?', 'Open the payment, choose Refund and enter your owner PIN if you set one. Staff phones cannot refund.'],
  ['When do I get my money?', 'Payout timing is set by your payment provider. Sales by day shows what each day earned.'],
  ['I lost a staff phone', 'Go to Settings, Staff phones and remove it. To be safe, use Security to sign out of all phones.'],
  ['Can Tap Tap charge a customer automatically?', 'No. Every payment needs the customer to tap or scan in person. There is no autopay and no saved card.'],
];

export default function Help() {
  const [open, setOpen] = useState<number | null>(0);
  return (
    <ScrollView contentContainerStyle={form.wrap}>
      <Text style={form.h1}>How can we help?</Text>
      <Text style={form.section}>Common questions</Text>
      <View style={form.card}>
        {QA.map(([q, a], i) => (
          <Pressable key={q} accessibilityRole="button" accessibilityState={{ expanded: open === i }} onPress={() => setOpen(open === i ? null : i)}
            style={[{ paddingVertical: 14 }, i < QA.length - 1 && { borderBottomWidth: 1, borderBottomColor: colors.line }]}>
            <Text style={{ fontWeight: '700', fontSize: 16, color: colors.ink }}>{q}</Text>
            {open === i && <Text style={[form.mute, { marginTop: 6, fontSize: 15 }]}>{a}</Text>}
          </Pressable>
        ))}
      </View>
      <Text style={[form.mute, { textAlign: 'center' }]}>Tap Tap staff will never ask for your sign-in code or PIN.</Text>
    </ScrollView>
  );
}
