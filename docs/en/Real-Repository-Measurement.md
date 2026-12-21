# Real repository measurement · Tur 1 (21 December 2026)

Turkish original: [docs/Gercek-Depo-Olcumu.md](../Gercek-Depo-Olcumu.md)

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
- **PR and workspace modes do not use this yet.** `--config-root` works in file mode for now (known limitation Y2).
