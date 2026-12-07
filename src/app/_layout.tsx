import { Stack } from 'expo-router';
import { StatusBar } from 'expo-status-bar';
import { SessionProvider } from '../lib/session';
import { TerminalGate } from '../lib/terminal';

export default function Root() {
  return (
    <SessionProvider>
      <TerminalGate>
      <StatusBar style="dark" />
      <Stack screenOptions={{ headerShadowVisible: false, headerStyle: { backgroundColor: '#F5F6FA' }, headerTintColor: '#0F1A3D', contentStyle: { backgroundColor: '#F5F6FA' } }}>
        <Stack.Screen name="index" options={{ headerShown: false }} />
        <Stack.Screen name="welcome" options={{ headerShown: false }} />
        <Stack.Screen name="settings" options={{ title: 'Settings' }} />
        <Stack.Screen name="setup" options={{ title: 'Connect', presentation: 'modal' }} />
        <Stack.Screen name="today" options={{ title: 'Today' }} />
        <Stack.Screen name="history" options={{ title: 'Payments' }} />
        <Stack.Screen name="receipt/[id]" options={{ title: 'Receipt' }} />
        <Stack.Screen name="thanks/[id]" options={{ headerShown: false }} />
        <Stack.Screen name="feedback/[id]" options={{ headerShown: false }} />
        <Stack.Screen name="refer" options={{ title: 'Refer a shop' }} />
        <Stack.Screen name="pay/[id]" options={{ headerShown: false }} />
      </Stack>
      </TerminalGate>
    </SessionProvider>
  );
}
