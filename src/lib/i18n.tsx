import React, { createContext, useContext, useEffect, useMemo, useState } from 'react';
import { I18nManager, Platform } from 'react-native';
import { store } from './storage';

export type Lang = 'en' | 'hi' | 'te' | 'ar';
export const LANGS: { code: Lang; label: string }[] = [
  { code: 'en', label: 'English' }, { code: 'hi', label: 'हिन्दी' }, { code: 'te', label: 'తెలుగు' }, { code: 'ar', label: 'العربية' },
];
const KEY = 'tappay.lang';

type Dict = Record<string, string>;
const en: Dict = {
  amountToCollect: 'Amount to collect', charge: 'Charge', enterAmount: 'Enter an amount', today: 'Today', payments: 'Payments', settings: 'Settings',
  tapTap: 'Tap Tap', upiQr: 'UPI QR', cardTap: 'Card tap', customerCode: "Customer's Tap Tap code (6 digits)", scanCode: "Scan the customer's code",
  noInternet: 'No internet connection', noInternetHelp: 'Nothing has been charged. Check Wi-Fi or mobile data, then press Charge again. It is safe to retry.',
  profile: 'Profile', bank: 'Bank account', staffPhones: 'Staff phones', security: 'Security', notifications: 'Notifications', language: 'Language',
  accounting: 'GST and accounting', accountingSub: 'GSTIN, GST invoices, sales export', payWithTapTap: 'Pay with Tap Tap', salesByDay: 'Sales by day',
  referShop: 'Refer a shop', help: 'Help', terms: 'Terms and privacy', signOut: 'Sign out', yesSignOut: 'Yes, sign out', stayIn: 'Stay signed in', deleteAccount: 'Delete account',
  appLock: 'App lock', appLockOn: 'Fingerprint or face is asked when the app opens', appLockOff: 'Ask for fingerprint or face when the app opens',
  appLockHelp: 'Uses your phone screen lock. Nothing is stored by Tap Tap.', unlock: 'Unlock Tap Tap', locked: 'Tap Tap is locked', unlockWhy: 'Unlock to see your shop',
  lockNotAvailable: 'Set up a screen lock or fingerprint on this phone first.', lockWebNo: 'App lock works in the phone app.',
  chooseLanguage: 'Choose your language', restartForLayout: 'Close and reopen Tap Tap to switch the reading direction.', langNote: 'Some screens are still in English.',
  gstin: 'GSTIN (15 characters)', gstRate: 'GST included in your prices', gstOff: 'No GST invoices', save: 'Save', saved: 'Saved.',
  gstHelp: 'Prices are treated as tax-inclusive and split into CGST and SGST. This is not tax advice: check with your accountant.',
  exportTitle: 'Sales export', exportHelp: 'A spreadsheet file (CSV) of every payment, for your accountant.', last7: 'Last 7 days', last30: 'Last 30 days', thisMonth: 'This month', exportNow: 'Export',
  exportReady: 'Export ready.', gstInvoice: 'Open GST invoice',
  pushTitle: 'Alerts on this phone', pushSub: 'For example "₹1,250 received"', pushOn: 'Alerts are on for this phone.', pushDenied: 'Allowed in phone settings? Alerts are blocked for Tap Tap.',
  pushNoProject: 'Alerts need the full app build. They are not available in this preview.', pushWeb: 'Alerts work in the phone app.',
  payment_sound: 'Sound when a payment arrives', paid: 'Payment received alerts', declined: 'Declined payments', needs_review: 'Payments that need a check', refunds: 'Refund alerts', daily_summary: 'Daily summary email', news: 'Tips and product news',
};
const hi: Dict = {
  amountToCollect: 'वसूली की राशि', charge: 'वसूल करें', enterAmount: 'राशि दर्ज करें', today: 'आज', payments: 'भुगतान', settings: 'सेटिंग',
  tapTap: 'टैप टैप', upiQr: 'UPI QR', cardTap: 'कार्ड टैप', customerCode: 'ग्राहक का टैप टैप कोड (6 अंक)', scanCode: 'ग्राहक का कोड स्कैन करें',
  noInternet: 'इंटरनेट नहीं है', noInternetHelp: 'कुछ भी चार्ज नहीं हुआ। वाई-फ़ाई या मोबाइल डेटा जाँचें, फिर दोबारा दबाएँ। दोबारा करना सुरक्षित है।',
  profile: 'प्रोफ़ाइल', bank: 'बैंक खाता', staffPhones: 'स्टाफ़ के फ़ोन', security: 'सुरक्षा', notifications: 'सूचनाएँ', language: 'भाषा',
  accounting: 'GST और हिसाब', accountingSub: 'GSTIN, GST इनवॉइस, बिक्री एक्सपोर्ट', payWithTapTap: 'टैप टैप से भुगतान', salesByDay: 'दिन के अनुसार बिक्री',
  referShop: 'दुकान को सुझाएँ', help: 'मदद', terms: 'शर्तें और गोपनीयता', signOut: 'साइन आउट', yesSignOut: 'हाँ, साइन आउट करें', stayIn: 'साइन इन रहें', deleteAccount: 'खाता हटाएँ',
  appLock: 'ऐप लॉक', appLockOn: 'ऐप खुलते समय फ़िंगरप्रिंट या चेहरा पूछा जाता है', appLockOff: 'ऐप खुलते समय फ़िंगरप्रिंट या चेहरा माँगें',
  appLockHelp: 'आपके फ़ोन का स्क्रीन लॉक इस्तेमाल होता है। टैप टैप कुछ भी सहेजता नहीं है।', unlock: 'टैप टैप खोलें', locked: 'टैप टैप लॉक है', unlockWhy: 'अपनी दुकान देखने के लिए खोलें',
  lockNotAvailable: 'पहले इस फ़ोन में स्क्रीन लॉक या फ़िंगरप्रिंट सेट करें।', lockWebNo: 'ऐप लॉक फ़ोन ऐप में चलता है।',
  chooseLanguage: 'अपनी भाषा चुनें', restartForLayout: 'पढ़ने की दिशा बदलने के लिए टैप टैप बंद करके दोबारा खोलें।', langNote: 'कुछ स्क्रीन अभी अंग्रेज़ी में हैं।',
  gstin: 'GSTIN (15 अक्षर)', gstRate: 'आपकी कीमतों में शामिल GST', gstOff: 'GST इनवॉइस नहीं', save: 'सहेजें', saved: 'सहेज लिया।',
  gstHelp: 'कीमतें टैक्स सहित मानी जाती हैं और CGST व SGST में बँटती हैं। यह टैक्स सलाह नहीं है: अपने अकाउंटेंट से पूछें।',
  exportTitle: 'बिक्री एक्सपोर्ट', exportHelp: 'हर भुगतान की स्प्रेडशीट फ़ाइल (CSV), आपके अकाउंटेंट के लिए।', last7: 'पिछले 7 दिन', last30: 'पिछले 30 दिन', thisMonth: 'यह महीना', exportNow: 'एक्सपोर्ट',
  exportReady: 'एक्सपोर्ट तैयार है।', gstInvoice: 'GST इनवॉइस खोलें',
  pushTitle: 'इस फ़ोन पर अलर्ट', pushSub: 'जैसे "₹1,250 मिले"', pushOn: 'इस फ़ोन के लिए अलर्ट चालू हैं।', pushDenied: 'फ़ोन सेटिंग में अनुमति दें। टैप टैप के अलर्ट अभी बंद हैं।',
  pushNoProject: 'अलर्ट के लिए पूरा ऐप बिल्ड चाहिए। इस प्रीव्यू में उपलब्ध नहीं।', pushWeb: 'अलर्ट फ़ोन ऐप में चलते हैं।',
  payment_sound: 'भुगतान आने पर आवाज़', declined: 'अस्वीकृत भुगतान', needs_review: 'जिन भुगतानों की जाँच चाहिए', daily_summary: 'रोज़ का सारांश ईमेल', news: 'सुझाव और प्रोडक्ट समाचार',
};
const te: Dict = {
  amountToCollect: 'వసూలు చేయాల్సిన మొత్తం', charge: 'వసూలు చేయండి', enterAmount: 'మొత్తం నమోదు చేయండి', today: 'ఈ రోజు', payments: 'చెల్లింపులు', settings: 'సెట్టింగ్‌లు',
  tapTap: 'ట్యాప్ ట్యాప్', upiQr: 'UPI QR', cardTap: 'కార్డ్ ట్యాప్', customerCode: 'కస్టమర్ ట్యాప్ ట్యాప్ కోడ్ (6 అంకెలు)', scanCode: 'కస్టమర్ కోడ్‌ను స్కాన్ చేయండి',
  noInternet: 'ఇంటర్నెట్ లేదు', noInternetHelp: 'ఏమీ ఛార్జ్ కాలేదు. వై-ఫై లేదా మొబైల్ డేటా చూసి, మళ్ళీ నొక్కండి. మళ్ళీ ప్రయత్నించడం సురక్షితం.',
  profile: 'ప్రొఫైల్', bank: 'బ్యాంక్ ఖాతా', staffPhones: 'సిబ్బంది ఫోన్లు', security: 'భద్రత', notifications: 'నోటిఫికేషన్లు', language: 'భాష',
  accounting: 'GST మరియు లెక్కలు', accountingSub: 'GSTIN, GST ఇన్వాయిస్‌లు, అమ్మకాల ఎగుమతి', payWithTapTap: 'ట్యాప్ ట్యాప్‌తో చెల్లించండి', salesByDay: 'రోజువారీ అమ్మకాలు',
  referShop: 'దుకాణాన్ని సూచించండి', help: 'సహాయం', terms: 'నిబంధనలు మరియు గోప్యత', signOut: 'సైన్ అవుట్', yesSignOut: 'అవును, సైన్ అవుట్', stayIn: 'సైన్ ఇన్‌లో ఉండండి', deleteAccount: 'ఖాతా తొలగించండి',
  appLock: 'యాప్ లాక్', appLockOn: 'యాప్ తెరిచినప్పుడు వేలిముద్ర లేదా ముఖం అడుగుతుంది', appLockOff: 'యాప్ తెరిచినప్పుడు వేలిముద్ర లేదా ముఖం అడగండి',
  appLockHelp: 'మీ ఫోన్ స్క్రీన్ లాక్ వాడుతుంది. ట్యాప్ ట్యాప్ ఏమీ నిల్వ చేయదు.', unlock: 'ట్యాప్ ట్యాప్ తెరవండి', locked: 'ట్యాప్ ట్యాప్ లాక్ అయ్యింది', unlockWhy: 'మీ దుకాణం చూడటానికి తెరవండి',
  lockNotAvailable: 'ముందు ఈ ఫోన్‌లో స్క్రీన్ లాక్ లేదా వేలిముద్ర సెట్ చేయండి.', lockWebNo: 'యాప్ లాక్ ఫోన్ యాప్‌లో పనిచేస్తుంది.',
  chooseLanguage: 'మీ భాషను ఎంచుకోండి', restartForLayout: 'చదివే దిశ మార్చడానికి ట్యాప్ ట్యాప్ మూసి మళ్ళీ తెరవండి.', langNote: 'కొన్ని స్క్రీన్లు ఇంకా ఇంగ్లీష్‌లో ఉన్నాయి.',
  gstin: 'GSTIN (15 అక్షరాలు)', gstRate: 'మీ ధరలలో కలిపిన GST', gstOff: 'GST ఇన్వాయిస్‌లు లేవు', save: 'సేవ్ చేయండి', saved: 'సేవ్ అయింది.',
  gstHelp: 'ధరలను పన్నుతో కలిపినవిగా తీసుకుని CGST, SGSTగా విభజిస్తాం. ఇది పన్ను సలహా కాదు: మీ అకౌంటెంట్‌ను అడగండి.',
  exportTitle: 'అమ్మకాల ఎగుమతి', exportHelp: 'ప్రతి చెల్లింపుతో స్ప్రెడ్‌షీట్ ఫైల్ (CSV), మీ అకౌంటెంట్ కోసం.', last7: 'గత 7 రోజులు', last30: 'గత 30 రోజులు', thisMonth: 'ఈ నెల', exportNow: 'ఎగుమతి',
  exportReady: 'ఎగుమతి సిద్ధంగా ఉంది.', gstInvoice: 'GST ఇన్వాయిస్ తెరవండి',
  pushTitle: 'ఈ ఫోన్‌లో అలర్ట్‌లు', pushSub: 'ఉదా. "₹1,250 వచ్చాయి"', pushOn: 'ఈ ఫోన్‌కు అలర్ట్‌లు ఆన్‌లో ఉన్నాయి.', pushDenied: 'ఫోన్ సెట్టింగ్‌లలో అనుమతించండి. ట్యాప్ ట్యాప్ అలర్ట్‌లు ఇప్పుడు నిరోధించబడ్డాయి.',
  pushNoProject: 'అలర్ట్‌లకు పూర్తి యాప్ బిల్డ్ కావాలి. ఈ ప్రివ్యూలో అందుబాటులో లేవు.', pushWeb: 'అలర్ట్‌లు ఫోన్ యాప్‌లో పనిచేస్తాయి.',
  payment_sound: 'చెల్లింపు వచ్చినప్పుడు శబ్దం', declined: 'తిరస్కరించిన చెల్లింపులు', needs_review: 'తనిఖీ అవసరమైన చెల్లింపులు', daily_summary: 'రోజువారీ సారాంశ ఈమెయిల్', news: 'చిట్కాలు మరియు ఉత్పత్తి వార్తలు',
};
const ar: Dict = {
  amountToCollect: 'المبلغ المراد تحصيله', charge: 'تحصيل', enterAmount: 'أدخل المبلغ', today: 'اليوم', payments: 'المدفوعات', settings: 'الإعدادات',
  tapTap: 'تاب تاب', upiQr: 'UPI QR', cardTap: 'البطاقة', customerCode: 'رمز تاب تاب للعميل (6 أرقام)', scanCode: 'امسح رمز العميل',
  noInternet: 'لا يوجد اتصال بالإنترنت', noInternetHelp: 'لم يتم خصم أي مبلغ. تحقق من الواي فاي أو بيانات الجوال ثم اضغط تحصيل مرة أخرى. إعادة المحاولة آمنة.',
  profile: 'الملف الشخصي', bank: 'الحساب البنكي', staffPhones: 'هواتف الموظفين', security: 'الأمان', notifications: 'الإشعارات', language: 'اللغة',
  accounting: 'ضريبة GST والحسابات', accountingSub: 'GSTIN وفواتير GST وتصدير المبيعات', payWithTapTap: 'ادفع عبر تاب تاب', salesByDay: 'المبيعات حسب اليوم',
  referShop: 'ادعُ متجرًا', help: 'مساعدة', terms: 'الشروط والخصوصية', signOut: 'تسجيل الخروج', yesSignOut: 'نعم، سجّل الخروج', stayIn: 'البقاء مسجّلًا', deleteAccount: 'حذف الحساب',
  appLock: 'قفل التطبيق', appLockOn: 'يُطلب البصمة أو الوجه عند فتح التطبيق', appLockOff: 'اطلب البصمة أو الوجه عند فتح التطبيق',
  appLockHelp: 'يستخدم قفل شاشة هاتفك. لا يخزّن تاب تاب أي شيء.', unlock: 'افتح تاب تاب', locked: 'تاب تاب مقفل', unlockWhy: 'افتح لرؤية متجرك',
  lockNotAvailable: 'فعّل قفل الشاشة أو البصمة على هذا الهاتف أولًا.', lockWebNo: 'قفل التطبيق يعمل في تطبيق الهاتف.',
  chooseLanguage: 'اختر لغتك', restartForLayout: 'أغلق تاب تاب وافتحه من جديد لتغيير اتجاه القراءة.', langNote: 'بعض الشاشات ما زالت بالإنجليزية.',
  gstin: 'GSTIN (15 حرفًا)', gstRate: 'ضريبة GST المضمّنة في أسعارك', gstOff: 'بدون فواتير GST', save: 'حفظ', saved: 'تم الحفظ.',
  gstHelp: 'تُعتبر الأسعار شاملة الضريبة وتُقسَّم إلى CGST وSGST. هذه ليست نصيحة ضريبية: استشر محاسبك.',
  exportTitle: 'تصدير المبيعات', exportHelp: 'ملف جدول بيانات (CSV) بكل المدفوعات لمحاسبك.', last7: 'آخر 7 أيام', last30: 'آخر 30 يومًا', thisMonth: 'هذا الشهر', exportNow: 'تصدير',
  exportReady: 'التصدير جاهز.', gstInvoice: 'افتح فاتورة GST',
  pushTitle: 'تنبيهات على هذا الهاتف', pushSub: 'مثل "وصل ₹1,250"', pushOn: 'التنبيهات مفعّلة لهذا الهاتف.', pushDenied: 'اسمح بها من إعدادات الهاتف. تنبيهات تاب تاب محظورة حاليًا.',
  pushNoProject: 'التنبيهات تحتاج إلى النسخة الكاملة من التطبيق. غير متاحة في هذه المعاينة.', pushWeb: 'التنبيهات تعمل في تطبيق الهاتف.',
  payment_sound: 'صوت عند وصول دفعة', declined: 'المدفوعات المرفوضة', needs_review: 'مدفوعات تحتاج إلى مراجعة', daily_summary: 'بريد الملخص اليومي', news: 'نصائح وأخبار المنتج',
};
const DICTS: Record<Lang, Dict> = { en, hi, te, ar };
export type Key = keyof typeof en;

