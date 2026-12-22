const fs = require("node:fs");
const path = require("node:path");
const ts = require("typescript");

const graphMode = process.argv[2] === "--graph";
const [root, eventId, ...fields] = process.argv.slice(graphMode ? 3 : 2);
if (!fs.statSync(root).isDirectory()) throw new Error("The consumer root must be a folder");
// TypeScript and, since Tur 6d, plain JavaScript (ES modules and CommonJS require). Bundles and build output are skipped.
const EXTENSIONS = [".ts", ".tsx", ".mts", ".cts", ".js", ".jsx", ".mjs", ".cjs"];
const files = ts.sys.readDirectory(root, EXTENSIONS, ["**/node_modules", "**/.git", "**/dist", "**/build", "**/coverage",
  "**/*.min.js", "**/*.bundle.js"]).sort();
const program = ts.createProgram(files, { noEmit: true, target: ts.ScriptTarget.ESNext, allowJs: true, checkJs: false,
  maxNodeModuleJsDepth: 0 });
const checker = program.getTypeChecker();
const hits = [];
const subscriptions = [];
const publications = [];
const references = [];
const unresolved = [];
const unparsed = [];
// Event SDKs from events_config.py; the pilot SDK when run on its own.
const sdks = process.env.ARCHGUARD_EVENT_SDKS ? JSON.parse(process.env.ARCHGUARD_EVENT_SDKS) : [
  { id: "archguard-typescript", module: "@archguard/events", publish: ["publish"], subscribe: ["subscribe"],
    topicArg: 0, payloadArg: 1, handlerArg: 1 },
];
const sourceFiles = new Set(files.map(file => path.resolve(file)));

function walk(node, visit) {
  visit(node);
  ts.forEachChild(node, child => walk(child, visit));
}

function importOf(identifier) {
  const declaration = checker.getSymbolAtLocation(identifier)?.declarations?.[0];
  if (!declaration) return undefined;
  if (ts.isImportSpecifier(declaration)) {
    if (declaration.isTypeOnly || declaration.parent.parent.isTypeOnly) return undefined;
    return { module: declaration.parent.parent.parent.moduleSpecifier.text,
             name: (declaration.propertyName ?? declaration.name).text };
  }
  if (ts.isNamespaceImport(declaration)) return { module: declaration.parent.parent.moduleSpecifier.text };
  if (ts.isImportClause(declaration) && !declaration.isTypeOnly) return { module: declaration.parent.moduleSpecifier.text };
  // CommonJS: const bus = require("m"); const { publish } = require("m"); const { publish: send } = require("m")
  if (ts.isVariableDeclaration(declaration) && requiredModule(declaration.initializer)) {
    return { module: requiredModule(declaration.initializer) };
  }
  if (ts.isBindingElement(declaration) && ts.isObjectBindingPattern(declaration.parent)
      && ts.isVariableDeclaration(declaration.parent.parent) && requiredModule(declaration.parent.parent.initializer)) {
    const name = declaration.propertyName ?? declaration.name;
    if (ts.isIdentifier(name)) return { module: requiredModule(declaration.parent.parent.initializer), name: name.text };
  }
  return undefined;
}

function requiredModule(node) {
  if (node && ts.isCallExpression(node) && ts.isIdentifier(node.expression) && node.expression.text === "require"
      && node.arguments.length === 1 && ts.isStringLiteralLike(node.arguments[0])) return node.arguments[0].text;
  return undefined;
}

// `emit(...)` imported by name, or `bus.emit(...)` on an imported namespace, default or named object.
function eventCall(callee) {
  let found;
  if (ts.isIdentifier(callee)) {
    const imported = importOf(callee);
    if (imported?.name) found = { module: imported.module, method: imported.name };
  } else if (ts.isPropertyAccessExpression(callee) && ts.isIdentifier(callee.expression)) {
    const imported = importOf(callee.expression);
    if (imported) found = { module: imported.module, method: callee.name.text };
  }
  if (!found) return undefined;
  for (const sdk of sdks) {
    if (sdk.module !== found.module) continue;
    if ((sdk.publish || []).includes(found.method)) return { sdk, role: "publish" };
    if ((sdk.subscribe || []).includes(found.method)) return { sdk, role: "subscribe" };
  }
  return undefined;
}

