"use strict";
// Language and theme of the browser pages (Tur 5). dashboard.py and impact_map.py replace the object below with
// the build language (ARCHGUARD_LANG) and the English messages the page uses. The person can switch language and theme
// in the header; the choice is kept in this browser (localStorage) and the page reloads in the new language.
const AG_I18N = /*I18N*/{lang:"tr",messages:{}};
function stored(key){try{return localStorage.getItem(key);}catch{return null;}}
function store(key,value){try{localStorage.setItem(key,value);}catch{}}
const LANG = ["tr","en"].includes(stored("archguard-lang")) ? stored("archguard-lang") : AG_I18N.lang;
const LOCALE = LANG==="tr" ? "tr-TR" : "en-GB";
function T(text,...args){
 let value = LANG==="tr" ? text : (AG_I18N.messages[text] ?? text);
 if(value.includes("||")){const [one,many]=value.split("||");value=args.length&&String(args[0])==="1"?one:many;}
 if(!args.length) return value;
 return value.replace(/\{\{|\}\}|\{(\d+)\}/g,(m,n)=>m==="{{"?"{":m==="}}"?"}":String(args[+n]));
}
const N = text => text; // marks a stored value whose display goes through T() later
// Names of contract changes (schema_compat.LABELS), shared by the dashboard and the impact map.
const CHANGE_LABELS={removed:N("Zorunlu alan kaldırıldı"),optional:N("Zorunlu alan isteğe bağlı oldu"),deleted:N("Sözleşme silindi"),
 "required-added":N("Yeni zorunlu alan"),"type-changed":N("Tür değişti"),"type-narrowed":N("Tür daraldı"),"type-widened":N("Tür genişledi"),
 "nullable-added":N("Alan boş (null) olabilir oldu"),"nullable-removed":N("Boş (null) değer artık kabul edilmiyor"),
 "enum-narrowed":N("İzin verilen değerler daraldı"),"enum-widened":N("Yeni izin verilen değer"),
 "constraint-tightened":N("Kısıt sıkılaştı"),"constraint-loosened":N("Kısıt gevşedi"),
 "property-removed":N("Alan kaldırıldı (kapalı şema)"),"property-added":N("Yeni alan (eski şema kapalı)"),
 closed:N("Şema ek alanlara kapandı"),opened:N("Şema ek alanlara açıldı"),unverified:N("Desteklenmeyen şema yapısı değişti"),
 "field-number-changed":N("Alan numarası değişti"),"field-removed":N("Alan kaldırıldı"),"number-reused":N("Alan numarası başka alana verildi"),
 "field-renamed":N("Alan yeniden adlandırıldı (numara korundu)"),
 "variant-added":N("Yeni seçenek (oneOf/anyOf)"),"variant-removed":N("Seçenek kaldırıldı (oneOf/anyOf)")};
function changeLabel(kind){return CHANGE_LABELS[kind]?T(CHANGE_LABELS[kind]):String(kind??"");}
function setLanguage(lang){store("archguard-lang",lang);location.reload();}
function applyTheme(theme){
 if(theme==="light"||theme==="dark") document.documentElement.dataset.theme=theme;
 else delete document.documentElement.dataset.theme;
}
function setTheme(theme){store("archguard-theme",theme);applyTheme(theme);}
applyTheme(stored("archguard-theme"));
function translateStatic(root=document){
 document.documentElement.lang=LANG;
 root.querySelectorAll("[data-i18n]").forEach(e=>{e.textContent=T(e.dataset.i18n);});
 root.querySelectorAll("[data-i18n-label]").forEach(e=>{e.setAttribute("aria-label",T(e.dataset.i18nLabel));});
 root.querySelectorAll("[data-i18n-title]").forEach(e=>{e.title=T(e.dataset.i18nTitle);});
}
const THEME_ICONS={
 auto:'<circle cx="12" cy="12" r="8"/><path d="M12 4a8 8 0 0 1 0 16z" fill="currentColor"/>',
 light:'<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
 dark:'<path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5z"/>'};
const THEME_NAMES={auto:N("Tema: otomatik"),light:N("Tema: açık"),dark:N("Tema: koyu")};
// The language list and the theme button in a page header; also translates the page's static text.
function setupPreferences(language,theme){
 translateStatic();
 language.value=LANG;
 language.onchange=e=>setLanguage(e.target.value);
 const show=mode=>{
  theme.innerHTML='<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true">'+THEME_ICONS[mode]+'</svg>';
  theme.setAttribute("aria-label",T(THEME_NAMES[mode]));theme.title=T(THEME_NAMES[mode]);
 };
 theme.onclick=()=>{
  const order=["auto","light","dark"],now=stored("archguard-theme")||"auto";
  const next=order[(order.indexOf(now)+1)%order.length];setTheme(next);show(next);
 };
 show(THEME_ICONS[stored("archguard-theme")]?stored("archguard-theme"):"auto");
}
