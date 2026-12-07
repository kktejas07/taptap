import React from 'react';
import Svg, { Circle, G, Path, Rect } from 'react-native-svg';
import { colors } from './ui';

const INK = colors.ink, BLUE = colors.brand, RED = colors.accent;
const hand = { fill: '#FFFFFF', stroke: INK, strokeWidth: 3 };

function Phone({ x }: { x: number }) {
  return (<><Rect x={x} y={10} width={100} height={180} rx={16} fill={INK} /><Rect x={x + 8} y={22} width={84} height={156} rx={8} fill="#FFFFFF" /></>);
}

/** A hand holding a card next to a phone. */
export function TapArt({ width = 304 }: { width?: number }) {
  return (
    <Svg width={width} height={(width * 200) / 320} viewBox="0 0 320 200" accessibilityLabel="A hand holding a card next to a phone">
      <Phone x={40} />
      <Circle cx={90} cy={100} r={26} fill={BLUE} />
      <Path d="M82 100l6 6 11-13" fill="none" stroke="#FFFFFF" strokeWidth={4} strokeLinecap="round" strokeLinejoin="round" />
      <Path d="M156 80a30 30 0 0 1 0 40M170 68a48 48 0 0 1 0 64" fill="none" stroke={BLUE} strokeWidth={5} strokeLinecap="round" />
      <Rect x={262} y={150} width={50} height={50} rx={6} fill={BLUE} />
      <Rect x={258} y={96} width={46} height={72} rx={18} {...hand} />
      <G transform="rotate(-10 236 100)">
        <Rect x={192} y={70} width={92} height={58} rx={8} fill={RED} />
        <Rect x={202} y={84} width={17} height={13} rx={3} fill="#FFFFFF" />
        <Rect x={244} y={92} width={50} height={22} rx={11} {...hand} />
      </G>
    </Svg>
  );
}

/** A shield with a tick. */
export function ShieldArt({ size = 104 }: { size?: number }) {
  return (
    <Svg width={(size * 92) / 104} height={size} viewBox="0 0 92 104" accessibilityLabel="Shield with a tick">
      <Path d="M46 4l38 14v30c0 26-16 44-38 52C24 92 8 74 8 48V18z" fill={BLUE} />
      <Path d="M28 52l13 13 24-28" fill="none" stroke="#FFFFFF" strokeWidth={8} strokeLinecap="round" strokeLinejoin="round" />
    </Svg>
  );
}

/** A hand holding a phone that shows a payment received. */
export function PaidArt({ width = 304 }: { width?: number }) {
  return (
    <Svg width={width} height={(width * 200) / 320} viewBox="0 0 320 200" accessibilityLabel="A hand holding a phone that shows a payment received">
      <Rect x={122} y={150} width={92} height={60} rx={22} {...hand} />
      <Phone x={110} />
      <Circle cx={160} cy={80} r={30} fill={BLUE} />
      <Path d="M147 80l9 9 17-19" fill="none" stroke="#FFFFFF" strokeWidth={5} strokeLinecap="round" strokeLinejoin="round" />
      <Rect x={130} y={124} width={60} height={12} rx={6} fill={INK} />
      <Rect x={138} y={144} width={44} height={8} rx={4} fill="#C5CBDC" />
      {[98, 121, 144].map((y) => <Rect key={y} x={96} y={y} width={24} height={18} rx={9} {...hand} />)}
      <Rect x={200} y={112} width={24} height={46} rx={12} {...hand} />
      <Circle cx={62} cy={48} r={7} fill={RED} /><Circle cx={258} cy={36} r={9} fill={BLUE} />
      <Circle cx={274} cy={92} r={5} fill={RED} /><Circle cx={48} cy={112} r={5} fill={BLUE} />
    </Svg>
  );
}

/** Contactless waves, used on the card-tap screen. */
export function WavesIcon({ size = 70, color = BLUE }: { size?: number; color?: string }) {
  return (
    <Svg width={size} height={size} viewBox="0 0 24 24" fill="none">
      <Path d="M6 8.5a8 8 0 0 1 0 7M10 6a12 12 0 0 1 0 12M14 3.5a17 17 0 0 1 0 17" stroke={color} strokeWidth={2.2} strokeLinecap="round" />
    </Svg>
  );
}
