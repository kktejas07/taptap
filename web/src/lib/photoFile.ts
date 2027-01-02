import { File, Paths } from 'expo-file-system';
import { Platform } from 'react-native';

/** The camera and the photo picker leave a copy of each picture in the app's cache folder. Delete it once it has been
 *  read, so that "not saved" is true on the phone too. Only touches the cache, never the person's own photos. */
export function discardPhotoFile(uri?: string) {
  if (!uri || Platform.OS === 'web' || !uri.startsWith(Paths.cache.uri)) return;
  try { new File(uri).delete(); } catch { /* already gone */ }
}
