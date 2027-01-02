import React from 'react';
import { Redirect, Stack, usePathname, useSegments } from 'expo-router';
import { StatusBar } from 'expo-status-bar';
import { I18nProvider } from '../lib/i18n';
import { LockGate } from '../lib/lock';
import { PushAuto } from '../lib/pushAuto';
import { SessionProvider, useSession } from '../lib/session';
import { TerminalGate } from '../lib/terminal';
import { ToastProvider } from '../lib/toast';

// Screens that work without being signed in. Everything else needs a session.
const PUBLIC = new Set(['', 'index', 'welcome', 'sign-in', 'code', 'join', 'setup', 'terms', 'help', 'privacy', 'support']);

/** Waits for the saved session to load, and keeps signed-out visitors off screens that need one
 *  (for example after a reload of a deep link). */
function Gate({ children }: { children: React.ReactNode }) {
  const { ready, config } = useSession();
  const segments = useSegments() as string[];
  const first = segments[0] ?? '';
  const isPublicPayCode = /^\/pay\/\d{6}$/.test(usePathname()); // segments only say '[id]'
  // Public pages (privacy/support included) render straight away — they must work for signed-out
  // visitors and be present in the pre-rendered HTML, not wait for the saved session to load.
  if (!ready && !PUBLIC.has(first) && !isPublicPayCode) return null;
  if (ready && !config && !PUBLIC.has(first) && !isPublicPayCode) return <Redirect href="/" />;
  return <>{children}</>;
}

export default function Root() {
  return (
    <ToastProvider>
    <I18nProvider>
    <SessionProvider>
      <Gate>
      <LockGate>
      <PushAuto />
      <TerminalGate>
      <StatusBar style="dark" />
      <Stack screenOptions={{ headerShadowVisible: false, headerStyle: { backgroundColor: '#F5F6FA' }, headerTintColor: '#0F1A3D', contentStyle: { backgroundColor: '#F5F6FA' } }}>
        <Stack.Screen name="index" options={{ headerShown: false }} />
        <Stack.Screen name="welcome" options={{ headerShown: false }} />
        <Stack.Screen name="sign-in" options={{ headerShown: false }} />
        <Stack.Screen name="code" options={{ title: 'Enter code' }} />
        <Stack.Screen name="join" options={{ title: 'Join a shop' }} />
        <Stack.Screen name="start" options={{ headerShown: false }} />
        <Stack.Screen name="wallet" options={{ headerShown: false }} />
        <Stack.Screen name="scan" options={{ headerShown: false }} />
        <Stack.Screen name="onboarding/business" options={{ title: 'Your shop', headerBackVisible: false }} />
        <Stack.Screen name="onboarding/bank" options={{ title: 'Bank account' }} />
        <Stack.Screen name="onboarding/face" options={{ title: 'Face check' }} />
        <Stack.Screen name="refund/[id]" options={{ title: 'Refund' }} />
        <Stack.Screen name="profile" options={{ title: 'Profile' }} />
        <Stack.Screen name="security" options={{ title: 'Security' }} />
        <Stack.Screen name="staff" options={{ title: 'Staff phones' }} />
        <Stack.Screen name="notifications" options={{ title: 'Notifications' }} />
        <Stack.Screen name="daily" options={{ title: 'Sales by day' }} />
        <Stack.Screen name="help" options={{ title: 'Help' }} />
        <Stack.Screen name="terms" options={{ title: 'Terms and privacy' }} />
        <Stack.Screen name="privacy" options={{ title: 'Privacy Policy' }} />
        <Stack.Screen name="support" options={{ title: 'Support' }} />
        <Stack.Screen name="delete-account" options={{ title: 'Delete account' }} />
        <Stack.Screen name="settings" options={{ title: 'Settings' }} />
        <Stack.Screen name="admin" options={{ title: 'Admin dashboard' }} />
        <Stack.Screen name="language" options={{ title: 'Language' }} />
        <Stack.Screen name="accounting" options={{ title: 'GST and accounting' }} />
        <Stack.Screen name="setup" options={{ title: 'Connect with a token', presentation: 'modal' }} />
        <Stack.Screen name="today" options={{ title: 'Today' }} />
        <Stack.Screen name="history" options={{ title: 'Payments' }} />
        <Stack.Screen name="receipt/[id]" options={{ title: 'Receipt' }} />
        <Stack.Screen name="thanks/[id]" options={{ headerShown: false }} />
        <Stack.Screen name="feedback/[id]" options={{ headerShown: false }} />
        <Stack.Screen name="refer" options={{ title: 'Refer a shop' }} />
        <Stack.Screen name="collect" options={{ title: 'Collect payment' }} />
        <Stack.Screen name="pay/[id]" options={{ headerShown: false }} />
      </Stack>
      </TerminalGate>
      </LockGate>
      </Gate>
    </SessionProvider>
    </I18nProvider>
    </ToastProvider>
  );
}
