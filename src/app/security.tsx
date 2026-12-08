import { router } from 'expo-router';
import { useEffect, useState } from 'react';
import { Platform, ScrollView, Text, View } from 'react-native';
import { formatMinor, toMinor } from '../lib/money';
import { useI18n } from '../lib/i18n';
import { useAppLock } from '../lib/lock';
import { useSession } from '../lib/session';
import { Button, Field, RowLink, Toggle, form } from '../lib/ui';

export default function Security() {
  const { api, config, signOut } = useSession();
  const { t } = useI18n();
  const lock = useAppLock();
  const [hasPin, setHasPin] = useState(false);
  const [limit, setLimit] = useState<number | null>(null);
  const [nonce, setNonce] = useState(0);
  const [pin, setPin] = useState('');
  const [oldPin, setOldPin] = useState('');
  const [limitText, setLimitText] = useState('');
  const [msg, setMsg] = useState('');
  const [err, setErr] = useState('');
  const [confirmAll, setConfirmAll] = useState(false);
  const currency = config?.currency ?? 'INR';

  useEffect(() => {
    let live = true;
    Promise.all([api!.me(), api!.merchant()]).then(([me, m]) => {
      if (!live) return;
      setHasPin(!!me.user?.has_pin); setLimit(m.staff_charge_limit_minor);
    }).catch((e: any) => { if (live) setErr(e.message); });
    return () => { live = false; };
  }, [api, nonce]);

  const run = async (fn: () => Promise<unknown>, ok: string) => {
    setErr(''); setMsg('');
    try { await fn(); setMsg(ok); setNonce((n) => n + 1); } catch (e: any) { setErr(e.message ?? 'Something went wrong'); }
  };
  const limitMinor = toMinor(limitText, currency);

  return (
    <ScrollView contentContainerStyle={form.wrap} keyboardShouldPersistTaps="handled">
      {!!msg && <Text style={form.ok}>{msg}</Text>}
      {!!err && <Text style={form.err}>{err}</Text>}

      <Text style={form.section}>{t('appLock')}</Text>
      <View style={form.card}>
        <Toggle title={t('appLock')} sub={lock.enabled ? t('appLockOn') : t('appLockOff')} value={lock.enabled} last
          onChange={async (on) => {
            setErr(''); setMsg('');
            if (Platform.OS === 'web') { setErr(t('lockWebNo')); return; }
            const r = await lock.setEnabled(on);
            if (r === 'unavailable') setErr(t('lockNotAvailable'));
          }} />
      </View>
      <Text style={form.mute}>{t('appLockHelp')}</Text>

      <Text style={[form.section, { marginTop: 10 }]}>Owner PIN</Text>
      <Text style={form.mute}>{hasPin ? 'A PIN is set. It is asked before every refund.' : 'Set a PIN so refunds always need you, even on an unlocked phone.'}</Text>
      {hasPin && <Field label="Current PIN" value={oldPin} onChangeText={(t) => setOldPin(t.replace(/\D/g, '').slice(0, 6))} keyboardType="number-pad" secureTextEntry />}
      <Field label={hasPin ? 'New PIN (4 to 6 digits)' : 'PIN (4 to 6 digits)'} value={pin} onChangeText={(t) => setPin(t.replace(/\D/g, '').slice(0, 6))} keyboardType="number-pad" secureTextEntry />
      <Button title={hasPin ? 'Change PIN' : 'Set PIN'} disabled={pin.length < 4 || (hasPin && oldPin.length < 4)}
        onPress={() => run(async () => { await api!.setPin(pin, oldPin || undefined); setPin(''); setOldPin(''); }, 'PIN saved.')} />

      <Text style={[form.section, { marginTop: 10 }]}>Staff charge limit</Text>
      <Text style={form.mute}>{limit ? `Staff phones can charge up to ${formatMinor(limit, currency)} a sale.` : 'Staff phones have no limit per sale.'} You are never limited.</Text>
      <Field label={`Largest sale for staff (${currency})`} value={limitText} onChangeText={setLimitText} keyboardType="decimal-pad" placeholder="Example: 10000" />
      <View style={{ flexDirection: 'row', gap: 10 }}>
        <Button title="Save limit" style={{ flex: 1 }} disabled={!limitMinor}
          onPress={() => run(async () => { await api!.updateMerchant({ staff_charge_limit_minor: limitMinor }); setLimitText(''); }, 'Limit saved.')} />
        <Button title="Remove limit" kind="ghost" style={{ flex: 1 }} disabled={!limit}
          onPress={() => run(() => api!.updateMerchant({ staff_charge_limit_minor: 0 }), 'Limit removed.')} />
      </View>

      <View style={[form.card, { marginTop: 10 }]}>
        <RowLink title="Staff phones" sub="Add or remove phones for this shop" onPress={() => router.push('/staff')} last />
      </View>
      {confirmAll ? (
        <View style={{ gap: 10 }}>
          <Text style={form.err}>Sign out every phone, including this one? Staff will need a new code to join again.</Text>
          <Button title="Yes, sign out all phones" style={{ backgroundColor: '#D81F2A' }}
            onPress={async () => { try { await api!.logoutAll(); } catch { /* signed out locally anyway */ } await signOut(); router.replace('/'); }} />
          <Button title="Cancel" kind="ghost" onPress={() => setConfirmAll(false)} />
        </View>
      ) : <Button title="Sign out of all phones" kind="ghost" onPress={() => setConfirmAll(true)} />}
    </ScrollView>
  );
}
