import { afterAll, describe, expect, it } from 'vitest'
import i18n, { i18nReady } from './i18n'
import { languages, loadLocale } from './locales'
import { resources } from './locales/all'

afterAll(() => i18n.changeLanguage('en-US'))

describe('languages load on demand', () => {
  it('starts with only English loaded', async () => {
    await i18nReady
    expect(i18n.hasResourceBundle('en-US', 'translation')).toBe(true)
    expect(i18n.hasResourceBundle('fr-FR', 'translation')).toBe(false)
  })

  it('has the texts by the time a language change resolves', async () => {
    await i18n.changeLanguage('fr-FR')
    expect(i18n.t('common.save')).toBe(resources['fr-FR'].translation.common.save)
  })

  it('falls back to English for a language without a translation', async () => {
    await i18n.changeLanguage('xx-XX')
    expect(i18n.t('common.save')).toBe(resources['en-US'].translation.common.save)
  })

  it('can load every language in the menu', async () => {
    for (const { code } of languages) {
      expect(await loadLocale(code), code).toEqual(resources[code].translation)
    }
    expect(await loadLocale('constructor')).toBeNull()
  })
})
