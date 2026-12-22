// Offline demonstration only. Neither this entry point nor its fixtures ship to Jira.
const {buildSync} = require('esbuild');
const fs = require('node:fs');
const path = require('node:path');
const [input, output] = process.argv.slice(2);
const report = JSON.parse(fs.readFileSync(input, 'utf8'));
if (!report.review?.teams?.length) throw Error('A sample report with a catalog is needed.');
const staticFile = name => fs.readFileSync(path.join(__dirname, '../static', name), 'utf8');
const js = buildSync({
  entryPoints: [path.join(__dirname, '../src/page.js')],
  bundle: true, minify: true, write: false,
  alias: {'@forge/bridge': path.join(__dirname, 'preview-bridge.cjs')},
}).outputFiles[0].text;
const html = staticFile('index.html')
  .replace('<link rel="stylesheet" href="./page.css">', () => '<style>' + staticFile('page.css') + '</style>')
  .replace('<header>ArchGuard AI</header>', '<header>ArchGuard AI · Offline simulation</header>')
  .replace('Check the teams linked to this Jira project through Teamwork Graph.',
    'Not connected to Jira. A sample report and made-up team ids are used. The button simulates a Graph answer with two teams.')
  .replace('Get the project teams', 'Get the sample teams')
  .replace('<script src="./app.js"></script>', () =>
    '<script type="application/json" id="sample">' + JSON.stringify(report).replaceAll('<','\\u003c') +
    '</script><script>' + js.replaceAll('</script','<\\/script') + '</script>');
fs.writeFileSync(output, html);
