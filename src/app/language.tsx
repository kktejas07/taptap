import { useState } from 'react';
import { ScrollView, Text, View } from 'react-native';
import { LANGS, useI18n } from '../lib/i18n';
import { RowLink, form } from '../lib/ui';

export default function Language() {
  const { lang, setLang, t } = useI18n();
  const [restart, setRestart] = useState(false);
  return (
    <ScrollView contentContainerStyle={form.wrap}>
      <Text style={form.h1}>{t('chooseLanguage')}</Text>
      <View style={form.card}>
        {LANGS.map((l, i) => (
          <RowLink key={l.code} title={l.label} sub={l.code === lang ? '✓' : undefined} last={i === LANGS.length - 1}
            onPress={async () => setRestart(await setLang(l.code))} />
        ))}
      </View>
      {restart && <Text style={form.ok}>{t('restartForLayout')}</Text>}
      <Text style={form.mute}>{t('langNote')}</Text>
    </ScrollView>
  );
}
