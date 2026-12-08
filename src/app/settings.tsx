import Constants from 'expo-constants';
import { router } from 'expo-router';
import { useEffect, useState } from 'react';
import { ScrollView, StyleSheet, Text, View } from 'react-native';
import type { Me } from '../lib/api';
import { useSession } from '../lib/session';
import { Button, RowLink, colors, form } from '../lib/ui';

export default function Settings() {
  const { api, config, isOwner, signOut } = useSession();
  const [me, setMe] = useState<Me | null>(null);
  const [confirm, setConfirm] = useState(false);
  useEffect(() => {
    let live = true;
    api?.me().then((m) => { if (live) setMe(m); }).catch(() => {});
    return () => { live = false; };
  }, [api]);
  if (!config) return null;

  const shop = me?.merchant?.name ?? 'Your shop';
  const bank = me?.merchant?.bank;
  const who = isOwner ? (me?.user?.name || config.email || 'Owner') : (me?.label || 'Staff phone');
  const initials = shop.split(/\s+/).map((w) => w[0]).slice(0, 2).join('').toUpperCase();
  const leave = async () => { try { await api?.logout(); } catch { /* sign out locally anyway */ } await signOut(); router.replace('/'); };

  return (
    <ScrollView contentContainerStyle={form.wrap}>
      <View style={s.head}>
        <View style={s.avatar}><Text style={s.avatarText}>{initials}</Text></View>
        <View style={{ flex: 1 }}>
          <Text style={s.name}>{shop}</Text>
          <Text style={form.mute}>{who} · {isOwner ? 'Owner' : 'Staff'} · {config.currency}</Text>
        </View>
      </View>

      {isOwner && (
        <View style={form.card}>
          <RowLink title="Profile" sub={config.email} onPress={() => router.push('/profile')} />
          <RowLink title="Bank account" sub={bank ? `Account ending ${bank.last4} · ${bank.status === 'verified' ? 'Verified' : 'Waiting for provider check'}` : 'Not added yet'} onPress={() => router.push('/onboarding/bank')} />
          <RowLink title="Staff phones" sub="Add or remove phones" onPress={() => router.push('/staff')} />
          <RowLink title="Security" sub="Owner PIN, staff limit, sign out all" onPress={() => router.push('/security')} />
          <RowLink title="Notifications" sub="What Tap Tap tells you about" onPress={() => router.push('/notifications')} last />
        </View>
      )}
      <View style={form.card}>
        {isOwner && <RowLink title="Pay with Tap Tap" sub="Show your code to pay at another shop" onPress={() => router.push('/wallet')} />}
        <RowLink title="Sales by day" sub="The last 7 days" onPress={() => router.push('/daily')} />
        <RowLink title="Refer a shop" sub="Share your code with another owner" onPress={() => router.push('/refer')} />
        <RowLink title="Help" sub="Common questions" onPress={() => router.push('/help')} />
        <RowLink title="Terms and privacy" onPress={() => router.push('/terms')} last />
      </View>
      {!isOwner && <Text style={[form.mute, { textAlign: 'center' }]}>This phone can take payments and see today. It cannot refund or change bank details.</Text>}

      {confirm ? (
        <View style={{ gap: 10 }}>
          <Text style={[form.body, { textAlign: 'center' }]}>{isOwner ? 'Sign out of this phone?' : 'Disconnect this phone from the shop? You will need a new code from the owner.'}</Text>
          <Button title="Yes, sign out" onPress={leave} />
          <Button title="Stay signed in" kind="ghost" onPress={() => setConfirm(false)} />
        </View>
      ) : <Button title="Sign out" kind="ghost" onPress={() => setConfirm(true)} />}
      {isOwner && <Text accessibilityRole="button" onPress={() => router.push('/delete-account')} style={s.del}>Delete account</Text>}
      <Text style={[form.mute, { textAlign: 'center' }]}>Tap Tap {Constants.expoConfig?.version ?? ''} · never takes a payment on its own</Text>
    </ScrollView>
  );
}

const s = StyleSheet.create({
  head: { flexDirection: 'row', alignItems: 'center', gap: 14 },
  avatar: { width: 56, height: 56, borderRadius: 28, backgroundColor: colors.brand, alignItems: 'center', justifyContent: 'center' },
  avatarText: { color: '#fff', fontWeight: '800', fontSize: 20 },
  name: { fontSize: 21, fontWeight: '800', color: colors.ink },
  del: { color: '#8A1010', fontWeight: '700', textAlign: 'center', padding: 12, fontSize: 15 },
});
