# Real repository measurement · Tur 1, Tur 6b, Tur 6d and Tur 6e

Turkish original: [docs/Gercek-Depo-Olcumu.md](../Gercek-Depo-Olcumu.md)

## Tur 6e · Held-out measurement for cloud queues, NATS and Kotlin (22 December 2026)

Six new repositories were chosen; their true links were written from the READMEs and frozen in a separate commit before ArchGuard ever ran on them (`examples/real-repos.json`, role "ayrılmış (Tur 6e …)"). The first run, with no tuning for these repositories:

| Repository | Technology | True links | First run | After fixes |
|---|---|---|---|---|
| spring-cloud-java-event-driven | Java, Spring Cloud AWS, SNS → SQS | 2 | 0 | 2 |
| springboot-aws-localstack-dynamodb-lambda-sns-sqs | Java, Lambda, SNS → SQS, DynamoDB Streams | 2 | 0 | 1 |
| gomicro | Go, NATS, Kong | 3 | 2 | 2 |
| kafka-microservices (3 sub-projects) | Kotlin, Spring Kafka | 3 | 3 | 3 |
| **Total** | | **10** | **5 (50%, precision 100%)** | **8** |

Missed in the first run, and why: in two repositories the SNS → SQS subscription was made in LocalStack shell scripts (`awslocal sns subscribe`), and shell scripts were not read; the SNS publish used an ARN given with `@Value` in a shared library, or a `@ConfigurationProperties` getter chain; the NATS request went through a company wrapper (goserve `micro.RequestNats`) and was registered on the server under a relative name. The fixes were added as general rules (shell commands, CloudFormation/SAM/Serverless, CDK, Pulumi, Spring Cloud AWS patterns); the later figures are no longer held-out. Still missed: the DynamoDB Streams link to the Lambda and the wrapped NATS request.

`archguard init` was measured on these repositories too: on its first try it also chose the shared-library folder (`modules`) as a service root for spring-cloud-java-event-driven; the JVM entry-point rule fixed it. On all 15 repositories `init` roots give the same result as the hand-written ones: 99 of 121 links (81.8%).

## Tur 6d · Roots found by `archguard init` (22 December 2026)

Question: if a user does not write the root folders by hand, does ArchGuard reach the same result? `python tools/real_repo_eval.py --discover` finds the roots and the configuration folder of each repository with `archguard init` and runs the same measurement; the result is `lab-local/real-repos-discover.json`.

| | Hand-written roots | `archguard init` roots |
|---|---|---|
| True links (9 repositories) | 111 | 111 |
| Found | 91 (82.0%) | 91 (82.0%) |

