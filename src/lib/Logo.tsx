import React from 'react';
import { Text, View } from 'react-native';
import Svg, { Circle } from 'react-native-svg';
import { colors } from './ui';

/** Tap Tap mark: two overlapping circles (two taps). */
export function LogoMark({ size = 28, onDark = false }: { size?: number; onDark?: boolean }) {
  return (
    <Svg width={(size * 44) / 32} height={size} viewBox="0 0 44 32">
      <Circle cx={15} cy={16} r={13} fill={onDark ? '#FFFFFF' : colors.brand} />
      <Circle cx={30} cy={16} r={13} fill={colors.accent} opacity={onDark ? 1 : 0.9} />
    </Svg>
  );
}

export function Logo({ size = 24 }: { size?: number }) {
  return (
    <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
      <LogoMark size={size} />
      <Text style={{ fontSize: size * 0.9, fontWeight: '800', color: colors.ink, letterSpacing: -0.5 }}>tap tap</Text>
    </View>
  );
}
