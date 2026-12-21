# Architecture compliance across Go, TypeScript, Python, Java, C# and Rust dependencies

Turkish original: [examples/architecture-guide.md](../../examples/architecture-guide.md) · Versioned policies, scopes, approval, preview, exceptions and rollback: [Policy guide](Policy-Guide.md)

ArchGuard matches calls with constant topic names made to a supported event SDK in Go, TypeScript, Python, Java, C# and Rust services. The service name is the first folder under the language's source root. A dependency arrow points **subscriber → publisher**; the event flow in the impact map runs the other way. A link does not prove that a message is sent in any given run.

## Combined graph

Import and HTTP arrows go from the calling or importing service to the provider. `architecture.after.edges` holds every directed relation with its files and lines. In the HTML report you can select a service to see its neighbours in both directions. This graph is a separate architecture check; the impact paths shown for a contract field keep following event evidence only.

- Go import paths and TypeScript package names match `modules` by full name or by the longest folder prefix. External packages are excluded by default. For TypeScript relative imports and re-exports the target the compiler resolves inside the scanned files is used. Type imports count as source dependencies too. Dynamic imports are out of scope.
- The Get, Head, Post and PostForm calls of Go `net/http` and TypeScript's global `fetch` are supported. The server and non-standard port of a constant URL are compared with the `hosts` keys. URL path, user info and query are not stored. The source locations of unmatched or dynamic addresses appear in `unresolvedReferences`. Addresses that come from deployment configuration are resolved with `--config-root` (see [Real repository measurement](Real-Repository-Measurement.md)).
- For Go `database/sql.Open` the postgres and pgx drivers are supported, for TypeScript `pg` named Pool and Client imports. A constant PostgreSQL URL is matched by server, port (default 5432) and database name. User name, password and query parameters are never recorded. Services that point to the same resource are grouped under `databases`. `addedSharing` and `removedSharing` in a PR report are changes in shared-resource membership. This match does not prove the same tables are accessed. Environment variables, DNS aliases, connection pool routing and addresses overridden by parameters are not verified at run time.

## Running

With Node, TypeScript and the Go analyzer ready in the project root, use the commands below for the samples. In the second command give the PR target branch.

```powershell
python archguard.py examples/published.json examples/published.json --consumers examples/consumers --producers examples/producers --architecture examples/architecture.json --catalog examples/services.json --html-out ArchGuard.html --json-out archguard.json
python archguard.py pr --base main --head HEAD --consumers examples/consumers --producers examples/producers --architecture examples/architecture.json --catalog examples/services.json --json-out archguard.json
```

The multi-language sample is for static analysis only; it does not run the services. The command below returns 1 because of a deliberately added HTTP cycle and layer violations. There are two compliant links and five links in total.

```powershell
python archguard.py examples/published.json examples/published.json --consumers examples/multilang/ts --producers examples/multilang/go --architecture examples/architecture.json --catalog examples/services.json --html-out Dependencies.html --json-out dependencies.json
```

In file mode services are read from the working folder. In PR mode the architecture check takes the source files of two Git revisions into temporary folders; the comparison is between the common ancestor and the PR's source commit. Uncommitted edits do not enter the comparison. Both scans use the same policy. In production take the reference policy from the protected target branch.

## Rules and score

The [sample policy](../../examples/architecture.json) holds the layers chosen for this pilot; it is not an approved company ADR. `layers` maps services to layers. `allows` lists the layers each layer may depend on; the same layer needs an explicit permission too. `forbidden` forbids specific subscriber–publisher pairs regardless of permissions. If an end of a matched link is undefined, an `unmapped` violation is raised. Every link that takes part in a cycle gets a return path.

The score is the share of compliant links among all matched links, times 100. Each consumer, provider, relation kind and target combination is counted once. One link can break several rules. Without any match no score is computed. Topics without a publisher are listed separately in `unresolvedTopics`. Dynamic topics, calls inside one service, unresolved references and shared databases do not enter the score.

In PR mode a violation id is the combination of the rule and the directed link, so a moved line alone does not create a new violation. Only new architecture violations fail the PR; existing and resolved ones are counted separately. File mode evaluates all architecture violations. A contract violation fails the check on its own in both modes. Exit codes: 0 passed, 1 violation, 2 input or analysis error.

Detailed evidence is in the `architecture` section of the JSON report and in the HTML report.

