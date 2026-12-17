// The ID photo is kept here, in memory only, from the ID screen until the face screen compares it. It is never written to
// storage and is dropped as soon as the face check is sent or the app closes.
let photo: string | null = null;
export const holdIdPhoto = (b64: string | null) => { photo = b64 && b64.length < 2_700_000 ? b64 : null; };
export const takeIdPhoto = () => { const p = photo; photo = null; return p; };
export const hasIdPhoto = () => photo !== null;
