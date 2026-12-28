import React, { useState } from 'react';
import { ActivityIndicator, Pressable, ScrollView, StyleSheet, Text, TextInput, View, type TextInputProps, type ViewStyle } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import Svg, { Circle, Path } from 'react-native-svg';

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

/** A full screen that spreads its content out, and scrolls when a small phone or large text leaves too little room. */
export function Screen({ color, padding = 22, gap = 12, children }: { color: string; padding?: number; gap?: number; children: React.ReactNode }) {
  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: color }}>
      <ScrollView contentContainerStyle={{ flexGrow: 1, justifyContent: 'space-between', padding, gap }} keyboardShouldPersistTaps="handled">
        {children}
      </ScrollView>
    </SafeAreaView>
  );
}

const s = StyleSheet.create({
  btn: { minHeight: 58, borderRadius: 20, alignItems: 'center', justifyContent: 'center', paddingHorizontal: 20 },
  primary: { backgroundColor: colors.brand },
  ghost: { backgroundColor: 'transparent', borderWidth: 1, borderColor: colors.brand },
  btnText: { color: '#fff', fontSize: 17, fontWeight: '600' },
});

export const form = StyleSheet.create({
  wrap: { padding: 20, gap: 14, backgroundColor: colors.bg, flexGrow: 1 },
  h1: { fontSize: 30, fontWeight: '800', color: colors.ink, letterSpacing: -0.8 },
  body: { fontSize: 16, color: colors.ink },
  mute: { fontSize: 14, color: colors.mute },
  err: { color: colors.bad, textAlign: 'center' },
  ok: { color: colors.ok, textAlign: 'center', fontWeight: '700' },
  card: { backgroundColor: colors.card, borderRadius: 22, borderWidth: 1, borderColor: colors.line, paddingHorizontal: 18 },
  label: { fontSize: 14, fontWeight: '700', color: colors.ink },
  input: { backgroundColor: '#fff', borderWidth: 1, borderColor: '#C5CBDC', borderRadius: 14, paddingHorizontal: 16, height: 54, fontSize: 17, color: colors.ink },
  section: { fontSize: 13, fontWeight: '700', color: colors.mute, letterSpacing: 1, textTransform: 'uppercase' },
});

export function Field({
  label,
  secureTextEntry,
  revealed: revealedProp,
  onToggleReveal,
  revealBusy,
  style,
  ...props
}: {
  label: string;
  revealed?: boolean;
  onToggleReveal?: (nextOpen: boolean) => void | Promise<void>;
  revealBusy?: boolean;
} & TextInputProps) {
  const [internalRevealed, setInternalRevealed] = useState(false);
  const controlled = revealedProp !== undefined && onToggleReveal !== undefined;
  const open = controlled ? revealedProp : internalRevealed;
  const handleToggle = () => {
    if (revealBusy) return;
    if (controlled) {
      void onToggleReveal(!revealedProp);
    } else {
      setInternalRevealed((v) => !v);
    }
  };
  return (
    <View style={{ gap: 6 }}>
      <Text style={form.label}>{label}</Text>
      <View style={{ position: 'relative', justifyContent: 'center' }}>
        <TextInput
          accessibilityLabel={label}
          placeholderTextColor="#8A93A8"
          autoCorrect={false}
          {...props}
          secureTextEntry={!!secureTextEntry && !open}
          style={[form.input, secureTextEntry && { paddingRight: 48 }, style]}
        />
        {!!secureTextEntry && (
          <Pressable
            accessibilityRole="button"
            accessibilityLabel={open ? `Hide ${label}` : `Show ${label}`}
            accessibilityState={{ expanded: open, busy: !!revealBusy }}
            hitSlop={8}
            disabled={!!revealBusy}
            onPress={handleToggle}
            style={fieldStyles.eyeBtn}
          >
            {revealBusy ? <ActivityIndicator size="small" color={colors.mute} /> : <EyeIcon open={open} />}
          </Pressable>
        )}
      </View>
    </View>
  );
}

function EyeIcon({ open }: { open: boolean }) {
  return (
    <Svg width={20} height={20} viewBox="0 0 24 24" fill="none">
      <Path
        d="M2.5 12s3.5-6.5 9.5-6.5 9.5 6.5 9.5 6.5-3.5 6.5-9.5 6.5S2.5 12 2.5 12Z"
        stroke={colors.mute}
        strokeWidth={1.8}
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <Circle cx={12} cy={12} r={2.8} stroke={colors.mute} strokeWidth={1.8} />
      {!open && (
        <Path
          d="M4 4l16 16"
          stroke={colors.mute}
          strokeWidth={1.8}
          strokeLinecap="round"
        />
      )}
    </Svg>
  );
}

const fieldStyles = StyleSheet.create({
  eyeBtn: {
    position: 'absolute',
    right: 4,
    width: 42,
    height: 46,
    alignItems: 'center',
    justifyContent: 'center',
    borderRadius: 10,
  },
});

export function RowLink({ title, sub, onPress, last, danger }: { title: string; sub?: string; onPress: () => void; last?: boolean; danger?: boolean }) {
  return (
    <Pressable accessibilityRole="button" onPress={onPress}
      style={[{ flexDirection: 'row', alignItems: 'center', gap: 12, paddingVertical: 13, minHeight: 58 }, !last && { borderBottomWidth: 1, borderBottomColor: colors.line }]}>
      <View style={{ flex: 1 }}>
        <Text style={{ fontWeight: '700', fontSize: 17, color: danger ? '#8A1010' : colors.ink }}>{title}</Text>
        {!!sub && <Text style={form.mute} numberOfLines={1}>{sub}</Text>}
      </View>
      <Text style={{ fontSize: 24, color: colors.mute }}>›</Text>
    </Pressable>
  );
}

export function Toggle({ title, sub, value, onChange, last }: { title: string; sub?: string; value: boolean; onChange: (v: boolean) => void; last?: boolean }) {
  return (
    <Pressable accessibilityRole="switch" accessibilityState={{ checked: value }} accessibilityLabel={title} onPress={() => onChange(!value)}
      style={[{ flexDirection: 'row', alignItems: 'center', gap: 12, paddingVertical: 12, minHeight: 58 }, !last && { borderBottomWidth: 1, borderBottomColor: colors.line }]}>
      <View style={{ flex: 1 }}>
        <Text style={{ fontWeight: '700', fontSize: 16, color: colors.ink }}>{title}</Text>
        {!!sub && <Text style={{ fontSize: 13, color: colors.mute }}>{sub}</Text>}
      </View>
      <View style={{ width: 52, height: 32, borderRadius: 16, backgroundColor: value ? colors.brand : '#8A93A8', justifyContent: 'center' }}>
        <View style={{ width: 28, height: 28, borderRadius: 14, backgroundColor: '#fff', marginLeft: value ? 22 : 2 }} />
      </View>
    </Pressable>
  );
}

export function KV({ label, value, last }: { label: string; value: string; last?: boolean }) {
  return (
    <View style={[{ flexDirection: 'row', justifyContent: 'space-between', gap: 12, paddingVertical: 14 }, !last && { borderBottomWidth: 1, borderBottomColor: colors.line }]}>
      <Text style={{ color: colors.mute, fontSize: 16 }}>{label}</Text>
      <Text style={{ color: colors.ink, fontSize: 16, fontWeight: '700', flexShrink: 1, textAlign: 'right' }}>{value}</Text>
    </View>
  );
}
