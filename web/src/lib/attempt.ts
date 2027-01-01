import { useState } from 'react';
import { ApiFailure, newIdempotencyKey } from './api';

/** Whether a request may have worked although no proper answer came back (no connection, or a gateway error page). */
export const isUnclear = (e: unknown) => e instanceof ApiFailure && (e.code === 'network' || (e.status >= 500 && e.code === 'error'));

/**
 * Runs something that moves money, so that pressing the button again after a lost answer repeats the *same* request
 * instead of making a second one. `what` names the request (method, amount...): each one keeps its key until the
 * server has clearly answered. A second call while one is running does nothing and returns undefined.
 */
export function createAttempts() {
  const keys = new Map<string, string>();
  let running = false;
  return async function attempt<T>(what: string, run: (key: string) => Promise<T>): Promise<T | undefined> {
    if (running) return undefined;
    running = true;
    const key = keys.get(what) ?? newIdempotencyKey();
    keys.set(what, key);
    try {
      const out = await run(key);
      keys.delete(what);
      return out;
    } catch (e) {
      if (!isUnclear(e)) keys.delete(what);
      throw e;
    } finally { running = false; }
  };
}
export const useAttempts = () => useState(createAttempts)[0];
