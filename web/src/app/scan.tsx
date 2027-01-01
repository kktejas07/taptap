import { CameraView, useCameraPermissions } from 'expo-camera';
import { router, useLocalSearchParams } from 'expo-router';
import { useRef, useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Button, colors } from '../lib/ui';

/** The shop scans the QR on the customer's Tap Tap screen. It holds a link ending in the 6-digit code,
 *  so any phone camera can open it; the older `taptap:123456` form is still accepted. */
export default function Scan() {
  const { amount } = useLocalSearchParams<{ amount?: string }>();
  const [permission, requestPermission] = useCameraPermissions();
  const [note, setNote] = useState('');
  const done = useRef(false);

  function onScanned({ data }: { data: string }) {
    if (done.current) return;
    const raw = data.trim();
    const direct = /^(?:taptap:)?(\d{6})$/.exec(raw);
    const link = /\/pay\/(\d{6})(?:[?#].*)?$/.exec(raw);
    const code = direct?.[1] ?? link?.[1];
    if (!code) { setNote("That is not a Tap Tap code. Ask the customer to open Pay with Tap Tap."); return; }
    done.current = true;
    router.dismissTo({ pathname: '/collect', params: { code, amount } });
  }

  if (!permission) return <SafeAreaView style={s.wrap} />;
  if (!permission.granted) {
    return (
      <SafeAreaView style={s.wrap}>
        <Text style={s.title}>Scan the customer&apos;s code</Text>
        <Text style={s.light}>Tap Tap needs the camera to read the code on the customer&apos;s phone. Nothing is recorded or saved.</Text>
        {permission.canAskAgain
          ? <Button title="Allow camera" onPress={requestPermission} />
          : <Text style={s.light}>Camera access is off. Turn it on in your phone&apos;s settings, or type the code instead.</Text>}
        <Button title="Type the code instead" kind="ghost" onDark onPress={() => router.back()} />
      </SafeAreaView>
    );
  }
  return (
    <SafeAreaView style={s.wrap}>
      <Text style={s.title}>Scan the customer&apos;s code</Text>
      <View style={s.frame}>
        <CameraView style={StyleSheet.absoluteFill} facing="back" barcodeScannerSettings={{ barcodeTypes: ['qr'] }} onBarcodeScanned={onScanned} />
      </View>
      <Text style={s.light}>{note || 'Hold the camera over the QR on their Pay with Tap Tap screen.'}</Text>
      <Button title="Type the code instead" kind="ghost" onDark onPress={() => router.back()} />
    </SafeAreaView>
  );
}

const s = StyleSheet.create({
  wrap: { flex: 1, backgroundColor: colors.ink, padding: 20, gap: 16, justifyContent: 'center' },
  title: { color: '#fff', fontSize: 26, fontWeight: '800', textAlign: 'center' },
  light: { color: '#fff', fontSize: 16, textAlign: 'center' },
  frame: { aspectRatio: 1, borderRadius: 28, overflow: 'hidden', backgroundColor: '#000', borderWidth: 3, borderColor: colors.brand },
});