In all nine repositories `init` chose the same root as the hand-written one for every language (for bank-of-anthos it first chose `src/ledger` for Java; the clash of service names with the measurement's naming showed it, the scoring was changed to "meaningful names + services named − generic names" with a preference for the root the other languages share, and measured again). There is no held-out repository in this measurement: the nine repositories were seen while `init` was developed. The new brokers (SQS, Pub/Sub, NATS, Event Hubs, Service Bus) and Kotlin have not been measured on a real repository yet (known limitations K9, K10).

## Tur 6b · Topic names, PR mode and a new held-out measurement (22 December 2026)

### Held-out measurement (first run, no tuning)

Two new repositories were chosen. Their truth lists were written from their documentation and frozen in a separate commit (`5863d3b`) before the tool ever ran on them. Then a single run:

| Repository | Truth links | Found | Rate | Precision |
|---|---:|---:|---:|---:|
| open-telemetry/opentelemetry-demo | 31 | 17 | 54.8% | 81.0% |
| aws-containers/retail-store-sample-app | 5 | 3 | 60.0% | 100% |
| **Total** | **36** | **20** | **55.6%** | **83.3%** |

The raw first result was 19/36. Two corrections were made in the open:
- In opentelemetry-demo the checkout → accounting link had been written against the measurement's direction rule. In an event link the consumer is the subscriber and the provider the publisher, as in the development repositories, so the truth list now says accounting → checkout.
- The exclusion rule written in the text at freezing time (e.g. links of the Kotlin and Ruby services and of load-generator are not counted) was not applied by the measurement; it now is, through the `ignore` field.

Details and reasons are in `examples/real-repos.json` (`firstRun`, `corrections`).

**Missed:**
- 9 links to flagd: a third-party service with no code in the repository, treated as an external dependency. Declared by name in the policy, it counts as a link target.
- 2 links to currency: C++ code did not make a folder a service; fixed after the first run.
- agent → frontend, load-generator → frontend-proxy, react-native-app → frontend-proxy: `.env` values that expand other variables, and the build-time configuration of a mobile app.
- ui → cart and checkout → orders in retail-store: the addresses are in Helm templates and read through Spring's environment-name mapping, and the host name is plural (`carts`).

**4 unexpected links:**
- 3 are Compose `depends_on`, which is often only start-up order.
- 1 (load-generator → agent) is real in code and `.env` but not drawn in the diagram.

With the fixes made after the first run (folders with C++ and other languages count as services), the held-out repositories reach 22/36 (61.1%). That figure is no longer held out.

### Development repositories

Two development repositories were added: ewolff/microservice-kafka (Spring Kafka) and thangchung/go-coffeeshop (Go, RabbitMQ). Across seven development repositories 69 of 75 links are found (92.0%), with no unexpected link.
- The RabbitMQ miss in robot-shop (dispatch → payment) is closed.
- In microservice-kafka, publishes in test code produced 4 false links; test code no longer counts as links.
- The 4 event links of go-coffeeshop are still missed: the topic is given to a company wrapper through functional options (`ExchangeName("...")`) (known limitation K1a).

### What was added

- **Kafka and RabbitMQ clients** (`broker_links.py`, with `--config-root`):
  - Kafka: confluent-kafka (Python, Go, .NET), kafka-python, aiokafka, kafkajs, sarama, kafka-go, the Java client, Spring Kafka.
  - RabbitMQ: pika, aio-pika, amqplib, amqp091-go, RabbitMQ.Client, Spring AMQP.
  - It does not matter where the client object is kept.
  - RabbitMQ exchange and routing key, queue and binding match with the C# scanner's identity, and a queue name declared into a variable (`q.Name`) is followed.
- **Topic name resolution**, in order:
  - a string;
  - a single-valued constant in any file of the same service (Python, Go, TypeScript/JavaScript, Java, C#, Rust);
  - an environment variable: deployment configuration first, then the default in code, reads assigned to a variable included;
  - a Spring placeholder (`application*.yml` / `.properties`).

  An unresolved name is reported as `dynamic-topic`, `config-value-missing` or `ambiguous-constant`.
- **PR mode:** `--config-root` now works with `archguard.py pr`. The source and configuration files of both revisions are copied from Git objects; nothing is checked out or run. A forbidden link opened by a PR that changes only deployment configuration is caught.
- **Workspace mode:** each repository can have a `"config"` root (`"."` for the whole repository). One repository's configuration can link to a service in another.
- **Two-sided evidence:** a violation found through configuration now carries the configuration line next to the code line (`evidence[].config`).
- **Test code is not counted as links:** `src/test`, `tests/`, `*_test.go`, `*.spec.ts`, `test_*.py`, `*Tests.cs` and similar.
- **Languages and services:** code in C++, Elixir, Scala and similar languages also makes a folder a service. Hidden folders (`.yarn`, `.github`) are not scanned. A service named in the policy that has no code in the repository is a link target by its exact name.

## Tur 1 (21 December 2026)

We measured how many of the documented service links ArchGuard finds in five open-source microservice repositories it was not written for. The repositories were only read, never written to. Repeat the measurement with `python tools/real_repo_eval.py`. The repositories, their pinned commits, licences and truth lists are in `examples/real-repos.json`, together with the source of each list.

## Result

| Repository | Languages | True links | Syntax only | With configuration | Precision | Missed |
|---|---|---:|---:|---:|---:|---|
| GoogleCloudPlatform/microservices-demo | Go, C#, Java, Python, Node | 16 | 0 | 15 | 100% | loadgenerator → frontend |
| dotnet/eShop | C# (.NET Aspire, RabbitMQ) | 12 | 0 | 12 | 100% | — |
| spring-petclinic-microservices | Java (Spring Cloud) | 19 | 0 | 19 | 100% | — |
| instana/robot-shop | Node, Java, Python, Go, PHP | 15 | 0 | 14 | 100% | dispatch → payment (RabbitMQ queue) |
| GoogleCloudPlatform/bank-of-anthos | Python, Java | 3 | 0 | 2 | 100% | loadgenerator → frontend |
| **Total** | | **65** | **0%** | **95.4%** | **100%** | 3 |

"Syntax only" is ArchGuard before this round. The lesson is clear: real microservices do not write each other's addresses in code. The address comes from an environment variable, a Kubernetes ConfigMap or a service discovery name. These links used to be invisible; now they are reported with evidence on both sides, the code line and the configuration line.

## What was added

`--config-root FOLDER` (may be given more than once) reads the deployment configuration. Source: `config_links.py`.

- **Address variables:** `*_ADDR`, `*_URL`, `*_URI`, `*_HOST` and `*_ENDPOINT` variables read in code are resolved from these sources, in order:
  - Kubernetes `env`, `configMapKeyRef` and `envFrom`;
  - Docker Compose `environment`;
  - Dockerfile `ENV`;
  - `.env` files;
  - the default written next to the read in code (`getenv("X", "cart")`, `process.env.X || 'cart'`, `${X:-cart}`).
- **Service discovery names:** which service a name belongs to is found from:
  - code folders and the deployable parts inside them (`src/ledger/balancereader`);
  - Kubernetes Service names;
  - Compose service names and build contexts;
  - Spring `spring.application.name`;
  - .NET Aspire `AddProject<Projects.X>("name")`.

  Addresses such as `http://customers-service`, `lb://vets-service` and `https+http://catalog-api` are resolved with these names.
- **Compose `depends_on`** declarations.
- **C# integration events:** `new XIntegrationEvent(...)` publishes the event, `AddSubscription<XIntegrationEvent, …>` subscribes to it.

Nothing that is not found is guessed:
- A variable without a value is reported as "config-value-missing".
- An unreadable value (e.g. `ledgermonolith-service.c.[PROJECT_ID].internal`) is reported as "config-value-unreadable".
- A name that is not a service (Redis, RabbitMQ, an OpenTelemetry collector) is listed as an external dependency, not counted as a service link.

## Honesty notes

- **The measurement is mostly on development data.** The resolver was developed by looking at microservices-demo, eShop, petclinic and robot-shop, so the rates for these four are optimistic.
- **The held-out measurement failed.** bank-of-anthos was run for the first time without tuning and found none of its 3 links (0%). Three causes were found and fixed:
  - ConfigMaps were not read;
  - nested service folders were not recognised;
  - an unreadable configuration value was skipped silently.

  This repository no longer counts as held out. The next measurement needs a new held-out repository run without tuning.
- **The truth lists are only partly independent.**
  - The microservices-demo, petclinic and bank-of-anthos lists come from the architecture description in their READMEs.
  - eShop's HTTP links come from the AppHost declarations; its event links were found by reading the code.
  - The robot-shop list was found by reading the Compose file and the code.
  - 6 discovery-server links were added to the petclinic list after the first measurement, because Compose and the README show the Eureka registration; the correction is written in `examples/real-repos.json`.
- **The misses are real gaps.**
  - The targets of the load generators come from the command line or a shell script.
  - In robot-shop the payment–dispatch link goes through a RabbitMQ queue name. Queue and topic names other than C# integration events are not yet resolved from configuration.
- **Unresolved references did not go down.** HTTP calls with relative paths are still reported as "unresolved reference", for example `GetAsync("api/catalog/items")`, whose base address is registered in another project. They no longer hide the link itself, because the link is found from the registration line.
- **PR and workspace modes did not use this yet.** `--config-root` worked in file mode only. Closed in Tur 6b (above).
