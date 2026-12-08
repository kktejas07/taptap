import React, { createContext, useContext, useEffect, useMemo, useState } from 'react';
import { TapPayApi } from './api';
import { clearConfig, loadConfig, saveConfig, type Config } from './storage';

type Ctx = {
  ready: boolean; config: Config | null; api: TapPayApi | null; isOwner: boolean;
  save: (c: Config) => Promise<void>; signOut: () => Promise<void>;
};
const SessionCtx = createContext<Ctx>(null as unknown as Ctx);
export const useSession = () => useContext(SessionCtx);

export function SessionProvider({ children }: { children: React.ReactNode }) {
  const [ready, setReady] = useState(false);
  const [config, setConfig] = useState<Config | null>(null);
  useEffect(() => { loadConfig().then(setConfig).finally(() => setReady(true)); }, []);
  const value = useMemo<Ctx>(() => ({
    ready, config, api: config ? new TapPayApi(config) : null, isOwner: config?.role === 'owner',
    save: async (c) => { await saveConfig(c); setConfig(c); },
    signOut: async () => { await clearConfig(); setConfig(null); },
  }), [ready, config]);
  return <SessionCtx.Provider value={value}>{children}</SessionCtx.Provider>;
}
