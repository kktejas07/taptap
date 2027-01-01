// The ID photo is kept here, in memory only, from the ID screen until the face screen compares it. It is dropped when the
// face check is sent, when the person leaves either screen, or when the app closes.
let photo: string | null = null;
export const holdIdPhoto = (b64: string | null) => { photo = b64; };
export const heldIdPhoto = () => photo;
