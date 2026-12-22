import com.sun.source.tree.*;
import com.sun.source.util.JavacTask;
import com.sun.source.util.SourcePositions;
import com.sun.source.util.TreeScanner;
import com.sun.source.util.Trees;
import javax.tools.*;
import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.util.*;

/** Parse source only. Do not run attribution, annotation processors or project build tools. */
public final class ServiceScanner extends TreeScanner<Void, Void> {
    static final String WEB = "org.springframework.web.bind.annotation.";
    static final String LISTENER = "org.springframework.kafka.annotation.KafkaListener";
    static final String KAFKA = "org.springframework.kafka.core.KafkaTemplate";
    static final String FEIGN = "org.springframework.cloud.openfeign.FeignClient";
    static final String REST = "org.springframework.web.client.RestTemplate";
    static final String CLIENT = "org.springframework.web.client.RestClient";
    static final String REACTIVE = "org.springframework.web.reactive.function.client.WebClient";
    static final Set<String> HTTP = Set.of("getForObject", "getForEntity", "postForObject",
        "postForEntity", "postForLocation", "put", "delete", "patchForObject", "exchange",
        "execute", "headForHeaders", "optionsForAllow");
    static final Set<String> ROUTES = Set.of("GetMapping", "PostMapping", "PutMapping",
        "PatchMapping", "DeleteMapping", "RequestMapping");

    final CompilationUnitTree unit;
    final SourcePositions positions;
    final String file;
    final Map<String, String> imports = new HashMap<>();
    final Set<String> wildcards = new HashSet<>();
    Map<String, String> types = new HashMap<>(), constants = new HashMap<>();
    Map<String, String> fields = Map.of();
    List<String> prefixes = List.of();

    ServiceScanner(CompilationUnitTree unit, SourcePositions positions) {
        this.unit = unit;
        this.positions = positions;
        file = Path.of(unit.getSourceFile().toUri()).toString();
    }

    long line(Tree tree) {
        return unit.getLineMap().getLineNumber(positions.getStartPosition(unit, tree));
    }

    // Delimit records independently of newlines, path separators and non-ASCII identifiers.
    void emit(String kind, Tree tree, String... values) {
        StringBuilder record = new StringBuilder(kind).append('\t').append(line(tree));
        record.append('\t').append(encoded(file));
        for (String value : values) record.append('\t').append(encoded(value));
        System.out.println(record);
    }

    static String encoded(String value) {
        return Base64.getEncoder().encodeToString(value.getBytes(StandardCharsets.UTF_8));
    }

    boolean matches(String name, String full) {
        if (full.equals(name)) return true;
        if (name == null || name.contains(".") || !full.endsWith("." + name)) return false;
        if (imports.containsKey(name)) return full.equals(imports.get(name));
        return wildcards.contains(full.substring(0, full.lastIndexOf('.')));
    }

    boolean annotated(AnnotationTree a, String full) {
        return matches(a.getAnnotationType().toString(), full);
    }

    boolean hasKey(AnnotationTree annotation, String... names) {
        for (ExpressionTree argument : annotation.getArguments()) {
            String key = argument instanceof AssignmentTree a ? a.getVariable().toString() : "value";
            if (Arrays.asList(names).contains(key)) return true;
        }
        return false;
    }

    List<String> paths(AnnotationTree annotation) {
        return hasKey(annotation, "path", "value") ? values(annotation, "path", "value") : List.of("");
    }

    List<String> methods(AnnotationTree annotation, String route) {
        if (!route.equals("RequestMapping"))
            return List.of(route.replace("Mapping","").toUpperCase(Locale.ROOT));
        for (ExpressionTree expr : annotation.getArguments()) {
            if (!(expr instanceof AssignmentTree a) || !a.getVariable().toString().equals("method")) continue;
            ExpressionTree value = a.getExpression();
            var verbs = value instanceof NewArrayTree array ? array.getInitializers() : List.of(value);
            List<String> methods = new ArrayList<>();
            if (verbs != null) for (Tree verb : verbs) {
                String name = verb.toString();
                name = name.substring(name.lastIndexOf('.') + 1);
                if (name.matches("GET|HEAD|POST|PUT|PATCH|DELETE|OPTIONS|TRACE")) methods.add(name);
            }
            return methods;
        }
        return List.of("ANY");
    }

