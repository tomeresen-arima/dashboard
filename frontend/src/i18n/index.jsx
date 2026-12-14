import React, { createContext, useContext, useState, useCallback } from "react";

// UI strings are keyed by their English text: t("Dashboard") looks up the
// current language's translation and falls back to the English key itself.
// Dictionaries live in ./locales/<lang>.js as { "English text": "translation" }.

const LANGS = ["en", "es", "fr", "de", "pt", "it"];

const localeModules = import.meta.glob("./locales/*.js", { eager: true });

const DICTS = {};
for (const [path, mod] of Object.entries(localeModules)) {
  const lang = path.match(/\.\/locales\/([a-z]{2})\.js$/)?.[1];
  if (lang) DICTS[lang] = mod.default || mod;
}

export const LANG_NAMES = {
  en: "English",
  es: "Español",
  fr: "Français",
  de: "Deutsch",
  pt: "Português",
  it: "Italiano",
};

function detectLang() {
  const saved = localStorage.getItem("lang");
  if (saved && LANGS.includes(saved)) return saved;
  const nav = (navigator.language || "en").slice(0, 2).toLowerCase();
  return LANGS.includes(nav) ? nav : "en";
}

const I18nContext = createContext(null);

export function I18nProvider({ children }) {
  const [lang, setLangState] = useState(detectLang);

  const setLang = useCallback((l) => {
    if (!LANGS.includes(l)) return;
    setLangState(l);
    localStorage.setItem("lang", l);
  }, []);

  const t = useCallback(
    (key, vars) => {
      if (key == null) return "";
      let s = DICTS[lang]?.[key] ?? key;
      if (vars) {
        for (const [k, v] of Object.entries(vars)) {
          s = s.replaceAll(`{{${k}}}`, v);
        }
      }
      return s;
    },
    [lang]
  );

  return (
    <I18nContext.Provider value={{ lang, setLang, t, langs: LANGS }}>
      {children}
    </I18nContext.Provider>
  );
}

export function useT() {
  const ctx = useContext(I18nContext);
  if (!ctx) throw new Error("useT must be used inside <I18nProvider>");
  return ctx.t;
}

export function useLang() {
  const ctx = useContext(I18nContext);
  if (!ctx) throw new Error("useLang must be used inside <I18nProvider>");
  const { lang, setLang, langs } = ctx;
  return { lang, setLang, langs };
}
