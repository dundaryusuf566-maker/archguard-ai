const fs = require("node:fs");
const path = require("node:path");
const ts = require("typescript");

const graphMode = process.argv[2] === "--graph";
const [root, eventId, ...fields] = process.argv.slice(graphMode ? 3 : 2);
if (!fs.statSync(root).isDirectory()) throw new Error("Tüketici kökü dizin olmalı");
const files = ts.sys.readDirectory(root, [".ts"], ["**/node_modules", "**/.git"]).sort();
const program = ts.createProgram(files, { noEmit: true, target: ts.ScriptTarget.ESNext });
const checker = program.getTypeChecker();
const hits = [];
const subscriptions = [];
const publications = [];
const references = [];
const unresolved = [];
const sourceFiles = new Set(files.map(file => path.resolve(file)));

function walk(node, visit) {
  visit(node);
  ts.forEachChild(node, child => walk(child, visit));
}

function importedMethod(callee, moduleName) {
  if (!ts.isIdentifier(callee)) return false;
  const spec = checker.getSymbolAtLocation(callee)?.declarations?.[0];
  if (spec && ts.isImportSpecifier(spec) && !spec.isTypeOnly && !spec.parent.parent.isTypeOnly
      && spec.parent.parent.parent.moduleSpecifier.text === moduleName) {
    return (spec.propertyName ?? spec.name).text;
  }
}

// A literal, or a const declared with a literal initializer and never reassigned.
function constantText(node) {
  if (ts.isStringLiteralLike(node)) return node.text;
  if (!ts.isIdentifier(node)) return "";
  const declarations = checker.getSymbolAtLocation(node)?.declarations || [];
  if (declarations.length !== 1) return "";
  const declaration = declarations[0];
  if (!ts.isVariableDeclaration(declaration) || !declaration.initializer
      || !(ts.getCombinedNodeFlags(declaration) & ts.NodeFlags.Const)) return "";
  const value = declaration.initializer;
  return ts.isStringLiteralLike(value) ? value.text : "";
}

function endpoint(kind, expression) {
  if (!expression || !ts.isStringLiteralLike(expression)) return "";
  try {
    const url = new URL(expression.text);
    if (!url.hostname) return "";
    if (kind === "http") return ["http:", "https:"].includes(url.protocol) ? url.host : "";
    const db = decodeURIComponent(url.pathname);
    if (["postgres:", "postgresql:"].includes(url.protocol) && /^\/[^/]+$/.test(db)) {
      return url.hostname.toLowerCase() + ":" + (url.port || "5432") + db;
    }
  } catch { /* Not a supported literal URL. */ }
  return "";
}

function reference(node, site) {
  const record = (kind, target, provider) => references.push({ ...site, kind, target, provider });
  if (ts.isImportDeclaration(node) || ts.isExportDeclaration(node)) {
    const spec = node.moduleSpecifier;
    if (!spec || !ts.isStringLiteral(spec)) return;
    if (spec.text.startsWith(".")) {
      const resolved = checker.getSymbolAtLocation(spec)?.declarations?.find(ts.isSourceFile);
      if (resolved && sourceFiles.has(path.resolve(resolved.fileName))) {
        const relative = path.relative(root, resolved.fileName).split(path.sep);
        if (relative.length > 1) record("import", relative.join("/"), relative[0]);
      } else record("import", "");
    } else if (!/[:?#]/.test(spec.text)) record("import", spec.text);
  } else if (ts.isCallExpression(node) && ts.isIdentifier(node.expression) && node.expression.text === "fetch") {
    const declarations = checker.getSymbolAtLocation(node.expression)?.declarations || [];
    if (declarations.length && declarations.every(d => program.isSourceFileDefaultLibrary(d.getSourceFile()))) {
      record("http", endpoint("http", node.arguments[0]));
    }
  } else if (ts.isNewExpression(node) && ["Pool", "Client"].includes(importedMethod(node.expression, "pg"))) {
    const config = node.arguments?.[0];
    let value;
    if (config && ts.isObjectLiteralExpression(config) && config.properties.every(p =>
        ts.isPropertyAssignment(p) && !ts.isComputedPropertyName(p.name))) {
      const options = config.properties.filter(p => p.name.text === "connectionString");
      if (options.length === 1) value = options[0].initializer;
    }
    record("database", endpoint("database", value));
  }
}

for (const file of files) {
  const source = program.getSourceFile(file);
  if (source.isDeclarationFile) continue;
  const diagnostics = program.getSyntacticDiagnostics(source);
  if (diagnostics.length) {
    throw new Error(file + ": " + ts.flattenDiagnosticMessageText(diagnostics[0].messageText, "\n"));
  }
  walk(source, call => {
    if (!ts.isCallExpression(call) && !ts.isNewExpression(call) &&
        !ts.isImportDeclaration(call) && !ts.isExportDeclaration(call)) return;
    const site = {
      service: path.relative(root, file).split(path.sep)[0], file: path.normalize(file),
      line: source.getLineAndCharacterOfPosition(call.getStart(source)).line + 1,
    };
    if (graphMode) reference(call, site);
    if (!ts.isCallExpression(call)) return;
    const method = importedMethod(call.expression, "@archguard/events");
    if (method !== "subscribe" && method !== "publish") return;
    const [argument, handler] = call.arguments;
    if (!argument || !handler) return;
    const topic = { text: constantText(argument) };
    if (!topic.text) {
      unresolved.push({ ...site, kind: "event", role: method, reason: "dynamic-topic" });
      return;
    }
    if (method === "publish") {
      publications.push({ topic: topic.text, ...site });
      return;
    }
    subscriptions.push({ topic: topic.text, ...site });
    if (topic.text !== eventId) return;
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
      hits.push({
        field: key.text, ...site, topic: topic.text, subscriptionLine: site.line,
        line: source.getLineAndCharacterOfPosition(key.getStart(source)).line + 1,
      });
    });
  });
}
process.stdout.write(JSON.stringify(graphMode ? { hits, subscriptions, publications, references, unresolved } : hits));
