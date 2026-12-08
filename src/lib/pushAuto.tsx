import { useEffect } from 'react';
import { useSession } from './session';
import { enablePush } from './push';

/** If the person already allowed alerts, quietly register this phone again after sign-in (tokens can change). */
export function PushAuto() {
  const { api, config } = useSession();
  useEffect(() => { if (api && config?.role !== undefined) void enablePush(api, false); }, [api, config?.deviceToken, config?.role]);
  return null;
}
