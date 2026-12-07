import React from 'react';
import { ActivityIndicator, Pressable, StyleSheet, Text, type ViewStyle } from 'react-native';

export const colors = { bg: '#F5F6FA', ink: '#0F1A3D', mute: '#55607A', brand: '#2447F9', accent: '#D81F2A', ok: '#0E7C55', bad: '#C62828', warn: '#8A5A00', line: '#DDE1EC', card: '#FFFFFF' };

export function Button({ title, onPress, busy, kind = 'primary', disabled, style, onDark, textColor }: {
  title: string; onPress: () => void; busy?: boolean; kind?: 'primary' | 'ghost'; disabled?: boolean; style?: ViewStyle;
  onDark?: boolean; textColor?: string;
}) {
  const off = busy || disabled;
  const fg = textColor ?? (kind === 'ghost' ? (onDark ? '#fff' : colors.brand) : '#fff');
  return (
    <Pressable accessibilityRole="button" accessibilityState={{ disabled: !!off, busy: !!busy }} onPress={onPress} disabled={off}
      style={[s.btn, kind === 'ghost' ? s.ghost : s.primary, kind === 'ghost' && onDark && { borderColor: '#fff' }, off && { opacity: 0.5 }, style]}>
      {busy ? <ActivityIndicator color={fg} /> : <Text style={[s.btnText, { color: fg }]}>{title}</Text>}
    </Pressable>
  );
}

const s = StyleSheet.create({
  btn: { minHeight: 58, borderRadius: 20, alignItems: 'center', justifyContent: 'center', paddingHorizontal: 20 },
  primary: { backgroundColor: colors.brand },
  ghost: { backgroundColor: 'transparent', borderWidth: 1, borderColor: colors.brand },
  btnText: { color: '#fff', fontSize: 17, fontWeight: '600' },
});
