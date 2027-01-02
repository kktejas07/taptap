import { router } from 'expo-router';
import { useState } from 'react';
import { Pressable, ScrollView, Text, View } from 'react-native';
import { useSession } from '../../lib/session';
import { Button, Field, colors, form } from '../../lib/ui';

const COUNTRIES: [string, string][] = [['IN', 'India'], ['US', 'United States'], ['AE', 'UAE']];
const TYPES = ['Cab or auto driver', 'Shopkeeper', 'Mall or large store', 'Cafe or restaurant', 'Other'];

export default function Business() {
  const { api, config, save } = useSession();
  const [name, setName] = useState('');
  const [type, setType] = useState(TYPES[0]);
  const [country, setCountry] = useState('IN');
  const [address, setAddress] = useState('');
  const [taxId, setTaxId] = useState('');
  const [referral, setReferral] = useState('');
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');

  async function create() {
    if (!api || !config) return;
    setBusy(true); setErr('');
    try {
      const details = { name: name.trim(), business_type: type, address: address.trim() || undefined, tax_id: taxId.trim() || undefined };
      // An earlier try may have made the shop although the answer was lost. An account has one shop, so use that one.
      const m = (await api.me()).merchant ?? await api.createMerchant({ ...details, country, referral_code: referral.trim() || undefined });
      const lim = await api.limits(m.country);
      await save({ ...config, role: 'owner', merchantId: m.id, country: m.country, currency: lim.currency });
      router.replace('/onboarding/bank');
    } catch (e: any) { setErr(e.message ?? 'Could not save your shop'); } finally { setBusy(false); }
  }

  return (
    <ScrollView contentContainerStyle={form.wrap} keyboardShouldPersistTaps="handled">
      <Text style={form.mute}>Step 1 of 2</Text>
      <Text style={form.h1}>Who is receiving payments?</Text>
      <Field label="Name" value={name} onChangeText={setName} placeholder="Shop, vehicle or business name, as customers know it" />
      <Text style={form.label}>Country</Text>
      <Chips options={COUNTRIES} value={country} onChange={setCountry} />
      <Text style={form.label}>You are a</Text>
      <Chips options={TYPES.map((t) => [t, t] as [string, string])} value={type} onChange={setType} />
      <Field label="Address (optional for drivers)" value={address} onChangeText={setAddress} placeholder="Street, area, city and postal code" />
      <Field label={country === 'IN' ? 'PAN or GSTIN (optional)' : 'Tax ID (optional)'} value={taxId} onChangeText={setTaxId} autoCapitalize="characters" />
      <Field label="Referral code (optional)" value={referral} onChangeText={setReferral} autoCapitalize="characters" placeholder="From another shop owner" />
      {!!err && <Text style={form.err}>{err}</Text>}
      <Button title="Continue" onPress={create} busy={busy} disabled={!name.trim()} />
    </ScrollView>
  );
}

function Chips({ options, value, onChange }: { options: [string, string][]; value: string; onChange: (v: string) => void }) {
  return (
    <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
      {options.map(([v, label]) => {
        const on = v === value;
        return (
          <Pressable key={v} accessibilityRole="button" accessibilityState={{ selected: on }} onPress={() => onChange(v)}
            style={{ borderWidth: 1, borderColor: on ? colors.ink : '#C5CBDC', backgroundColor: on ? colors.ink : '#fff', borderRadius: 999, paddingVertical: 12, paddingHorizontal: 16 }}>
            <Text style={{ fontWeight: '700', color: on ? '#fff' : colors.ink }}>{label}</Text>
          </Pressable>
        );
      })}
    </View>
  );
}
