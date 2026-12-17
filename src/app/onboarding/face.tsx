import { CameraView, useCameraPermissions } from 'expo-camera';
import { router } from 'expo-router';
import { useRef, useState } from 'react';
import { Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { hasIdPhoto, takeIdPhoto } from '../../lib/idPhoto';
import { useSession } from '../../lib/session';
import { Button, colors, form } from '../../lib/ui';

// Look straight, then turn to one side, then the other. A still photo cannot do that.
const STEPS = [
  { say: 'Look straight at the camera', shots: 2 },
  { say: 'Turn your head slowly to your left', shots: 2 },
  { say: 'Turn your head slowly to the right', shots: 2 },
  { say: 'Look straight again', shots: 1 },
];
const wait = (ms: number) => new Promise((r) => setTimeout(r, ms));

/** A short selfie clip. The frames are measured once by our own face server and thrown away; a person reviews the result. */
export default function Face() {
  const { api, config } = useSession();
  const cam = useRef<CameraView>(null);
  const [permission, requestPermission] = useCameraPermissions();
  const [agree, setAgree] = useState(false);
  const [running, setRunning] = useState(false);
  const [say, setSay] = useState('');
  const [err, setErr] = useState('');
  const [done, setDone] = useState(false);
  const [withId] = useState(hasIdPhoto());

  async function run() {
    setRunning(true); setErr('');
    try {
      const frames: string[] = [];
      for (const step of STEPS) {
        setSay(step.say);
        await wait(1400); // time to move
        for (let i = 0; i < step.shots; i++) {
          const pic = await cam.current?.takePictureAsync({ base64: true, quality: 0.5, skipProcessing: true, shutterSound: false });
          if (pic?.base64) frames.push(pic.base64);
          await wait(450);
        }
      }
      setSay('Sending');
      await api!.sendFace(frames, takeIdPhoto());
      setDone(true);
    } catch (e: any) { setErr(e.message ?? 'Could not send the face check'); } finally { setRunning(false); setSay(''); }
  }

  const home = () => router.replace(config?.role === 'customer' ? '/wallet' : '/settings');
  if (done) {
    return (
      <ScrollView contentContainerStyle={form.wrap}>
        <Text style={form.h1}>Thanks</Text>
        <Text style={form.mute}>Your face check is waiting for a person to review it. No pictures were saved.</Text>
        <Button title="Done" onPress={home} />
      </ScrollView>
    );
  }
  if (!permission) return <SafeAreaView style={form.wrap} />;
  if (!permission.granted) {
    return (
      <ScrollView contentContainerStyle={form.wrap}>
        <Text style={form.h1}>Face check</Text>
        <Text style={form.mute}>Tap Tap needs the front camera for a few seconds. Nothing is recorded or saved.</Text>
        {permission.canAskAgain ? <Button title="Allow camera" onPress={requestPermission} /> : <Text style={form.mute}>Camera access is off. Turn it on in your phone&apos;s settings.</Text>}
        <Button title="Not now" kind="ghost" onPress={() => router.back()} />
      </ScrollView>
    );
  }
  return (
    <ScrollView contentContainerStyle={form.wrap} keyboardShouldPersistTaps="handled">
      <Text style={form.h1}>Face check</Text>
      <Text style={form.mute}>
        We take a few pictures while you turn your head, to check that a real person is there{withId ? ' and that you match the ID you sent' : ''}. They are measured once and deleted. We keep only the result.
      </Text>
      <View style={s.frame}>
        <CameraView ref={cam} style={StyleSheet.absoluteFill} facing="front" />
        {!!say && <View style={s.say}><Text style={s.sayText}>{say}</Text></View>}
      </View>
      <Pressable accessibilityRole="checkbox" accessibilityState={{ checked: agree }} onPress={() => setAgree(!agree)} style={{ flexDirection: 'row', gap: 10, alignItems: 'center' }}>
        <View style={{ width: 24, height: 24, borderRadius: 6, borderWidth: 2, borderColor: colors.brand, backgroundColor: agree ? colors.brand : 'transparent' }} />
        <Text style={{ flex: 1, color: colors.ink }}>I agree that Tap Tap measures my face once to check I am a real person.</Text>
      </Pressable>
      {!!err && <Text style={form.err}>{err}</Text>}
      <Button title={running ? 'Hold on' : 'Start'} onPress={run} busy={running} disabled={!agree || running} />
    </ScrollView>
  );
}

const s = StyleSheet.create({
  frame: { aspectRatio: 3 / 4, borderRadius: 28, overflow: 'hidden', backgroundColor: '#000', borderWidth: 3, borderColor: colors.brand, justifyContent: 'flex-end' },
  say: { backgroundColor: 'rgba(0,0,0,0.6)', padding: 14 },
  sayText: { color: '#fff', fontSize: 20, fontWeight: '800', textAlign: 'center' },
});
