import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from 'react';
import { Animated, StyleSheet, Text, View } from 'react-native';

/** A small message that floats above the screen and fades away. Use it when an action fails (or
 *  succeeds) so the person does not have to scroll back to the top to find out what happened. */
type Tone = 'error' | 'ok';
type ShowToast = (text: string, tone?: Tone) => void;

const ToastContext = createContext<ShowToast>(() => {});

export const useToast = () => useContext(ToastContext);

export function ToastProvider({ children }: { children: ReactNode }) {
  const [message, setMessage] = useState<{ text: string; tone: Tone; id: number } | null>(null);
  const [opacity] = useState(() => new Animated.Value(0));

  const show = useCallback<ShowToast>((text, tone = 'error') => {
    if (!text.trim()) return;
    setMessage({ text, tone, id: Date.now() });
  }, []);

  useEffect(() => {
    if (!message) return;
    opacity.setValue(0);
    Animated.timing(opacity, { toValue: 1, duration: 160, useNativeDriver: true }).start();
    const timer = setTimeout(() => {
      Animated.timing(opacity, { toValue: 0, duration: 220, useNativeDriver: true }).start(({ finished }) => {
        if (finished) setMessage(null);
      });
    }, 4200);
    return () => clearTimeout(timer);
  }, [message, opacity]);

  return (
    <ToastContext.Provider value={show}>
      <View style={s.root}>
        {children}
        {message && (
          <Animated.View pointerEvents="none" style={[s.layer, { opacity }]}>
            <View accessibilityRole="alert" accessibilityLiveRegion="polite"
              style={[s.box, message.tone === 'error' ? s.error : s.ok]}>
              <Text style={s.text}>{message.text}</Text>
            </View>
          </Animated.View>
        )}
      </View>
    </ToastContext.Provider>
  );
}

const s = StyleSheet.create({
  root: { flex: 1 },
  layer: {
    position: 'absolute', left: 16, right: 16, bottom: 32, alignItems: 'center',
    zIndex: 1000, elevation: 12,
  },
  box: {
    maxWidth: 560, borderRadius: 16, paddingVertical: 14, paddingHorizontal: 18,
    shadowColor: '#000', shadowOpacity: 0.18, shadowRadius: 12, shadowOffset: { width: 0, height: 4 },
  },
  error: { backgroundColor: '#8A1010' },
  ok: { backgroundColor: '#0F6B45' },
  text: { color: '#fff', fontWeight: '700', fontSize: 15, textAlign: 'center' },
});
