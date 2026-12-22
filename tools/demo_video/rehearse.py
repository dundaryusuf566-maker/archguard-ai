"""Rehearse the Android ScreenshotTest without Android (Tur 7).

    python tools/demo_video/rehearse.py [--fonts FONTS] [--shots DIR]

Walks the steps of ScreenshotTest.tour() on the HTML rebuild of the viewer (viewer.js) with the rule that made the
real test fail: a lazy list only holds the items that overlap the screen, so a node outside it cannot be found or
clicked. The earlier versions of the test are walked too and must fail where CI saw them fail; otherwise the rebuild
is not a usable stand-in. This is a layout estimate, not a test run: Compose, Robolectric, lint and Gradle are not
involved, and only CI can say that the real test passes.
"""
import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import viewer_data  # noqa: E402

CONFIGS = {"en-light": {}, "en-dark": {"dark": True}, "tr-light": {"lang": "tr"}, "en-large-text": {"scale": 1.5}}
# commit -> (what that version of the test did, the configurations CI saw fail and the step)
VERSIONS = {
    "2ddb7eb": ({}, {name: "teams chip" for name in CONFIGS}),
    "95c7858": ({"scrollBack": True}, {"en-large-text": "teams chip"}),
    "e91abc6": ({"scrollBack": True, "scrollChips": True}, {"en-large-text": "last report"}),
    "now": ({"scrollBack": True, "scrollChips": True, "scrollHome": True}, {}),
}
WALK = """([options, how]) => {
  document.body.innerHTML = '<div id=p></div>';
  const strings = DATA.strings[options.lang ?? 'en'], v = Viewer.create(document.getElementById('p'), DATA, options);
  const composed = () => [...v.inner.children].filter(e => { const y = v.draw(); return e.offsetTop < y + v.list.offsetHeight && e.offsetTop + e.offsetHeight > y; });
  const has = text => composed().some(e => e.dataset.text.includes(text));
  const toItem = e => v.set({y: e.offsetTop - 16});
  const toText = text => { if (!has(text)) { const e = [...v.inner.children].find(e => e.dataset.text.includes(text)); if (!e) return false; toItem(e); } return has(text); };
  const chip = key => {
    if (!composed().some(e => e.dataset.key === 'chips')) return false;
    const node = document.querySelector(`[data-node="chip-${key}"]`), width = v.list.offsetWidth - 32;
    const inside = () => { v.draw(); return node.offsetLeft < v.state.x + width && node.offsetLeft + node.offsetWidth > v.state.x; };
    if (!inside() && how.scrollChips) v.set({x: Math.min(node.offsetLeft, v.maxX())});
    if (!inside()) return false;
    v.set({section: key, y: Math.min(v.state.y, v.max())}); return true;
  };
  if (!has(strings.open_samples)) return 'sample button';
  v.set({saved: DATA.samples, screen: 'storefront.json', section: 'overview', y: 0});
  if (!chip('findings')) return 'findings chip';
  if (!toText('totalAmount')) return 'totalAmount';
  if (how.scrollBack) toItem(v.inner.children[1]);
  if (!chip('teams')) return 'teams chip';
  if (!toText('Growth') || !has('Finance')) return 'teams';
  v.set({screen: 'home', y: 0});
  if (how.scrollHome) { if (!has(strings.open_samples) || !toText('dynamic-topics.json')) return 'last report'; }
  return has('dynamic-topics.json') ? null : 'last report';
}"""


def font_faces():
    return "".join(f'@font-face{{font-family:{family};src:url("fonts/{file}-{weight}-normal.woff2");font-weight:{weight};'
                   f'unicode-range:{ranges}}}' for family, file, ranges, weights in FONTS for weight in weights)


def page_html(data):
    faces = font_faces()
    script = (HERE / "viewer.js").read_text(encoding="utf-8")
    return (f"<!DOCTYPE html><meta charset=utf-8><style>*{{margin:0;padding:0}}{faces}</style><body><script>{script}\n"
            f"const DATA={json.dumps(data, ensure_ascii=False)};document.head.insertAdjacentHTML('beforeend',"
            "'<style>'+Viewer.CSS+'</style>');window.Viewer=Viewer;window.DATA=DATA</script>")


FONTS = [("Roboto", "roboto-latin", "U+0000-00FF,U+2000-206F,U+2190-2199,U+2212", (400, 500, 700)),
         ("Roboto", "roboto-latin-ext", "U+0100-024F", (400, 500, 700)),
         ("'Roboto Mono'", "roboto-mono-latin", "U+0000-00FF,U+2000-206F,U+2190-2199,U+2212", (400,))]


def main():
    from playwright.sync_api import sync_playwright
    import shutil
    import tempfile
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--fonts", type=Path)
    parser.add_argument("--shots", type=Path, help="also save the rebuilt screens as PNG")
    args = parser.parse_args()
    data, wrong = viewer_data.load(), 0
    with tempfile.TemporaryDirectory() as folder, sync_playwright() as p:
        folder = Path(folder)
        (folder / "fonts").mkdir()
        for font in args.fonts.glob("roboto*.woff2") if args.fonts else []:
            shutil.copy(font, folder / "fonts")
        (folder / "page.html").write_text(page_html(data), encoding="utf-8")
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 411, "height": 891}, device_scale_factor=2)
        page.goto((folder / "page.html").as_uri())
        page.evaluate("() => { Viewer.create(document.body.appendChild(document.createElement('div')), DATA); "
                      "return document.fonts.ready }")
        for version, (how, expected) in VERSIONS.items():
            got = {name: page.evaluate(WALK, [options, how]) for name, options in CONFIGS.items()}
            got = {name: step for name, step in got.items() if step}
            wrong += got != expected
            print(f"{version}: {'as CI' if version != 'now' else 'passes'}" if got == expected
                  else f"{version}: DIFFERS, expected {expected}", "·", got or "all four walk through")
        if args.shots:
            args.shots.mkdir(parents=True, exist_ok=True)
            for name, options in CONFIGS.items():
                for key, state in {"home": {}, "report": {"saved": data["samples"], "screen": "storefront.json"},
                                   "findings": {"section": "findings", "y": 0}, "teams": {"section": "teams", "y": 0},
                                   "saved": {"screen": "home", "y": 0}}.items():
                    page.evaluate("([o,s,first]) => { if (first) { document.body.innerHTML='<div id=p></div>'; window.v="
                                  "Viewer.create(document.getElementById('p'),DATA,o) } v.set(s) }",
                                  [options, state, key == "home"])
                    page.screenshot(path=args.shots / f"{name}-{key}.png")
        browser.close()
    return 1 if wrong else 0


if __name__ == "__main__":
    raise SystemExit(main())
