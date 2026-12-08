import Constants from 'expo-constants';
import * as Notifications from 'expo-notifications';
import { AndroidImportance } from 'expo-notifications';
import { Platform } from 'react-native';
import type { TapPayApi } from './api';

export type PushResult = 'on' | 'denied' | 'no_project' | 'web' | 'error';

if (Platform.OS !== 'web') {
  Notifications.setNotificationHandler({
    handleNotification: async () => ({ shouldShowBanner: true, shouldShowList: true, shouldPlaySound: true, shouldSetBadge: false }),
  });
}

const projectId = () => (Constants.expoConfig?.extra as any)?.eas?.projectId ?? (Constants as any).easConfig?.projectId;

/** Asks for permission (when `ask`) and tells the server this phone's push address. Alerts only reach a build that
 *  has a push key set up (see docs/BUILD.md); in a plain preview this returns 'no_project'. */
export async function enablePush(api: TapPayApi, ask: boolean): Promise<PushResult> {
  if (Platform.OS === 'web') return 'web';
  try {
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
    const id = projectId();
    if (!id) return;
    const { data } = await Notifications.getExpoPushTokenAsync({ projectId: id });
    await api.unregisterPush(data);
  } catch { /* nothing to remove */ }
}
