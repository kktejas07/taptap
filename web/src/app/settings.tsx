import Constants from 'expo-constants';
import { router } from 'expo-router';
import { useEffect, useState } from 'react';
import { ScrollView, StyleSheet, Text, View } from 'react-native';
import type { Me } from '../lib/api';
import { useI18n } from '../lib/i18n';
import { useSession } from '../lib/session';
import { Button, RowLink, colors, form } from '../lib/ui';

export default function Settings() {
  const { api, config, isOwner, signOut } = useSession();
  const { t, lang } = useI18n();
  const [me, setMe] = useState<Me | null>(null);
  const [confirm, setConfirm] = useState(false);
  useEffect(() => {
    let live = true;
    api?.me().then((m) => { if (live) setMe(m); }).catch(() => {});
    return () => { live = false; };
  }, [api]);
  if (!config) return null;

  const isCustomer = config.role === 'customer';
  const shop = isCustomer ? me?.user?.name || config.email || 'Your wallet' : me?.merchant?.name ?? 'Your shop';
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
          <Text style={form.mute}>{isCustomer ? 'Paying with Tap Tap' : `${who} · ${isOwner ? 'Owner' : 'Staff'} · ${config.currency}`}</Text>
        </View>
      </View>

      {isOwner && (
        <View style={form.card}>
          <RowLink title={t('profile')} sub={config.email} onPress={() => router.push('/profile')} />
          <RowLink title={t('bank')} sub={bank ? `${bank.upi_id ? `UPI ${bank.upi_id}` : `Account ending ${bank.last4}`} · ${bank.status === 'verified' ? 'Verified' : bank.status === 'rejected' ? 'Needs correction. Please update it' : 'Waiting for check'}` : 'Not added yet'} onPress={() => router.push('/onboarding/bank')} />
          {isOwner && me?.face_check && <RowLink title="Face check" sub={me?.user?.face_review === 'reviewed' ? 'Checked' : me?.user?.face_review === 'rejected' ? 'Needs another go' : 'Turn your head for the camera'} onPress={() => router.push('/onboarding/face')} />}
          {isOwner && <RowLink title="ID check" sub={me?.merchant?.id_review === 'reviewed' ? 'Checked' : me?.merchant?.id_review === 'rejected' ? 'Needs another photo' : 'Add a photo of your ID'} onPress={() => router.push('/onboarding/documents')} />}
          <RowLink title={t('staffPhones')} sub="Add or remove phones" onPress={() => router.push('/staff')} />
          <RowLink title={t('security')} sub="Owner PIN, staff limit, app lock" onPress={() => router.push('/security')} />
          <RowLink title={t('accounting')} sub={t('accountingSub')} onPress={() => router.push('/accounting')} />
          <RowLink title={t('notifications')} sub="What Tap Tap tells you about" onPress={() => router.push('/notifications')} last />
        </View>
      )}
      <View style={form.card}>
        {isOwner && <RowLink title={t('payWithTapTap')} sub="Show your code to pay at another shop" onPress={() => router.push('/wallet')} />}
        {isCustomer && <RowLink title="Take payments too" sub="Open a shop on this account" onPress={() => router.push('/onboarding/business')} />}
        {me?.user?.is_admin && <RowLink title="Admin dashboard" sub="All shops, volume and checks" onPress={() => router.push('/admin')} />}
        <RowLink title={t('language')} sub={lang.toUpperCase()} onPress={() => router.push('/language')} />
        {!isCustomer && <RowLink title={t('salesByDay')} sub="The last 7 days" onPress={() => router.push('/daily')} />}
        {!isCustomer && <RowLink title={t('referShop')} sub="Share your code with another owner" onPress={() => router.push('/refer')} />}
        <RowLink title={t('help')} sub="Common questions" onPress={() => router.push('/help')} />
        <RowLink title={t('terms')} onPress={() => router.push('/terms')} last />
      </View>
      {!isOwner && !isCustomer && <Text style={[form.mute, { textAlign: 'center' }]}>This phone can take payments and see today. It cannot refund or change bank details.</Text>}

      {confirm ? (
        <View style={{ gap: 10 }}>
          <Text style={[form.body, { textAlign: 'center' }]}>{isOwner || isCustomer ? 'Sign out of this phone?' : 'Disconnect this phone from the shop? You will need a new code from the owner.'}</Text>
          <Button title={t('yesSignOut')} onPress={leave} />
          <Button title={t('stayIn')} kind="ghost" onPress={() => setConfirm(false)} />
        </View>
      ) : <Button title={t('signOut')} kind="ghost" onPress={() => setConfirm(true)} />}
      {(isOwner || isCustomer) && <Text accessibilityRole="button" onPress={() => router.push('/delete-account')} style={s.del}>{t('deleteAccount')}</Text>}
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