    @Override public Void visitImport(ImportTree node, Void unused) {
        String target = node.getQualifiedIdentifier().toString();
        if (!node.isStatic()) {
            if (target.endsWith(".*")) wildcards.add(target.substring(0, target.length()-2));
            else imports.put(target.substring(target.lastIndexOf('.') + 1), target);
        }
        emit("import", node, target);
        return null;
    }

    String text(Tree value) {
        if (value instanceof LiteralTree literal && literal.getValue() instanceof String s) return s;
        if (value instanceof IdentifierTree id) return constants.get(id.getName().toString());
        return null;
    }

    List<String> values(AnnotationTree annotation, String... names) {
        List<String> result = new ArrayList<>();
        for (ExpressionTree expr : annotation.getArguments()) {
            String key = "value";
            if (expr instanceof AssignmentTree a) {
                key = a.getVariable().toString();
                expr = a.getExpression();
            }
            if (!Arrays.asList(names).contains(key)) continue;
            List<? extends ExpressionTree> items = expr instanceof NewArrayTree array
                ? array.getInitializers() : List.of(expr);
            if (items == null) continue;
            for (Tree item : items) {
                String value = text(item);
                if (value != null && !value.contains("${") && !value.contains("#{")) result.add(value);
            }
        }
        return result;
    }

    // Listener topics that are not literals or same-class constants: runtime properties, SpEL, fields.
    int dynamicValues(AnnotationTree annotation, String... names) {
        int count = 0;
        for (ExpressionTree expr : annotation.getArguments()) {
            String key = "value";
            if (expr instanceof AssignmentTree a) {
                key = a.getVariable().toString();
                expr = a.getExpression();
            }
            if (!Arrays.asList(names).contains(key)) continue;
            List<? extends ExpressionTree> items = expr instanceof NewArrayTree array
                ? array.getInitializers() : List.of(expr);
            if (items == null) continue;
            for (Tree item : items) {
                String value = text(item);
                if (value == null || value.isBlank() || value.contains("${") || value.contains("#{")) count++;
            }
        }
        return count;
    }

    static String host(String url) {
        if (url == null) return "";
        try {
            URI uri = URI.create(url);
            String scheme = uri.getScheme();
            if (!"http".equalsIgnoreCase(scheme) && !"https".equalsIgnoreCase(scheme)) return "";
            if (uri.getHost() == null || uri.getPort() > 65535) return "";
            int port = uri.getPort();
            int standard = scheme.equalsIgnoreCase("https") ? 443 : 80;
            return uri.getHost().toLowerCase(Locale.ROOT) + (port == -1 || port == standard ? "" : ":" + port);
        } catch (IllegalArgumentException ignored) {
            return "";
        }
    }

    void bind(VariableTree variable) {
        String name = variable.getName().toString();
        Tree type = variable.getType();
        if (type instanceof ParameterizedTypeTree generic) type = generic.getType();
        types.put(name, type == null ? "" : type.toString());
        String literal = text(variable.getInitializer());
        constants.remove(name);
        if (variable.getModifiers().getFlags().contains(javax.lang.model.element.Modifier.FINAL)
                && literal != null) constants.put(name, literal);
    }

    @Override public Void visitClass(ClassTree node, Void unused) {
        var previousTypes = types;
        var previousConstants = constants;
        var previousPrefixes = prefixes;
        var previousFields = fields;
        types = new HashMap<>();
        constants = new HashMap<>();
        for (Tree member : node.getMembers()) if (member instanceof VariableTree field) bind(field);
        fields = new HashMap<>(types);
        boolean controller = false;
        List<String> paths = List.of("");
        for (AnnotationTree a : node.getModifiers().getAnnotations()) {
            if (annotated(a, WEB + "RestController") || annotated(a,"org.springframework.stereotype.Controller"))
                controller = true;
            if (annotated(a, WEB + "RequestMapping")) paths = paths(a);
            if (annotated(a, FEIGN)) {
                boolean explicit = hasKey(a, "url");
                var targets = explicit ? values(a, "url") : values(a, "name", "value");
                String target = targets.isEmpty() ? "" : targets.get(0);
                emit(explicit ? "http" : "feign", a, explicit ? host(target) :
                    target.matches("[A-Za-z0-9.-]+") ? target.toLowerCase(Locale.ROOT) : "");
            }
        }
        prefixes = controller ? paths : List.of();
        scan(node.getMembers(), null);
        types = previousTypes;
        constants = previousConstants;
        prefixes = previousPrefixes;
        fields = previousFields;
        return null;
    }

    @Override public Void visitVariable(VariableTree node, Void unused) {
        scan(node.getInitializer(), null);
        bind(node);
        return null;
    }

