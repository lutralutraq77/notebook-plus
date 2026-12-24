import { enUS } from './en-US';

export { enUS };

// Each language is its own file for the browser, loaded when it is chosen.
// English is always there, as the fallback for missing texts.
const loaders = {
  'zh-CN': () => import('./zh-CN').then((m) => m.zhCN),
  'zh-TW': () => import('./zh-TW').then((m) => m.zhTW),
  'pt-BR': () => import('./pt-BR').then((m) => m.ptBR),
  'ja-JP': () => import('./ja-JP').then((m) => m.jaJP),
  'it-IT': () => import('./it-IT').then((m) => m.itIT),
  'fr-FR': () => import('./fr-FR').then((m) => m.frFR),
  'ru-RU': () => import('./ru-RU').then((m) => m.ruRU),
  'bn-IN': () => import('./bn-IN').then((m) => m.bnIN),
  'ca-ES': () => import('./ca-ES').then((m) => m.caES),
  'es-ES': () => import('./es-ES').then((m) => m.esES),
  'de-DE': () => import('./de-DE').then((m) => m.deDE),
  'pl-PL': () => import('./pl-PL').then((m) => m.plPL),
  'tr-TR': () => import('./tr-TR').then((m) => m.trTR),
} as const;

export type TranslationKeys = typeof enUS;

export type LanguageCode = 'en-US' | keyof typeof loaders;

/** A language's texts, or null for a code without its own translation. */
export async function loadLocale(code: string): Promise<object | null> {
  if (code === 'en-US') return enUS;
  return Object.hasOwn(loaders, code) ? loaders[code as keyof typeof loaders]() : null;
}

export type Language = {
  code: LanguageCode;
  label: string;
};

export const languages: Language[] = [
  { code: 'en-US', label: 'English' },
  { code: 'tr-TR', label: 'Türkçe' },
  { code: 'ca-ES', label: 'Català' },
  { code: 'zh-CN', label: '简体中文' },
  { code: 'zh-TW', label: '繁體中文' },
  { code: 'pt-BR', label: 'Português' },
  { code: 'ja-JP', label: '日本語' },
  { code: 'it-IT', label: 'Italiano' },
  { code: 'fr-FR', label: 'Français' },
  { code: 'ru-RU', label: 'Русский' },
  { code: 'bn-IN', label: 'বাংলা' },
  { code: 'es-ES', label: 'Español' },
  { code: 'de-DE', label: 'Deutsch' },
  { code: 'pl-PL', label: 'Polski' },
];