## Event SDK configuration

The Java, C# and Rust scanners recognise known frameworks such as Spring Kafka, MassTransit, RabbitMQ and rdkafka. In Go, Python and TypeScript events are usually published through an in-house library. Describe that library once:

```json
{
  "version": 1,
  "sdks": [
    {"id": "acme-python", "language": "python", "module": "acme.bus", "publish": ["emit"], "subscribe": ["on"], "topicKeyword": "topic"},
    {"id": "confluent", "language": "python", "client": "confluent_kafka.Producer", "publish": ["produce"], "topicKeyword": "topic"},
    {"id": "acme-kafka", "language": "typescript", "module": "@acme/kafka", "publish": ["send"], "topicProperty": "topic"},
    {"id": "acme-go", "language": "go", "module": "example.com/acme/bus", "publish": ["Emit"], "subscribe": ["On"]}
  ]
}
```

| Field | Meaning |
| --- | --- |
| `module` | The path the functions, or the object whose methods are called, are imported from: a Python module, npm package or Go package path. |
| `client` | Python only. A class or factory whose instance is assigned to a variable (`module.Class`). |
| `publish`, `subscribe` | Names of the publishing and listening functions or methods. In Python a listener can also be a decorator. |
| `topicArg` | Position of the topic argument. Default 0. |
| `topicKeyword` | The topic keyword in Python (`topic=`, `topics=`). |
| `topicProperty` | The property holding the topic in a TypeScript object argument (`send({topic: ...})`). |
| `payloadArg`, `handlerArg` (+ `...Keyword`) | When given, a call counts only if this argument is present. In Python and TypeScript `handlerArg` is also used for field-read evidence. |
| `includeDefaults` | With `false` the pilot SDKs (`archguard.events`, `@archguard/events`, `example.com/archguard/pilot/events`) are not recognised. |

The topic can be a string, a constant in the same file, or a list of these. In any other case the call is reported as "unresolved" and enters the coverage ratio. The report's `eventSdks` field shows which configuration was used. Unrecognised patterns (a client kept in an object attribute, a TypeScript client built by a chain, a topic in a Go struct field) are known limitation K1a; adding the single function that wraps the SDK to the configuration is usually enough.

## Accuracy measurement and coverage

Every language in `examples/accuracy/` has `orders` and `shipping` services. Cases are defined in `expected.json` with three labels. `positive` is a link that must be found. `negative` is similar code that must not produce a link: a call inside a string, a comment, a local function with the same name. `ambiguous` is a call whose target is known only at run time and must be reported as unresolved. The expected line is read from an `ACC[id]` marker in the source. A case without a marker, or a marker without a case, is an error. Every unlabeled finding counts as a false alarm.

```powershell
python tools/project.py accuracy
python accuracy.py --language python --language go --html-out lab-local/accuracy.html
python accuracy.py --update-baseline examples/accuracy/baseline.json
```

The report shows, per language and link kind (event, HTTP, module, contract), true findings, false alarms and missed relations; precision and recall; ambiguous cases reported and silent. If a case marked `critical` is missed or silent, the command returns 1. Every case that gets worse than the baseline counts as a regression. Update the baseline only after a deliberate improvement and mention the change in the review note. When a new miss is found, first add the smallest example and its marker to that language's folder.

API cases compare a service's published and proposed contracts. Removing a field, renaming, changing a type and an input that becomes required must be reported as incompatible. Adding an optional field must not.

Limits: the dataset is small and tests the patterns the analyzers support. A 100% result does not mean the same rate on real company code. Constants from another module, reassigned variables, topics read from configuration and wrapper functions are not resolved; such calls are never silent, they are reported as unresolved.

### Coverage state

Every architecture result has `coverage` and `compliance` fields. The denominator of the coverage ratio is the link candidates with evidence: resolved and unresolved calls. If there is an unresolved event, HTTP or module call, or a topic without a publisher, even a score of 100 is reported as `partial` with "full compliance not verified". With `--catalog`, gaps in critical services are listed separately. `--require-coverage` makes those gaps fail the PR.

## Developer review

`review.py` builds a review package from a report written with `--json-out`. In PR mode (`archguard.py pr`) violations are split into new and existing debt. File mode has no baseline, so findings are marked "no baseline" with a warning.