    @Override public Void visitBlock(BlockTree node, Void unused) {
        var t = types;
        var c = constants;
        types = new HashMap<>(t);
        constants = new HashMap<>(c);
        super.visitBlock(node, unused);
        types = t;
        constants = c;
        return null;
    }

    @Override public Void visitMethod(MethodTree node, Void unused) {
        var t = types;
        var c = constants;
        types = new HashMap<>(t);
        constants = new HashMap<>(c);
        for (AnnotationTree a : node.getModifiers().getAnnotations()) {
            if (annotated(a, LISTENER)) {
                if (dynamicValues(a, "topics", "topicPattern") > 0) emit("unresolved", a, "subscribe");
                for (String topic : values(a, "topics")) {
                    if (topic.isBlank()) continue;
                    emit("subscribe", a, topic);
                    for (VariableTree param : node.getParameters()) {
                        if (param.getModifiers().getAnnotations().stream().anyMatch(h ->
                            annotated(h,"org.springframework.messaging.handler.annotation.Header"))) continue;
                        new PayloadReads(param.getName().toString(),topic,line(a)).scan(node.getBody(),null);
                        break;
                    }
                }
            }
            for (String route : ROUTES) {
                if (!annotated(a, WEB + route)) continue;
                var paths = paths(a);
                for (String prefix : prefixes) for (String path : paths) {
                    String joined = ("/" + prefix + "/" + path).replaceAll("/+", "/");
                    if (!joined.matches(".*[?#@].*") && !joined.contains(":"))
                        for (String verb : methods(a,route))
                            emit("route", a, verb, joined.length()>1 ? joined.replaceFirst("/$","") : joined);
                }
            }
        }
        for (VariableTree param : node.getParameters()) bind(param);
        scan(node.getBody(), null);
        types = t;
        constants = c;
        return null;
    }

    @Override public Void visitLambdaExpression(LambdaExpressionTree node, Void unused) {
        var t = types;
        var c = constants;
        types = new HashMap<>(t);
        constants = new HashMap<>(c);
        for (VariableTree param : node.getParameters()) bind(param);
        scan(node.getBody(),null);
        types = t;
        constants = c;
        return null;
    }

    String receiver(Tree expr) {
        if (expr instanceof IdentifierTree id) return types.get(id.getName().toString());
        if (expr instanceof MemberSelectTree field && field.getExpression().toString().equals("this"))
            return fields.get(field.getIdentifier().toString());
        if (expr instanceof NewClassTree created) return created.getIdentifier().toString();
        if (expr instanceof MethodInvocationTree call && call.getMethodSelect() instanceof MemberSelectTree member) {
            String type = receiver(member.getExpression());
            if (matches(type,CLIENT) || matches(type,REACTIVE)) return type;
        }
        return null;
    }

    @Override public Void visitMethodInvocation(MethodInvocationTree node, Void unused) {
        if (node.getMethodSelect() instanceof MemberSelectTree member && !node.getArguments().isEmpty()) {
            String type = receiver(member.getExpression());
            String method = member.getIdentifier().toString();
            String first = text(node.getArguments().get(0));
            if (matches(type,KAFKA) && method.equals("send") && node.getArguments().size() >= 2) {
                if (first != null && !first.isBlank()) emit("publish",node,first);
                else emit("unresolved",node,"publish");
            }
            if ((matches(type,REST) && HTTP.contains(method)) ||
                ((matches(type,CLIENT) || matches(type,REACTIVE)) && method.equals("uri")))
                emit("http",node,host(first));
        }
        return super.visitMethodInvocation(node,unused);
    }

    final class PayloadReads extends TreeScanner<Void,Void> {
        final String param,topic;
        final long subscription;

        PayloadReads(String param,String topic,long subscription) {
            this.param = param;
            this.topic = topic;
            this.subscription = subscription;
        }

        final java.util.Set<Tree> inner = java.util.Collections.newSetFromMap(new java.util.IdentityHashMap<>());

        void hit(Tree node,String field) {
            if (field != null) emit("read",node,topic,field,Long.toString(subscription));
        }

