import { router } from 'expo-router';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Logo } from '../lib/Logo';
import { useSession } from '../lib/session';
import { colors, form } from '../lib/ui';

/** First screen after a new sign-in: run a shop, or pay shops with Tap Tap. */
export default function Start() {
  const { config, save } = useSession();
  if (!config) return null;
  return (
    <SafeAreaView style={[form.wrap, { justifyContent: 'space-between' }]}>
      <Logo />
      <View style={{ gap: 14 }}>
        <Text style={[form.h1, { fontSize: 36 }]}>How will you use Tap Tap?</Text>
        <Choice title="I run a shop" sub="Take card, UPI and Tap Tap payments on this phone" onPress={() => router.replace('/onboarding/business')} />
        <Choice title="I want to pay with Tap Tap" sub="Show a code at the counter and approve each payment yourself"
          onPress={async () => { await save({ ...config, role: 'customer' }); router.replace('/wallet'); }} />
      </View>
      <Text style={[form.mute, { textAlign: 'center' }]}>You can do both later from Settings.</Text>
    </SafeAreaView>
  );
}

function Choice({ title, sub, onPress }: { title: string; sub: string; onPress: () => void }) {
  return (
    <Pressable accessibilityRole="button" onPress={onPress} style={s.choice}>
      <View style={{ flex: 1 }}><Text style={s.title}>{title}</Text><Text style={form.mute}>{sub}</Text></View>
      <Text style={{ fontSize: 26, color: colors.brand }}>›</Text>
    </Pressable>
  );
}

const s = StyleSheet.create({
  choice: { backgroundColor: colors.card, borderWidth: 1, borderColor: colors.line, borderRadius: 22, padding: 20, flexDirection: 'row', alignItems: 'center', gap: 12 },
  title: { fontSize: 20, fontWeight: '800', color: colors.ink },
});