- **Summary:** new violations, contract findings, existing debt, closed violations, affected services, highest risk (P1–P3 with a catalog) and the suggested review order: new findings first, then contract findings, then severity and service criticality.
- **Warnings:** missing coverage, unresolved links in critical services, no baseline, services outside the catalog, evidence from an old revision and feedback due for review. Warnings are always shown, whatever the filters.
- **Evidence:** with `--repo`, lines are read from the report's `head` commit (otherwise `--commit` or HEAD), not from the working tree. States: verified, old revision (line missing), file missing, hidden (outside the repository). `--no-excerpts` removes source lines from packages meant for sharing.
- **Identity:** a finding id is derived from rule, consumer, provider, kind and target. A shifted line does not change the id.

### Feedback

```powershell
python review.py feedback add --store lab-local/feedback.jsonl --finding A-1234567890 --verdict false-alarm --reason "Called only in the test environment" --reviewer ayse --review-by 2027-01-31
python review.py report.json --repo . --feedback lab-local/feedback.jsonl --html-out lab-local/Review.html
```

If the log was bound to an organization with `python review.py feedback bind --store lab-local/feedback.jsonl acme platform`, the reviewer comes from the session and `--reviewer` is not used ([Security guide](Security.md#roles-and-duties)).

Verdicts are `false-alarm`, `expected-exception` and `true-issue`. A reason, a reviewer and a review date are mandatory; the date may be at most 180 days ahead. Feedback does not change a finding's rule, severity or state. It is summarised to the rule owner as a count per rule. To change a rule, prepare a policy draft and submit it for approval. Use `exceptions` (time-limited exceptions) for expected exceptions.

### Fix preview with tests

```powershell
python archguard.py remediate --python-root examples/remediation --architecture examples/architecture.json --out lab-local/remediation --test-command "python -m unittest"
```

The test command runs in a temporary copy of the source root, before and after the patch. A patch that breaks passing tests leaves the candidate list and cannot be approved. If tests already fail before the patch, the result is marked unreliable. The command stops after 600 seconds. Tests outside the source root cannot be compared (known limitation R2).

## Python AST

The first folder under `--python-root` is the service name; for example `examples/trilingual/python/invoice/consumer.py` belongs to `invoice`. UTF-8 Python sources are read with the standard library `ast`. The scan never runs project code. The Python interpreter used must support the syntax of the source; invalid syntax is reported as unparsed. Virtual environments, caches and local symbolic links are not scanned.

- **Events** · The pilot SDK name is `archguard.events`. `publish(topic, payload)`, `subscribe(topic, handler)` and `@subscribe(topic)` are matched with constant topic names. Functions, async functions and lambdas defined earlier in the same file are supported as callbacks. Company SDKs: see [Event SDK configuration](#event-sdk-configuration).
- **Field evidence** · Reads of `event.currency`, `event["currency"]` and `event.get("currency")` on the callback's first parameter are followed, including simple local renames. Writes and deletes are not reads. Callbacks in other files, dynamic field names, nested functions and every possible control flow are not analysed.
- **HTTP** · `requests` and `httpx` module calls and `urllib.request.urlopen` are recognised. Only host and non-standard port are reported. Dynamic or unmatched targets appear as unresolved references. Session objects and custom client wrappers are out of scope.
- **Modules** · Absolute Python imports are matched to the longest dot-bounded prefix in the `modules` mapping. For `from pilot import payments` an explicitly mapped `pilot.payments` wins. Relative, dynamic and unmapped modules are not service links.

### Three-language check

After `python tools/project.py demo`, pick the `trilingual.json` sample in `lab-local/Pilot.html`. Python `invoice` reads the Go `payments` event. The event Python produces reaches the Go `ledger` service and from there TypeScript `reporting`. The use of the removed `currency` field is on line 9 of the Python source; the next two impacts are potential.

Dependency arrows run against the event flow. Python's `reporting.test` request creates the cycle `invoice → reporting → ledger → invoice`. Three of five links are noncompliant, and the same HTTP link also breaks the layer rule: four architecture violations and 40/100 compliance.

In PR mode give the source roots relative to the repository root, for example `python archguard.py pr --base main --go-root examples/producers --python-root examples/trilingual/python --consumers examples/trilingual/ts --architecture examples/architecture.json`. PR analysis reads committed files. The Bitbucket variable `ARCHGUARD_PYTHON_ROOT` and `pythonRoot` in the automation configuration are optional.

## Java and Spring

The first folder under `--java-root` is the service name. JDK 17+ is required. The tool looks for javac on PATH, then under JAVA_HOME and the standard install folders, compiles its helper in a temporary folder and uses the same JDK's java. Sources are parsed as UTF-8 with the JDK tree API. No build, annotation processing or project start-up is run. Without a JDK the Java tests are skipped; an analysis that asks for Java sources fails with a clear error.

```powershell
python archguard.py examples/published.json examples/proposed.json --go-root examples/producers --python-root examples/trilingual/python --java-root examples/four-language/java --consumers examples/four-language/ts --architecture examples/architecture.json --catalog examples/services.json --json-out lab-local/four-language.json
```

The sample has a contract change and an architecture violation; exit code 1 is expected. In PR mode folders are relative to the repository root. Use `ARCHGUARD_JAVA_ROOT` for Bitbucket and `javaRoot` for automation; both are optional.

### Recognised constructs

- **Packages** · Normal, static and wildcard import targets match the longest dot-bounded package name in `modules`. Unmapped external packages are skipped.
- **Spring HTTP** · Explicitly typed RestTemplate, RestClient and WebClient clients and FeignClient declarations. For a constant absolute URL only host and non-standard port are kept. A Feign service name is looked up in `hosts`, then among the service names in `layers`. Dynamic or relative URLs can become unresolved references. Spring Cloud `lb://` names and `spring.application.name` are resolved with `--config-root`.
- **REST** · In Controller and RestController classes the RequestMapping prefix and method paths are joined. GetMapping, PostMapping, PutMapping, PatchMapping, DeleteMapping and RequestMapping are recognised; RequestMapping without a method is written as ANY. Routes go to `architecture.after.endpoints`. A route alone is no evidence of a calling service.
- **Kafka** · KafkaTemplate.send calls and KafkaListener topics are matched through a string or a constant string in the same class. On the listener's first non-Header parameter, field, JavaBean getter, record accessor and constant-key get reads are searched. When the field is removed, the listener location and the read line are kept apart.

Limits include topics loaded from property files, SpEL, dynamic targets, custom wrappers, inheritance and full type resolution. Topic matching assumes the same event name means the same message in the same environment. Real delivery and whether the services run are not verified.

### Four-language check

Go payments → Python invoice → Go ledger → Java notifications → TypeScript reporting. The first consumer reads the currency field; the next three services are in potential impact. The Java GET /notifications/status route is in `NotificationController.java`. The sample graph expects 8 links, 6 noncompliant and 25/100 compliance.

<a id="c-sharp"></a>
## C# and ASP.NET Core

`python tools/project.py csharp` installs the Tree-sitter packages pinned in `requirements-csharp.txt` into `.ci-bin/csharp`. Python 3.10+ with compatible ready-made pip packages is needed. The C# scan does not compile sources, run MSBuild or restore project packages. Without the parser C# tests are skipped; an analysis that asks for C# sources fails with an error.

```powershell
python archguard.py examples/published.json examples/proposed.json --go-root examples/producers --python-root examples/trilingual/python --java-root examples/four-language/java --csharp-root examples/five-language/csharp --consumers examples/five-language/ts --architecture examples/architecture.json --catalog examples/services.json --json-out lab-local/five-language.json
```

The sample has deliberate violations, so exit code 1 is expected. `--csharp-root` can also be used alone; the first subfolder of the root is the service name. In PR mode give a path relative to the repository root. Only `.cs`, `.csproj` and the root's `archguard-topics.json` of the commit are read. The Bitbucket variable is `ARCHGUARD_CSHARP_ROOT`, the automation setting `csharpRoot`.

### Resolution rules

- **ASP.NET Core** · MVC Route, HttpGet, HttpPost, HttpPut, HttpDelete, HttpPatch, HttpHead and HttpOptions attributes, and Minimal API MapGroup with constant MapGet, MapPost and similar routes. Routes alone are not service dependencies.
- **HttpClient** · Common async calls with a constant absolute URI, and SendAsync with HttpRequestMessage. Only host and non-standard port are kept. Dynamic addresses and relative paths that need BaseAddress stay unresolved references. .NET Aspire `AddProject<Projects.X>("name")` and `https+http://name` addresses are resolved with `--config-root`.
- **MassTransit** · IConsumer and ConsumeContext types and Publish calls are followed. Source lines are recorded for direct Message field reads and simple local renames. To match across languages, bind the full type name to the event id as in the [sample topic file](../../examples/five-language/csharp/archguard-topics.json). Overlapping candidates are not matched. Without an explicit mapping a local type id prefixed `masstransit:` is used; it does not prove the real broker address.
- **RabbitMQ** · Sync and async BasicPublish, BasicConsume and QueueBind on IModel and IChannel. The default exchange matches by queue name; other exchanges are matched by exchange and exact routing key together. Wildcard bindings, virtual hosts, dynamic broker settings and raw message bodies are out of scope.
- **Integration events (eShop pattern)** · `new XIntegrationEvent(...)` publishes, `AddSubscription<XIntegrationEvent, …>` subscribes (with `--config-root`).
- **Namespaces and projects** · Policy modules come first, then a full namespace defined in a single service. A namespace owned by several services needs a catalog mapping. ProjectReference paths are resolved inside the scanned root; MSBuild conditions and variables are not evaluated. Namespace and project marks count as separate evidence.

This is a syntax analysis, so custom wrappers, all type inference and run-time routing are not guaranteed. The sample files exist for parsing tests and need no running .NET service or message broker.

### Expected sample result

Go payments → Python invoice → Go ledger → Java notifications → C# billing. After billing the event splits: TypeScript reporting listens to ReportReady, C# refunds to the refunds.check queue. Impacts after the first field read are potential. Seven services, 13 links, 10 noncompliant and 23.08/100 compliance are expected.

<a id="rust"></a>
## Rust, Cargo and Kafka

`python tools/project.py rust` installs the optional parsers. Use one folder per service under the root; for `rust/audit/src/lib.rs` the service is `audit`.

```powershell
python archguard.py examples/published.json examples/proposed.json --producers examples/producers --python-root examples/trilingual/python --java-root examples/four-language/java --csharp-root examples/five-language/csharp --rust-root examples/six-language/rust --consumers examples/six-language/ts --architecture examples/architecture.json --catalog examples/services.json --json-out lab-local/six-language.json
```

The sample removes the required currency field; exit code 1 is expected. The possible path from payments to reporting is `payments → invoice → ledger → notifications → billing → audit → reporting`; it does not prove every message is delivered at run time. 12 of the 16 dependencies break at least one rule.

In PR mode give `--rust-root` relative to the repository root; `.rs` and `Cargo.toml` of both revisions are analysed. The Bitbucket variable is `ARCHGUARD_RUST_ROOT`, the automation setting `rustRoot`.

- **Cargo** · Local `path` dependencies under `[dependencies]` and `workspace = true` dependencies inherited from the parent workspace, linked only to manifests seen in the scanned root. External packages, conditional targets, build and dev dependencies are out of scope. `use` paths are also matched to `modules` in the policy.
- **HTTP** · Axum Router routes, Actix Web method attributes and App routes. For reqwest calls the server name and, if needed, port of a constant URL are kept. Dynamic addresses are marked unresolved.
- **Kafka** · Constant topic arrays given to `subscribe` on an rdkafka consumer, and FutureRecord and BaseRecord written directly into `send` or `send_result` on a producer. After a subscription to a single topic, line evidence is produced for `recv`, `payload`, `serde_json::from_slice` and direct field reads in the same scope. Fields of several topics are not assigned to one topic automatically.
- **Limits** · No Cargo run, no macro expansion, no conditional compilation. Dynamic topic names, custom wrappers and cross-function data flow can be missed. Hidden folders, symbolic links and `target` are skipped.

<a id="api"></a>
## API contracts and consumer impact

Install the parsers once with `python tools/project.py api`. For a local comparison run this in the repository root:

```powershell
python archguard.py --api-base examples/api/published --api-root examples/api/proposed --architecture examples/architecture.json --catalog examples/services.json --json-out api-report.json
```

The sample has three incompatibilities, so the exit code is 1. For inventory and architecture checks only, drop `--api-base`. A passing check exits with 0, an input or analysis error with 2.

| Change | Provider | Affected client |
|---|---|---|
| Protobuf Payment.currency removed | payments | invoice |
| GraphQL Invoice.total removed | billing | reporting |
| region query parameter became required for GET /entries/{id} | ledger | notifications |

For **PR analysis** use `python archguard.py pr --base main --head HEAD --api-root api --architecture examples/architecture.json`. PR mode compares the common ancestor with the source commit and does not read uncommitted changes. The Bitbucket variable is `ARCHGUARD_API_ROOT`, the local automation setting `apiRoot`. Keep the API root apart from the `--contracts` folder with event schemas.

### File layout

Every direct subfolder of the API root is a service. Put provider definitions and client files in their service folders. The [published sample](../../examples/api/published/) and the [proposed change](../../examples/api/proposed/) use the same layout.

- **Protobuf and gRPC** · `.proto` import paths are relative to the API root. Protoc only produces descriptors in a temporary folder. RPC signatures, stream kinds and the field names, numbers, types and enum values of the messages used are compared. In Python clients, direct method calls on Stub objects from a `*_pb2_grpc` module assigned to a local variable are matched. A field change makes the clients of that RPC review candidates; it is not proven that each client reads the field.
- **GraphQL** · The schema is built from the service's `.graphql`, `.gql` and `.graphqls` definitions. Field names, aliases and nested selections in queries are bound to the schema. A query with several possible owners is not linked. Schema comparison uses graphql-core rules. For type-level changes the consumer cannot always be determined.
- **OpenAPI** · 3.x paths in files such as `openapi.yaml`, `openapi.yml`, `openapi.json` and `*.openapi.yaml`. Removed methods, new required request inputs, field types and changes to successful responses are checked. Local JSON Pointer references are supported; external documents are not downloaded.
- **REST matching** · For requests and httpx calls in Python files under the API root, the constant URL, the policy's `hosts` mapping, the HTTP method and the path template are used. An exact path wins over a parameterised route. Java, C# and Rust routes found in the other language roots join the matching. Real parameter values from request addresses are not written to the report.

### Reading the results

The dashboard shows current dependencies. A call to a removed operation can look unresolved in the current graph, while impact analysis matches the call still present in the proposed version with the old definition and shows it in the finding. If the client call is removed too, that client is not counted as directly affected.

This check is static. Addresses built at run time, custom SDKs, all GraphQL fragment and federation scenarios, OpenAPI schema composition and every Protobuf wire-compatibility rule are out of scope. No code is generated and no running service is queried.

<a id="workspace"></a>
## Several local Git repositories

Start with `python tools/project.py demo --workspace`. The sample creates three independent temporary Git histories. The payment contract changes in the `checkout` repository. In `accounting`, invoice is affected directly and ledger in the second step; reporting in `analytics` is in the third step. Four links cross repository boundaries in this sample; the link count can differ from the number of unique service pairs.

### Local configuration

Copy the [sample manifest](../../examples/workspace.json) to the parent folder of your repositories. Each repository's `path` is resolved relative to the manifest. Give the report and the configuration different file names. Adapt this command from the project root:

```powershell
python archguard.py workspace ../workspace.json --architecture examples/architecture.json --catalog examples/services.json --json-out workspace-report.json
python dashboard.py workspace-report.json --architecture examples/architecture.json --catalog examples/services.json --out workspace.html
```

- **Revisions** · Each entry has a unique `id`, a local Git root `path` and `roots`. Without `head`, HEAD is used. Without `base`, the repository stays at the same revision on both sides. For a changed repository give the target branch or commit as `base`. Comparison starts at the common ancestor of each repository. Use full commit ids for repeatable results. Uncommitted changes are not read.
- **Roots** · `go`, `typescript`, `python`, `java`, `csharp`, `rust`, `api` and `contracts` are supported, each a single folder relative to the repository root, written with /. The folder must exist in at least one revision. Keep event schemas apart from the API folder. Parser requirements are the same as in single-repository mode.
- **Services** · The first subfolder of a source root is the service name. In the sample `"services": {"viewer": "reporting"}` maps the local name viewer to reporting in the catalog. Give unique names when the same service name exists in several repositories; clashes are never merged automatically. Layers, hosts, modules and the ownership catalog use the shared service names. No team is guessed for services outside the catalog.
- **Evidence** · `workspace.repositories` holds the resolved commit ids, `workspace.services` the services' local names, repositories and teams. File paths start with the repository id. Steps after the direct impact are the shortest possible paths through events, module dependencies and HTTP or API calls. A static relation does not prove a run-time failure.
- **Cache** · Language scans are stored in `.ci-bin/workspace-cache`. The key includes the analysis code, Python version, repository id, source path, Git tree object, event and reviewed fields. A broken cache entry is scanned again. `--cache-dir` sets a custom folder; `--no-cache` keeps results in memory for the run only. `hits` counts results read from disk, `misses` rescans, `reused` results used again in the same run. API definitions, contracts and cross-repository links are evaluated on every run. The cache holds local source evidence, so keep it in a trusted folder.

Exit code 0 means no new violation or contract break, 1 means findings, 2 a configuration or analysis error. The command reads local repositories; it does not clone or update remote repositories and sends nothing to Jira.

<a id="digital-twin"></a>
## Architecture digital twin

The `twin.versions` field of a multi-repository report holds the start and target states. Each state has a pinned commit id per repository, the service and ownership list, directed links, health indicators and the impact ranking. `twin.transitions` gives the differences between neighbouring versions, `twin.overall` the total difference between start and target.

For the four-version sample run `python tools/project.py demo --twin`. For your own repositories prepare the [workspace configuration](#workspace) first, then update the [intermediate version list](../../examples/timeline.json) with your branches, tags or commit ids.

```powershell
python archguard.py workspace ../workspace.json --timeline ../timeline.json --architecture examples/architecture.json --catalog examples/services.json --json-out twin-report.json
python dashboard.py twin-report.json --architecture examples/architecture.json --catalog examples/services.json --out twin.html
```

### Choosing versions

`--timeline` is optional. Each row needs a unique `label` and a `refs` object that binds repository ids to Git references. The first point is the common ancestor for each repository. Repositories not named in a row stay at the previous commit. The last point is built automatically from the target commits in the configuration. Intermediate points that go backwards, are not in the target's history, or are identical to the previous state or the target are refused. Give `base` in the manifest for every repository that must move within the range.

Order follows the file. Each step stands for a group of Git revisions; intervals need not be equal. All points are evaluated again with the same policy and catalog; past ownership changes are not modelled. The PR result rests on violations and contract breaks between start and target; violations fixed in intermediate versions show up in the trend.

### Reading the results

| Version | Compliance | Noncompliant links | Services in a cycle |
|---|---:|---:|---:|
| Start | 100 | 0 | 0 |
| Reporting call | 40 | 3 | 3 |
| Billing integration | 33.33 | 4 | 3 |
| Target | 80 | 1 | 0 |

- **Compliance** is the share of rule-abiding links among all resolved links. Without links no score is computed. Each service counts once in the cycle counter. Ownership is the share of services with a known team.
- **Critical service ranking** uses the number of unique services reachable from the provider towards its consumers; ties are broken by the number of critical consumers and of direct consumers. Several paths to the same service count as one impact.
- **Scenario** works on the selected version's graph. Removing a service removes its incoming and outgoing links. Removing a single target cuts every call to the same provider with the same kind and target, for example one REST method and route, or one event topic. Impact paths show the shortest possible dependency chains. Higher compliance in the remaining graph does not mean an outage is safe.
- **Scope** is static code and definition analysis. Run-time traffic, request rates, redundancy and real outage probability are not measured. The simulation changes no Git history, JSON report or service.

<a id="remediation"></a>
## Approved Python patch

`remediate` reads a local Python service tree; the first subfolder is the service name. In the sample `invoice/totals.py` takes the `Money` class through `reporting.models`. Since reporting also depends on billing, this forms a cycle. The tool verifies that the intermediate module re-exports `Money` unchanged from `contracts.money`. The suggestion changes the source module in billing and keeps the `Amount` alias.

### Preview

```powershell
python archguard.py remediate --python-root examples/remediation --architecture examples/architecture.json --out lab-local/remediation
```

The output folder must be outside the source root. The sample has a violation, so the expected exit code is 1; without violations 0, on input or verification errors 2. The original report is `remediation.json`; each candidate's diff is a separate `.patch` file. Paths are relative to the Python service root. Reports and patches can contain local code lines.

1. The AST scan looks at absolute `from ... import ...` statements in a single file. The names must reach the same source module through a single plain intermediate module. Wildcard imports, ambiguous re-exports, changes across several files and other link kinds are not applied automatically.
2. The engine copies the sources to a temporary folder, refuses any AST difference other than the expected module change, runs `git apply --check`, applies the patch to the copy and compares the resulting bytes with the expected file.
3. The architecture engine scans the changed tree again. Source evidence must not change outside the targeted link, the new target must be a different service the policy allows, no new violation may appear and the compliance score must rise. Each candidate is evaluated separately against the original state.
4. In the dashboard's **Fixes** section review the diff and the before/after compliance. In the sample two of three links are noncompliant; with the suggestion all three comply. Two of the three resolved rule violations are different directions of the same cycle.

### Applying

If you approve the source change, run the preview command again with the same parameters and add `--approve` with the 64-character code. The code binds the resolved source root, the scanned Python files, the policy content and the patch text. The engine rebuilds the patch and refuses to apply if the patch in the output is missing or changed. Sources and policy are checked again before writing. Only the approved file is changed, atomically. Then produce a new preview. Nothing is committed or pushed.

A review decision in the dashboard does not grant permission to write files. The code is a change id; it does not verify the user. The automatic checks do not run the Python sources, so behavioural equivalence is not guaranteed for dynamic imports, package start-up code and side effects. Run the application's own tests before integrating. For the sample, `python -m unittest test_remediation` tests invoice totals before and after in a temporary copy.

<a id="batch-migration"></a>
## Batch move in six languages

This mode tries module changes defined by the team as a single package. The [sample plan](../../examples/migration/plan.json) and [sources](../../examples/migration/src/) need the basic setup, JDK 17+ and `python tools/project.py migrate`. The parsers live under `.ci-bin/migrate`.

```powershell
python archguard.py migrate --root examples/migration/src --plan examples/migration/plan.json --architecture examples/architecture.json --out lab-local/migration
```

The preview returns 1 because of the existing violations. The verified package is `migration.json` with the `.patch` file in the same folder. Files under the source root do not change. A plan that cannot be verified stops with 2; do not use an earlier report as the new result then. A successful apply or rollback exits with 0.

### Plan and scope

`roots` points to a folder under the source root for each language; the next folder is the service name. Each row in `moves` has `language`, `consumer`, `from` and `to`. Both full module names must be bound to separate providers in the policy's `modules` section. Every row must match and move the reported violating import to an allowed provider. A single invalid mapping stops the whole package.

| Language | Supported example | Limit |
|---|---|---|
| TypeScript | `import type { Money as Amount } from "@pilot/reporting-money"` | Constant module name and an imported binding required |
| Go | `import amount "pilot.local/reporting/money"` | The last path element is kept. Dot and blank imports are skipped |
| Python | `from reporting.models import Money as Amount` | Top-level absolute import. Wildcard and relative paths are skipped |
| Java | `import pilot.reporting.Money;` | The class name is kept. Static imports are skipped |
| C# | `using Pilot.Reporting.Money;` | Plain namespace. Aliased or static usings are skipped |
| Rust | `use reporting::money::Money as Amount;` | Single path. Grouped and public re-exports are skipped |

The patch changes only the target in parsed import nodes; comments, similar names in strings and local aliases are kept. Git applies the patch to a temporary copy first. A second architecture scan compares link evidence with the plan. A new violation, an unrelated evidence change or a compliance score that does not rise blocks the apply. In the sample seven of eight links are noncompliant; after the patch all eight comply. Since one link can break several rules, 13 rule violations are resolved.

**Risk assessment** starts at medium for a single-file, single-language change that does not touch a cycle. Several files, several languages or a cycle change raise it to high. This classification is not a statistical confidence. Static verification does not prove the target package is installed, compiles or behaves the same. In a real application make sure the target dependencies are ready and run the relevant build and application tests.

### Approval and rollback

1. Review the report and the whole patch. To apply, add `--approve` and the 64-character code from the preview to the same command. The engine recomputes the plan and stops if the source tree, plan, policy or reviewed patch changed. The code is a change id.
2. The engine saves the original bytes of the files to change in `<code>.archguard-backup.json` in the output folder. Base64 is not encryption; backup, report and patch can contain source code, so keep them in a private folder.
3. Each file is replaced atomically on its own. On a write error the engine tries to restore already-written files in reverse order. After a power loss or a killed process the package is not guaranteed to complete as one transaction.
4. To undo a successful apply, use `--rollback` with the same code instead of `--approve`. Backup, plan, policy and scanned files must match the expected state; later edits stop the operation. Rollback is limited to local files; Git history is not changed.
