// Offline demonstration only. Neither this entry point nor its fixtures ship to Jira.
const {buildSync} = require('esbuild');
const fs = require('node:fs');
const path = require('node:path');
const [input, output] = process.argv.slice(2);
const report = JSON.parse(fs.readFileSync(input, 'utf8'));
if (!report.review?.teams?.length) throw Error('Kataloglu örnek rapor gerekiyor.');
const staticFile = name => fs.readFileSync(path.join(__dirname, '../static', name), 'utf8');
const js = buildSync({
  entryPoints: [path.join(__dirname, '../src/page.js')],
  bundle: true, minify: true, write: false,
  alias: {'@forge/bridge': path.join(__dirname, 'preview-bridge.cjs')},
}).outputFiles[0].text;
const html = staticFile('index.html')
  .replace('<link rel="stylesheet" href="./page.css">', () => '<style>' + staticFile('page.css') + '</style>')
  .replace('<header>ArchGuard AI</header>', '<header>ArchGuard AI · Çevrimdışı simülasyon</header>')
  .replace('Bu Jira projesine bağlı ekipleri Teamwork Graph üzerinden kontrol edin.',
    'Jira bağlantısı yok. Örnek rapor ve temsili ekip kimlikleri kullanılıyor. Düğme, iki ekipli bir Graph yanıtını canlandırır.')
  .replace('Proje ekiplerini getir', 'Örnek ekipleri getir')
  .replace('<script src="./app.js"></script>', () =>
    '<script type="application/json" id="sample">' + JSON.stringify(report).replaceAll('<','\\u003c') +
    '</script><script>' + js.replaceAll('</script','<\\/script') + '</script>');
fs.writeFileSync(output, html);
