import { router, useLocalSearchParams } from 'expo-router';
import { useState } from 'react';
import { Pressable, StyleSheet, Text, TextInput, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { ApiFailure } from '../../lib/api';
import { useSession } from '../../lib/session';
import { Button, colors } from '../../lib/ui';

const WORDS = ['', 'Poor', 'Could be better', 'Okay', 'Good', 'Excellent'];
const TAGS = ['Quick payment', 'Friendly staff', 'Good prices', 'Long wait'];

export default function FeedbackScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const { api } = useSession();
  const [rating, setRating] = useState(0);
  const [tags, setTags] = useState<string[]>([]);
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');

  async function send() {
    setBusy(true); setErr('');
    try {
      await api!.sendFeedback(id, { rating, tags, note: note.trim() || undefined });
      router.replace('/');
    } catch (e) {
      // Already rated is fine from the customer's point of view: go back to the counter.
      if (e instanceof ApiFailure && e.code === 'already_rated') router.replace('/');
      else setErr(e instanceof ApiFailure ? e.message : 'Could not send feedback');
    } finally { setBusy(false); }
  }

  return (
    <SafeAreaView style={s.wrap}>
      <View style={s.mid}>
        <Text style={s.title}>How was your visit?</Text>
        <View style={s.stars}>
          {[1, 2, 3, 4, 5].map((n) => (
            <Pressable key={n} accessibilityRole="button" accessibilityLabel={`${n} out of 5`} onPress={() => setRating(n)} style={s.starBtn}>
              <Text style={[s.star, n <= rating && { color: colors.accent }]}>{n <= rating ? '★' : '☆'}</Text>
            </Pressable>
          ))}
        </View>
        <Text style={s.word}>{WORDS[rating] || 'Tap a star'}</Text>
        <View style={s.tags}>
          {TAGS.map((t) => {
            const on = tags.includes(t);
            return (
              <Pressable key={t} accessibilityRole="button" accessibilityState={{ selected: on }}
                onPress={() => setTags(on ? tags.filter((x) => x !== t) : [...tags, t])} style={[s.tag, on && s.tagOn]}>
                <Text style={[s.tagText, on && { color: '#fff' }]}>{t}</Text>
              </Pressable>
            );
          })}
        </View>
        <TextInput style={s.input} value={note} onChangeText={setNote} maxLength={280} placeholder="Anything to add? (optional)" placeholderTextColor="#8A93A8" />
        {!!err && <Text style={s.err}>{err}</Text>}
      </View>
      <View style={{ gap: 12 }}>
        <Button title="Send feedback" onPress={send} busy={busy} disabled={rating === 0} />
        <Button title="Skip" kind="ghost" onPress={() => router.replace('/')} />
      </View>
    </SafeAreaView>
  );
}

const s = StyleSheet.create({
  wrap: { flex: 1, padding: 22, backgroundColor: colors.bg, justifyContent: 'space-between' },
  mid: { alignItems: 'center', gap: 18, marginTop: 24 },
  title: { fontSize: 38, fontWeight: '800', color: colors.ink, textAlign: 'center', letterSpacing: -1 },
  stars: { flexDirection: 'row', gap: 4 },
  starBtn: { width: 58, height: 58, alignItems: 'center', justifyContent: 'center' },
  star: { fontSize: 46, color: colors.ink },
  word: { fontSize: 18, fontWeight: '700', color: colors.ink },
  tags: { flexDirection: 'row', flexWrap: 'wrap', gap: 8, justifyContent: 'center' },
  tag: { borderWidth: 1, borderColor: '#C5CBDC', backgroundColor: '#fff', borderRadius: 999, paddingVertical: 12, paddingHorizontal: 16 },
  tagOn: { backgroundColor: colors.ink, borderColor: colors.ink },
  tagText: { fontWeight: '700', color: colors.ink },
  input: { alignSelf: 'stretch', backgroundColor: '#fff', borderWidth: 1, borderColor: '#C5CBDC', borderRadius: 14, padding: 14, fontSize: 16, color: colors.ink },
  err: { color: colors.bad, textAlign: 'center' },
});