        /** The keys read from the payload along a chain (Tur 6e: nested fields): event.getAddress().getCity(),
         *  event.address.city, event.get("address"); null when the chain does not start at the payload. */
        List<String> chain(Tree tree) {
            if (tree instanceof ParenthesizedTree p) return chain(p.getExpression());
            if (tree instanceof TypeCastTree c) return chain(c.getExpression());
            if (tree instanceof IdentifierTree id) return id.getName().toString().equals(param) ? new ArrayList<>() : null;
            if (tree instanceof MemberSelectTree m) {
                List<String> base = chain(m.getExpression());
                if (base == null) return null;
                inner.add(m.getExpression());
                base.add(m.getIdentifier().toString());
                return base;
            }
            if (tree instanceof MethodInvocationTree call && call.getMethodSelect() instanceof MemberSelectTree method) {
                String name = method.getIdentifier().toString();
                String key = null;
                if (name.equals("get") && call.getArguments().size()==1) key = text(call.getArguments().get(0));
                else if (call.getArguments().isEmpty() && name.startsWith("get") && name.length()>3)
                    key = Character.toLowerCase(name.charAt(3)) + name.substring(4);
                else if (call.getArguments().isEmpty() && name.startsWith("is") && name.length()>2
                        && Character.isUpperCase(name.charAt(2)))
                    key = Character.toLowerCase(name.charAt(2)) + name.substring(3);
                else if (call.getArguments().isEmpty() && method.getExpression().toString().equals(param))
                    key = name;  // a record accessor: event.currency()
                if (key == null) return null;
                List<String> base = chain(method.getExpression());
                if (base == null) return null;
                inner.add(method.getExpression());
                inner.add(method);
                base.add(key);
                return base;
            }
            return null;
        }

        void read(Tree node) {
            if (inner.contains(node)) return;
            List<String> keys = chain(node);
            if (keys != null && !keys.isEmpty()) hit(node, String.join(".", keys));
        }

        @Override public Void visitMethodInvocation(MethodInvocationTree node, Void unused) {
            inner.add(node.getMethodSelect());  // event.x().toString: the select of a call is not a field read
            read(node);
            if (node.getMethodSelect() instanceof MemberSelectTree method &&
                    method.getExpression().toString().equals(param)) {
                return scan(node.getArguments(),unused);
            }
            return super.visitMethodInvocation(node,unused);
        }

        @Override public Void visitMemberSelect(MemberSelectTree node, Void unused) {
            read(node);
            return super.visitMemberSelect(node,unused);
        }

        @Override public Void visitAssignment(AssignmentTree node, Void unused) {
            return scan(node.getExpression(),unused);
        }
        @Override public Void visitClass(ClassTree node, Void unused) { return null; }
        @Override public Void visitLambdaExpression(LambdaExpressionTree node, Void unused) { return null; }
    }

    public static void main(String[] args) throws Exception {
        Path root = Path.of(args[0]);
        List<Path> paths = new ArrayList<>();
        try (var lines = Files.newBufferedReader(Path.of(args[1]), StandardCharsets.UTF_8)) {
            for (String line; (line = lines.readLine()) != null;)
                paths.add(root.resolve(new String(Base64.getDecoder().decode(line), StandardCharsets.UTF_8)));
        }
        JavaCompiler compiler = ToolProvider.getSystemJavaCompiler();
        DiagnosticCollector<JavaFileObject> diagnostics = new DiagnosticCollector<>();
        try (var files = compiler.getStandardFileManager(diagnostics, Locale.ROOT, StandardCharsets.UTF_8)) {
            JavacTask task = (JavacTask)compiler.getTask(null,files,diagnostics,List.of("-proc:none"),
                null,files.getJavaFileObjectsFromPaths(paths));
            SourcePositions positions = Trees.instance(task).getSourcePositions();
            Iterable<? extends CompilationUnitTree> units = task.parse();
            // Files with syntax errors are reported once and not scanned: a recovered tree could
            // produce links that do not exist.
            Map<URI, String> broken = new LinkedHashMap<>();
            for (var diagnostic : diagnostics.getDiagnostics()) {
                if (diagnostic.getKind() == Diagnostic.Kind.ERROR && diagnostic.getSource() != null) {
                    broken.putIfAbsent(diagnostic.getSource().toUri(),
                        diagnostic.getLineNumber() + "\t" + diagnostic.getCode());
                }
            }
            for (CompilationUnitTree unit : units) {
                URI uri = unit.getSourceFile().toUri();
                if (broken.containsKey(uri)) {
                    String[] parts = broken.get(uri).split("\t", 2);
                    System.out.println("unparsed\t" + Math.max(0, Long.parseLong(parts[0])) + "\t"
                        + encoded(Path.of(uri).toString()) + "\t" + encoded(parts[1]));
                    continue;
                }
                new ServiceScanner(unit,positions).scan(unit,null);
            }
        }
    }
}
