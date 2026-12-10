const fs = require("node:fs");
const path = require("node:path");
const ts = require("typescript");

const [root, eventId, ...fields] = process.argv.slice(2);
if (!fs.statSync(root).isDirectory()) throw new Error("Tüketici kökü dizin olmalı");
const files = ts.sys.readDirectory(root, [".ts"], ["**/node_modules", "**/.git"]).sort();
const program = ts.createProgram(files, { noEmit: true, target: ts.ScriptTarget.ESNext });
const checker = program.getTypeChecker();
const hits = [];

function walk(node, visit) {
  visit(node);
  ts.forEachChild(node, child => walk(child, visit));
}

function isSubscription(callee) {
  if (!ts.isIdentifier(callee)) return false;
  const spec = checker.getSymbolAtLocation(callee)?.declarations?.[0];
  return spec && ts.isImportSpecifier(spec)
    && (spec.propertyName ?? spec.name).text === "subscribe"
    && spec.parent.parent.parent.moduleSpecifier.text === "@archguard/events";
}

for (const file of files) {
  const source = program.getSourceFile(file);
  if (source.isDeclarationFile) continue;
  const diagnostics = program.getSyntacticDiagnostics(source);
  if (diagnostics.length) {
    throw new Error(file + ": " + ts.flattenDiagnosticMessageText(diagnostics[0].messageText, "\n"));
  }
  walk(source, call => {
    if (!ts.isCallExpression(call) || !isSubscription(call.expression)) return;
    const [topic, handler] = call.arguments;
    if (!topic || !ts.isStringLiteral(topic) || topic.text !== eventId || !handler) return;
    if (!ts.isArrowFunction(handler) && !ts.isFunctionExpression(handler)) return;
    const parameter = handler.parameters[0]?.name;
    if (!parameter || !ts.isIdentifier(parameter)) return;
    const payload = checker.getSymbolAtLocation(parameter);
    walk(handler.body, access => {
      if (!ts.isPropertyAccessExpression(access) && !ts.isElementAccessExpression(access)) return;
      if (!ts.isIdentifier(access.expression) || checker.getSymbolAtLocation(access.expression) !== payload) return;
      const key = ts.isPropertyAccessExpression(access) ? access.name : access.argumentExpression;
      if (ts.isElementAccessExpression(access) && !ts.isStringLiteral(key)) return;
      if (!fields.includes(key.text)) return;
      const parent = access.parent;
      if (ts.isDeleteExpression(parent) || (ts.isBinaryExpression(parent)
          && parent.left === access && parent.operatorToken.kind === ts.SyntaxKind.EqualsToken)) return;
      const relative = path.relative(root, file);
      hits.push({
        field: key.text, service: relative.split(path.sep)[0], file: path.normalize(file),
        line: source.getLineAndCharacterOfPosition(key.getStart(source)).line + 1,
      });
    });
  });
}
process.stdout.write(JSON.stringify(hits));