const isRtl = (l: Lang) => l === 'ar';

/** Web: flip the page direction. Phone: Android and iOS only change layout direction after a restart. */
function applyDirection(l: Lang): boolean {
  if (Platform.OS === 'web') {
    const root = (globalThis as any).document?.documentElement;
    if (root) { root.dir = isRtl(l) ? 'rtl' : 'ltr'; root.lang = l; }
    return false;
  }
  I18nManager.allowRTL(true);
  if (I18nManager.isRTL !== isRtl(l)) { I18nManager.forceRTL(isRtl(l)); return true; }
  return false;
}

type Ctx = { lang: Lang; setLang: (l: Lang) => Promise<boolean>; t: (k: Key) => string; rtl: boolean };
const I18nCtx = createContext<Ctx>({ lang: 'en', setLang: async () => false, t: (k) => en[k], rtl: false });
export const useI18n = () => useContext(I18nCtx);

export function I18nProvider({ children }: { children: React.ReactNode }) {
  const [lang, setL] = useState<Lang>('en');
  useEffect(() => {
    store.get(KEY).then((v) => {
      if (v && v in DICTS) { setL(v as Lang); applyDirection(v as Lang); }
    }).catch(() => {});
  }, []);
  const value = useMemo<Ctx>(() => ({
    lang, rtl: isRtl(lang),
    t: (k) => DICTS[lang][k] ?? en[k] ?? String(k),
    setLang: async (l) => { await store.set(KEY, l); setL(l); return applyDirection(l); },
  }), [lang]);
  return <I18nCtx.Provider value={value}>{children}</I18nCtx.Provider>;
}