function topicNode(call, sdk) {
  const argument = call.arguments[sdk.topicArg || 0];
  if (!argument || !sdk.topicProperty) return argument;
  if (!ts.isObjectLiteralExpression(argument)) return argument;
  for (const property of argument.properties) {
    const name = property.name && (ts.isIdentifier(property.name) || ts.isStringLiteral(property.name))
      ? property.name.text : undefined;
    if (name !== sdk.topicProperty) continue;
    if (ts.isPropertyAssignment(property)) return property.initializer;
    if (ts.isShorthandPropertyAssignment(property)) return property.name;
  }
  return null;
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
  } else if (requiredModule(node)) {
    const spec = requiredModule(node);
    if (spec.startsWith(".")) {
      const base = path.resolve(path.dirname(site.file), spec);
      const target = ["", ...EXTENSIONS, ...EXTENSIONS.map(e => "/index" + e)].map(e => base + e)
        .find(candidate => sourceFiles.has(candidate));
      if (target) {
        const relative = path.relative(root, target).split(path.sep);
        if (relative.length > 1) record("import", relative.join("/"), relative[0]);
      } else record("import", "");
    } else if (!/[:?#]/.test(spec)) record("import", spec);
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
    // Skip and report: a partial syntax tree could produce links that do not exist.
    const first = diagnostics[0];
    unparsed.push({
      service: path.relative(root, file).split(path.sep)[0], file: path.normalize(file),
      line: first.start === undefined ? 0 : source.getLineAndCharacterOfPosition(first.start).line + 1,
      reason: ts.flattenDiagnosticMessageText(first.messageText, "\n"),
    });
    continue;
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
    const event = eventCall(call.expression);
    if (!event) return;
    const { sdk, role: method } = event;
    const handler = sdk.handlerArg === undefined ? undefined : call.arguments[sdk.handlerArg];
    const required = method === "publish" ? sdk.payloadArg : sdk.handlerArg;
    const argument = topicNode(call, sdk);
    if (argument === undefined || (required !== undefined && !call.arguments[required])) return;
    const nodes = argument && ts.isArrayLiteralExpression(argument) && argument.elements.length
      ? argument.elements : [argument];
    const texts = nodes.map(node => (node ? constantText(node) : ""));
    if (texts.some(text => !text)) unresolved.push({ ...site, kind: "event", role: method, reason: "dynamic-topic" });
    for (const text of texts.filter(Boolean)) {
      if (method === "publish") publications.push({ topic: text, ...site });
      else subscriptions.push({ topic: text, ...site });
    }
    const topic = { text: texts.length === 1 ? texts[0] : "" };
    if (method === "publish" || !topic.text || !handler) return;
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
      // Keys read below the field (Tur 6e): event.address.city, event["address"]["city"], event.lines[0].sku.
      const path = [key.text];
      let outer = access;
      for (;;) {
        let up = outer.parent;
        while (up && (ts.isNonNullExpression(up) || ts.isParenthesizedExpression(up) || ts.isAsExpression(up))) up = up.parent;
        if (up && ts.isPropertyAccessExpression(up) && !(ts.isCallExpression(up.parent) && up.parent.expression === up)) {
          path.push(up.name.text);
        } else if (up && ts.isElementAccessExpression(up) && ts.isStringLiteral(up.argumentExpression)) {
          path.push(up.argumentExpression.text);
        } else if (!(up && ts.isElementAccessExpression(up) && ts.isNumericLiteral(up.argumentExpression))) {
          break;
        }
        outer = up;
      }
      const parent = outer.parent;
      if (ts.isDeleteExpression(parent) || (ts.isBinaryExpression(parent)
          && parent.left === outer && parent.operatorToken.kind === ts.SyntaxKind.EqualsToken)) return;
      hits.push({
        field: path.join("."), ...site, topic: topic.text, subscriptionLine: site.line,
        line: source.getLineAndCharacterOfPosition(key.getStart(source)).line + 1,
      });
    });
  });
}
process.stdout.write(JSON.stringify(graphMode ? { hits, subscriptions, publications, references, unresolved, unparsed } : hits));
