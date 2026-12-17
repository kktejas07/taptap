import { useEffect, useState } from 'react';
import { Animated, Easing, StyleSheet, View } from 'react-native';
import { WavesIcon } from './Art';

/** Two expanding rings around the contactless symbol. */
export function Rings() {
  const [a] = useState(() => new Animated.Value(0));
  const [b] = useState(() => new Animated.Value(0));
  useEffect(() => {
    const run = (v: Animated.Value, delay: number) => Animated.loop(Animated.sequence([
      Animated.delay(delay),
      Animated.timing(v, { toValue: 1, duration: 2400, easing: Easing.out(Easing.ease), useNativeDriver: true }),
    ]));
    const x = run(a, 0), y = run(b, 1200);
    x.start(); y.start();
    return () => { x.stop(); y.stop(); };
  }, [a, b]);
  const ring = (v: Animated.Value) => ({
    transform: [{ scale: v.interpolate({ inputRange: [0, 1], outputRange: [0.5, 1.15] }) }],
    opacity: v.interpolate({ inputRange: [0, 1], outputRange: [0.9, 0] }),
  });
  return (
    <View style={s.rings}>
      <Animated.View style={[s.ring, ring(a)]} />
      <Animated.View style={[s.ring, ring(b)]} />
      <View style={s.ringCore}><WavesIcon /></View>
    </View>
  );
}

const s = StyleSheet.create({
  rings: { width: 260, height: 260, alignItems: 'center', justifyContent: 'center' },
  ring: { position: 'absolute', width: 260, height: 260, borderRadius: 130, borderWidth: 4, borderColor: '#fff' },
  ringCore: { width: 140, height: 140, borderRadius: 70, backgroundColor: '#fff', alignItems: 'center', justifyContent: 'center' },
});
