import { launchCameraAsync, launchImageLibraryAsync, requestCameraPermissionsAsync } from 'expo-image-picker';
import { router } from 'expo-router';
import { useEffect, useRef, useState } from 'react';
import { Platform, Pressable, ScrollView, Text, View } from 'react-native';
import { useFaceCheck } from '../../lib/faceCheck';
import { holdIdPhoto } from '../../lib/idPhoto';
import { discardPhotoFile } from '../../lib/photoFile';
import { useSession } from '../../lib/session';
import { Button, colors, form } from '../../lib/ui';

type Doc = 'aadhaar' | 'pan' | 'passport';
const DOCS: { id: Doc; label: string }[] = [{ id: 'pan', label: 'PAN card' }, { id: 'aadhaar', label: 'Aadhaar' }, { id: 'passport', label: 'Passport' }];

/** One photo of an ID. It is read once by a model on our own server and then thrown away. A person approves it. */
export default function Documents() {
  const { api, config } = useSession();
  const [doc, setDoc] = useState<Doc>('pan');
  const [agree, setAgree] = useState(false);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  const [done, setDone] = useState(false);
  const faceOn = useFaceCheck();
  const toFace = useRef(false);
  // Leaving by any way other than "Next: face check" drops the photo.
  useEffect(() => () => { if (!toFace.current) holdIdPhoto(null); }, []);

  async function send(fromCamera: boolean) {
    setBusy(true); setErr('');
    try {
      if (fromCamera && Platform.OS !== 'web' && !(await requestCameraPermissionsAsync()).granted) {
        setErr("Tap Tap may not use the camera. Allow it in your phone's settings, or choose a photo instead.");
        return;
      }
      const opts = { base64: true, quality: 0.7, mediaTypes: ['images' as const] };
      const res = fromCamera ? await launchCameraAsync(opts) : await launchImageLibraryAsync(opts);
      discardPhotoFile(res.assets?.[0]?.uri);
      if (res.canceled || !res.assets?.[0]?.base64) { setBusy(false); return; }
      await api!.sendDocument(doc, res.assets[0].base64);
      if (faceOn) holdIdPhoto(res.assets[0].base64); // memory only, so the face check can compare against it
      setDone(true);
    } catch (e: any) { setErr(e.message ?? 'Could not send the photo'); } finally { setBusy(false); }
  }

  if (done) {
    return (
      <ScrollView contentContainerStyle={form.wrap}>
        <Text style={form.h1}>Thanks</Text>
        <Text style={form.mute}>Your ID is waiting for a person to review it. The photo was not saved.{faceOn ? ' If you go on to the face check now, we compare your face with it once.' : ''}</Text>
        {faceOn && <Button title="Next: face check" onPress={() => { toFace.current = true; router.replace('/onboarding/face'); }} />}
        <Button title={faceOn ? 'Later' : 'Done'} kind={faceOn ? 'ghost' : undefined} onPress={() => router.replace(config?.role === 'customer' ? '/wallet' : '/settings')} />
      </ScrollView>
    );
  }
  return (
    <ScrollView contentContainerStyle={form.wrap} keyboardShouldPersistTaps="handled">
      <Text style={form.h1}>Check your ID</Text>
      <Text style={form.mute}>Take or choose one clear photo. We read it once to check the name and number, then delete it. We keep only the last 4 characters of the number and the result.</Text>
      <View style={{ flexDirection: 'row', gap: 8 }}>
        {DOCS.map((d) => (
          <Pressable key={d.id} accessibilityRole="button" onPress={() => setDoc(d.id)}
            style={{ flex: 1, padding: 12, borderRadius: 12, borderWidth: 2, borderColor: doc === d.id ? colors.brand : colors.line, alignItems: 'center' }}>
            <Text style={{ fontWeight: '800', color: doc === d.id ? colors.brand : colors.ink }}>{d.label}</Text>
          </Pressable>
        ))}
      </View>
      <Pressable accessibilityRole="checkbox" accessibilityState={{ checked: agree }} onPress={() => setAgree(!agree)} style={{ flexDirection: 'row', gap: 10, alignItems: 'center' }}>
        <View style={{ width: 24, height: 24, borderRadius: 6, borderWidth: 2, borderColor: colors.brand, backgroundColor: agree ? colors.brand : 'transparent' }} />
        <Text style={{ flex: 1, color: colors.ink }}>I agree that Tap Tap reads this photo once to check my identity.</Text>
      </Pressable>
      {!!err && <Text style={form.err}>{err}</Text>}
      <Button title="Take a photo" onPress={() => send(true)} busy={busy} disabled={!agree} />
      <Button title="Choose from photos" kind="ghost" onPress={() => send(false)} busy={busy} disabled={!agree} />
    </ScrollView>
  );
}
