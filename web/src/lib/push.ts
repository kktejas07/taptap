import Constants from 'expo-constants';
import * as Notifications from 'expo-notifications';
import { AndroidImportance } from 'expo-notifications';
import { Platform } from 'react-native';
import type { TapPayApi } from './api';
import { store } from './storage';

export type PushResult = 'on' | 'denied' | 'no_project' | 'web' | 'error';

if (Platform.OS !== 'web') {
  Notifications.setNotificationHandler({
    handleNotification: async () => ({ shouldShowBanner: true, shouldShowList: true, shouldPlaySound: true, shouldSetBadge: false }),
  });
}

const OFF = 'tappay.push_off'; // this phone's owner switched alerts off: do not quietly register it again

/** Whether this phone is set up to get alerts, without asking for anything. */
export async function pushIsOn(): Promise<boolean> {
  if (Platform.OS === 'web' || !projectId() || (await store.get(OFF)) === '1') return false;
  return (await Notifications.getPermissionsAsync()).status === 'granted';
}

const projectId = () => (Constants.expoConfig?.extra as any)?.eas?.projectId ?? (Constants as any).easConfig?.projectId;

/** Asks for permission (when `ask`) and tells the server this phone's push address. Alerts only reach a build that
 *  has a push key set up (see docs/BUILD.md); in a plain preview this returns 'no_project'. */
export async function enablePush(api: TapPayApi, ask: boolean): Promise<PushResult> {
  if (Platform.OS === 'web') return 'web';
  try {
    if (ask) await store.remove(OFF);
    else if ((await store.get(OFF)) === '1') return 'denied';
    let { status } = await Notifications.getPermissionsAsync();
    if (status !== 'granted' && ask) status = (await Notifications.requestPermissionsAsync()).status;
    if (status !== 'granted') return 'denied';
    const id = projectId();
    if (!id) return 'no_project';
    if (Platform.OS === 'android') {
      await Notifications.setNotificationChannelAsync('default', { name: 'Payments', importance: AndroidImportance.HIGH });
    }
    const { data } = await Notifications.getExpoPushTokenAsync({ projectId: id });
    await api.registerPush(data, Platform.OS === 'ios' ? 'ios' : 'android');
    return 'on';
  } catch { return 'error'; }
}

export async function disablePush(api: TapPayApi): Promise<void> {
  if (Platform.OS === 'web') return;
  try {
    await store.set(OFF, '1');
    const id = projectId();
    if (!id) return;
    const { data } = await Notifications.getExpoPushTokenAsync({ projectId: id });
    await api.unregisterPush(data);
  } catch { /* nothing to remove */ }
}
