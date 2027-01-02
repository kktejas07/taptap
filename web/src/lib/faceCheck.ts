import { useEffect, useState } from 'react';
import { useSession } from './session';

/** Whether the server has a face check set up. null while asking; false also when the server is older or cannot be reached. */
export function useFaceCheck(): boolean | null {
  const { api } = useSession();
  const [on, setOn] = useState<boolean | null>(null);
  useEffect(() => {
    let live = true;
    api?.me().then((m) => { if (live) setOn(!!m.face_check); }).catch(() => { if (live) setOn(false); });
    return () => { live = false; };
  }, [api]);
  return on;
}
