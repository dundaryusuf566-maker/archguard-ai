"""Kafka and RabbitMQ links through well-known client libraries, with topic names that are not literals
(Tur 6b, "dinamik konular").

The language scanners see events only through the SDKs declared in events_config.py (Go, Python,
TypeScript) or a few frameworks (Java, C#, Rust), and only when the topic is a literal or a constant of
the same file. In real services the topic is often a constant in another file, an environment variable
set in a Kubernetes manifest or a Compose file, or a Spring property. This module, run by config_links
(--config-root), reads the calls of common broker clients in every language and resolves such names.

Clients (a file must import the library for its patterns to count):
* Kafka: confluent-kafka (Python, Go, .NET), kafka-python, aiokafka, kafkajs, sarama, segmentio/kafka-go,
  the Java client and Spring Kafka;
* RabbitMQ: pika, aio-pika, amqplib, amqp091-go / streadway/amqp, RabbitMQ.Client, Spring AMQP.

Topic names, in this order: a string literal; a constant bound once to a literal anywhere in the same
service (Python, Go, TypeScript/JavaScript, Java, C#, Rust); an environment variable read (os.getenv,
process.env, os.Getenv, System.getenv, Environment.GetEnvironmentVariable, env::var), also through such a
constant, resolved through the deployment configuration and then the default written in code; a Spring
placeholder "${a.b:default}" resolved through the service's application*.yml / .properties.

RabbitMQ topics use the C# scanner's identity, rabbitmq:["exchange","routing key"]: a publish to exchange
E with key K is that pair; consuming queue Q subscribes to ["", Q] and to every [E, K] the same service
binds Q to. Kafka topics are the bare topic name, as in the Java scanner. A name that cannot be resolved
is reported as an unresolved event ("dynamic-topic"), never guessed.
"""
import json
import re
from collections import defaultdict
from pathlib import Path

LIBRARIES = {
    "kafka": re.compile(r"""confluent[_-]kafka|\bkafka-python\b|^\s*(?:from|import)\s+(?:kafka|aiokafka)\b|"""
                        r"""['"]kafkajs['"]|IBM/sarama|Shopify/sarama|segmentio/kafka-go|org\.apache\.kafka|"""
                        r"""Confluent\.Kafka|springframework\.kafka|\brdkafka\b""", re.M),
    "rabbit": re.compile(r"""^\s*(?:from|import)\s+(?:pika|aio_pika)\b|['"]amqplib(?:/[\w-]+)?['"]|"""
                         r"""rabbitmq/amqp091-go|streadway/amqp|RabbitMQ\.Client|springframework\.amqp|\blapin\b""",
                         re.M),
}
# role, library, call (up to its opening parenthesis), argument spec: positional index / keyword / property
CALLS = [
    ("publish", "kafka", r"\.(?:produce|Produce|ProduceAsync|send|send_and_wait|sendDefault)\s*(?:<[^<>()]*>)?\s*\(",
     dict(pos=0, kw="topic", prop="topic")),
    ("publish", "kafka", r"\bnew\s+ProducerRecord\s*(?:<[^<>()]*>)?\s*\(", dict(pos=0)),
    ("subscribe", "kafka", r"\.(?:subscribe|Subscribe|SubscribeTopics)\s*\(", dict(pos=0, kw="topics", prop="topics")),
    ("subscribe", "kafka", r"\b(?:KafkaConsumer|AIOKafkaConsumer)\s*\(", dict(pos=0)),
    ("subscribe", "kafka", r"\.ConsumePartition\s*\(", dict(pos=0)),
    ("subscribe", "kafka", r"@KafkaListener\s*\(", dict(kw="topics")),
    ("publish", "rabbit", r"\.basic_publish\s*\(", dict(exchange=(0, "exchange"), key=(1, "routing_key"))),
    ("publish", "rabbit", r"\.(?:BasicPublish|BasicPublishAsync)\s*\(", dict(exchange=(0, "exchange"), key=(1, "routingKey"))),
    ("publish", "rabbit", r"\.Publish\s*\(", dict(exchange=(0, None), key=(1, None))),
    ("publish", "rabbit", r"\.PublishWithContext\s*\(", dict(exchange=(1, None), key=(2, None))),
    ("publish", "rabbit", r"\.publish\s*\(", dict(exchange=(0, None), key=(1, None))),
    ("publish", "rabbit", r"\.sendToQueue\s*\(", dict(queue=(0, None))),
    ("publish", "rabbit", r"\.convertAndSend\s*\(", dict(spring=True)),
    ("consume", "rabbit", r"\.(?:basic_consume|BasicConsume|BasicConsumeAsync|Consume|consume)\s*\(", dict(queue=(0, "queue"))),
    ("consume", "rabbit", r"@RabbitListener\s*\(", dict(queues="queues")),
    ("bind", "rabbit", r"\.queue_bind\s*\(", dict(queue=(0, "queue"), exchange=(1, "exchange"), key=(2, "routing_key"))),
    ("bind", "rabbit", r"\.QueueBind\s*\(", dict(go_or_cs=True)),
    ("bind", "rabbit", r"\.bindQueue\s*\(", dict(queue=(0, None), exchange=(1, None), key=(2, None))),
]
# Go struct literals: kafka-go Writer / Message / ReaderConfig, sarama ProducerMessage, confluent TopicPartition.
STRUCTS = [
    ("publish", re.compile(r"\b(?:ProducerMessage|Message|Writer|WriterConfig|TopicPartition)\s*\{"), ("Topic",)),
    ("subscribe", re.compile(r"\bReaderConfig\s*\{"), ("Topic", "GroupTopics")),
]
# A sarama consumer group takes the topics as its second argument: group.Consume(ctx, []string{...}, handler).
GROUP = re.compile(r"\.Consume\s*\(\s*\w+\s*,")

ENV = [
    re.compile(r"""os\.(?:getenv|environ\.get)\(\s*["']([A-Za-z_][\w]*)["']\s*(?:,\s*(["'][^"']*["']))?\s*\)"""),
    re.compile(r"""os\.environ\[\s*["']([A-Za-z_][\w]*)["']\s*\]"""),
    re.compile(r"""process\.env\.([A-Za-z_]\w*)(?:\s*(?:\|\||\?\?)\s*(["'`][^"'`]*["'`]))?"""),
    re.compile(r"""process\.env\[\s*["']([A-Za-z_]\w*)["']\s*\](?:\s*(?:\|\||\?\?)\s*(["'`][^"'`]*["'`]))?"""),
    re.compile(r"""os\.(?:Getenv|LookupEnv)\(\s*"([A-Za-z_]\w*)"\s*\)"""),
    re.compile(r"""System\.getenv\(\s*"([A-Za-z_]\w*)"\s*\)"""),
    re.compile(r"""Environment\.GetEnvironmentVariable\(\s*"([A-Za-z_]\w*)"\s*\)(?:\s*\?\?\s*("[^"]*"))?"""),
    re.compile(r"""env::var\(\s*"([A-Za-z_]\w*)"\s*\)"""),
]
STRING = re.compile(r"""^(?:[rbuf]|rb|br)?(["'`])(.*)\1$""", re.S)
PLACEHOLDER = re.compile(r"^\$\{([^}:]+)(?::([^}]*))?\}$")
CONSTANT = [
    re.compile(r"""^\s*([A-Za-z_]\w*)\s*(?::\s*[\w.\[\]]+\s*)?=\s*(?:[rbu]?)(["'])([^"'\\\n]*)\2\s*(?:#.*)?$""", re.M),
    re.compile(r"""^\s*(?:export\s+)?(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*(?::\s*string\s*)?=\s*(["'`])([^"'`\\\n$]*)\2""", re.M),
    re.compile(r"""^\s*(?:const\s+|var\s+)?([A-Za-z_]\w*)\s+(?:string\s*)?=\s*"([^"\\\n]*)"(?=\s*$|\s*//)""", re.M),
    re.compile(r"""\b(?:static\s+final|final\s+static)\s+String\s+([A-Za-z_]\w*)\s*=\s*"([^"\\\n]*)"\s*;"""),
    re.compile(r"""\b(?:const\s+string|static\s+readonly\s+string)\s+([A-Za-z_]\w*)\s*=\s*"([^"\\\n]*)"\s*;"""),
    re.compile(r"""\b(?:pub\s+)?(?:const|static)\s+([A-Z_][A-Z0-9_]*)\s*:\s*&(?:'static\s+)?str\s*=\s*"([^"\\\n]*)"\s*;"""),
]
ENV_CONSTANT = re.compile(r"""^\s*(?:(?:export\s+)?(?:const|let|var)\s+|(?:static\s+final\s+)?String\s+|var\s+)?"""
                          r"""([A-Za-z_$][\w$]*)\s*(?::\s*\w+\s*)?:?=\s*(.+?)\s*;?\s*$""", re.M)
# A queue declared into a variable and used by name later: Go q, err := ch.QueueDeclare("orders", ...) then q.Name;
# pika result = ch.queue_declare(queue="orders") then result.method.queue; amqplib q = await ch.assertQueue("orders").
QUEUE_VAR = [
    re.compile(r"""\b(\w+)\s*,\s*\w+\s*:?=\s*[\w.]+\.QueueDeclare\(\s*([^,()]+?)\s*,"""),
    re.compile(r"""\b(\w+)\s*=\s*(?:await\s+)?[\w.]+\.queue_declare\(\s*(?:queue\s*=\s*)?([^,()]+?)\s*[,)]"""),
    re.compile(r"""\b(\w+)\s*=\s*(?:await\s+)?[\w.]+\.assertQueue\(\s*([^,()]+?)\s*[,)]"""),
    re.compile(r"""\b(?:var|let|const)\s+(\w+)\s*=\s*(?:await\s+)?[\w.]+\.(?:QueueDeclare|QueueDeclareAsync)\(\s*(?:queue:\s*)?([^,()]+?)\s*[,)]"""),
]
QUEUE_NAME = re.compile(r"^(\w+)\.(?:Name|QueueName|queue|method\.queue)$")
AMBIGUOUS = object()


def arguments(text, start):
    """The top-level comma-separated arguments of the call whose '(' is just before start, and the end."""
    depth, quote, args, current, i = 0, None, [], "", start
    while i < len(text):
        c = text[i]
        if quote:
            current += c
            if c == "\\":
                current += text[i + 1:i + 2]
                i += 1
            elif c == quote:
                quote = None
        elif c in "\"'`":
            quote = c
            current += c
        elif c in "([{":
            depth += 1
            current += c
        elif c in ")]}":
            if depth == 0:
                args.append(current.strip())
                return [a for a in args if a], i
            depth -= 1
            current += c
        elif c == "," and depth == 0:
            args.append(current.strip())
            current = ""
        else:
            current += c
        i += 1
        if i - start > 4000:
            break
    return [], start


def pick(args, position, keyword):
    """A positional argument or a keyword argument (Python name=, C# name:, Java/annotation name =)."""
    if keyword:
        for a in args:
            m = re.match(rf"^{re.escape(keyword)}\s*[=:]\s*(.+)$", a, re.S)
            if m and not a.startswith(("'", '"')):
                return m.group(1).strip()
    positional = [a for a in args if not re.match(r"^[A-Za-z_]\w*\s*=(?!=)", a)]
    if position is not None and position < len(positional):
        return positional[position]
    return None


def prop(obj, name):
    """A property of an object literal argument ({ topic: X } in kafkajs)."""
    if not (obj and obj.startswith("{")):
        return None
    m = re.search(rf"\b{name}\s*:\s*((?:\[[^\]]*\])|[^,}}]+)", obj)
    return m.group(1).strip() if m else None


def items(token):
    """The elements of a list token ([a, b], []string{a}, List.of(a), Arrays.asList(a), new[] { a }), or the token."""
    token = token.strip()
    m = re.match(r"^(?:\[\]string\s*\{|\[|List\.of\(|Arrays\.asList\(|Collections\.singletonList\(|"
                 r"new\s*(?:string)?\s*\[\]\s*\{|\{)(.*)[\]\})]$", token, re.S)
    if not m:
        return [token]
    return [part.strip() for part in re.split(r",(?![^()]*\))", m.group(1)) if part.strip()] or [""]


class Service:
    """The names one service defines: string constants, constants read from the environment, Spring properties."""

    def __init__(self):
        self.constants = {}
        self.env_constants = {}
        self.properties = {}
        self.queues = {}  # variable -> the token of the queue name it was declared with

    def constant(self, name, value):
        previous = self.constants.get(name)
        self.constants[name] = value if previous in (None, value) else AMBIGUOUS


def flatten(prefix, value, out):
    if isinstance(value, dict):
        for k, v in value.items():
            flatten(f"{prefix}.{k}" if prefix else str(k), v, out)
    elif not isinstance(value, list):
        out[prefix] = value


class Brokers:
    def __init__(self, index, files, env_value):
        self.index, self.env_value = index, env_value
        self.services = defaultdict(Service)
        self.scan = {key: [] for key in ("publications", "subscriptions", "unresolved")}
        self.bindings = defaultdict(lambda: defaultdict(set))  # service -> queue -> topics
        self.consumers = []  # (site, queue)
        self.files = files
        for service, path, text in files:
            self.learn(service, path, text)

    def learn(self, service, path, text):
        known = self.services[service]
        name = path.name.lower()
        if name.startswith(("application", "bootstrap")) and path.suffix in (".yml", ".yaml", ".properties"):
            if path.suffix == ".properties":
                for line in text.splitlines():
                    m = re.match(r"^\s*([\w.\-\[\]]+)\s*[=:]\s*(.*?)\s*$", line)
                    if m and not line.lstrip().startswith(("#", "!")):
                        known.properties.setdefault(m[1], m[2])
            else:
                yaml = __import__("config_links").yaml_module()
                try:
                    for document in (yaml.safe_load_all(text) if yaml else []):
                        flat = {}
                        flatten("", document, flat)
                        for k, v in flat.items():
                            known.properties.setdefault(k, "" if v is None else str(v))
                except Exception:  # noqa: BLE001 - templated YAML
                    pass
            return
        if path.suffix not in __import__("config_links").CODE:
            return
        for pattern in CONSTANT:
            for m in pattern.finditer(text):
                known.constant(m.group(1), m.groups()[-1])
        for pattern in QUEUE_VAR:
            for m in pattern.finditer(text):
                known.queues.setdefault(m.group(1), m.group(2))
        for m in ENV_CONSTANT.finditer(text):
            env = self.env_read(m.group(2))
            if env:
                known.env_constants.setdefault(m.group(1), env)

    @staticmethod
    def env_read(token):
        for pattern in ENV:
            m = pattern.search(token)
            if m and m.start() < 3:
                default = m.group(2) if m.lastindex and m.lastindex >= 2 else None
                return m.group(1), (STRING.match(default).group(2) if default and STRING.match(default) else None)
        return None

    def value(self, service, token, site, depth=0):
        """(name, how) for a topic token, or (None, reason)."""
        token = token.strip()
        if not token or depth > 4:
            return None, "dynamic-topic"
        m = STRING.match(token)
        if m:
            text = m.group(2)
            if m.group(1) == "`" and "${" in text:
                return None, "dynamic-topic"
            placeholder = PLACEHOLDER.match(text)
            if placeholder:
                return self.placeholder(service, placeholder, site)
            return text, "literal"
        env = self.env_read(token)
        if env:
            return self.environment(service, env, site)
        queue = QUEUE_NAME.match(token)
        if queue and queue.group(1) in self.services[service].queues:
            return self.value(service, self.services[service].queues[queue.group(1)], site, depth + 1)
        name = re.split(r"\.|::", token)[-1].strip()
        if not re.match(r"^[A-Za-z_$][\w$]*$", name):
            return None, "dynamic-topic"
        known = self.services[service]
        if name in known.env_constants:
            return self.environment(service, known.env_constants[name], site)
        constant = known.constants.get(name)
        if constant is AMBIGUOUS:
            return None, "ambiguous-constant"
        if constant is not None:
            placeholder = PLACEHOLDER.match(constant)
            if placeholder:
                return self.placeholder(service, placeholder, site)
            return constant, "constant"
        return None, "dynamic-topic"

    def environment(self, service, env, site):
        variable, default = env
        found = self.env_value(service, variable)
        if found:
            return str(found[0]).strip("\"'"), "configuration"
        if default is not None:
            return default, "default"
        return None, "config-value-missing"

    def placeholder(self, service, match, site):
        key, default = match.group(1).strip(), match.group(2)
        properties = self.services[service].properties
        if key in properties:
            value = str(properties[key])
            nested = PLACEHOLDER.match(value)
            if nested:
                return self.placeholder(service, nested, site)
            return value, "spring-property"
        variable = re.sub(r"[.\-]", "_", key).upper()
        found = self.env_value(service, key) or self.env_value(service, variable)
        if found:
            return str(found[0]).strip("\"'"), "configuration"
        if default is not None:
            return default, "default"
        return None, "config-value-missing"

    def emit(self, role, service, site, token, how=None):
        topic, how = self.value(service, token, site) if how is None else (token, how)
        if topic is None:
            self.scan["unresolved"].append(dict(site, kind="event", role=role, target=token[:80], reason=how))
            return None
        entry = dict(site, topic=topic, via="broker-client", resolvedBy=how)
        self.scan["publications" if role == "publish" else "subscriptions"].append(entry)
        return topic

    def rabbit_pair(self, service, site, exchange, key):
        e, how_e = self.value(service, exchange, site) if exchange is not None else ("", "literal")
        k, how_k = self.value(service, key, site) if key is not None else (None, "dynamic-topic")
        if e is None or k is None:
            return None, (how_e if e is None else how_k)
        return rabbit(e, k), how_k if how_k != "literal" else how_e

    def run(self):
        for service, path, text in self.files:
            if path.suffix not in __import__("config_links").CODE:
                continue
            libraries = {name for name, pattern in LIBRARIES.items() if pattern.search(text)}
            if not libraries:
                continue
            starts = [0] + [i + 1 for i, c in enumerate(text) if c == "\n"]

            def line_of(offset):
                lo, hi = 0, len(starts) - 1
                while lo < hi:
                    mid = (lo + hi + 1) // 2
                    if starts[mid] <= offset:
                        lo = mid
                    else:
                        hi = mid - 1
                return lo + 1

            site_of = lambda offset: dict(service=service, file=str(path), line=line_of(offset))  # noqa: E731
            if "kafka" in libraries:
                for role, pattern, names in STRUCTS:
                    for m in pattern.finditer(text):
                        fields, _ = arguments(text, m.end())  # the struct's fields, nested braces kept whole
                        for field in fields:
                            named = re.match(r"^(\w+)\s*:\s*(.+)$", field, re.S)
                            if named and named.group(1) in names:
                                for token in items(named.group(2).lstrip("&* ")):
                                    self.emit(role, service, site_of(m.start()), token)
                for m in GROUP.finditer(text):
                    args, _ = arguments(text, text.index("(", m.start()) + 1)
                    if len(args) >= 2 and re.match(r"^(\[\]string\s*\{|\[)", args[1]):
                        for token in items(args[1]):
                            self.emit("subscribe", service, site_of(m.start()), token)
            for role, library, call, spec in CALLS:
                if library not in libraries:
                    continue
                for m in re.finditer(call, text):
                    args, _ = arguments(text, m.end())
                    if not args:
                        continue
                    self.call(role, library, spec, args, service, site_of(m.start()), path)
        for site, queue_token in self.consumers:
            service = site["service"]
            queue, how = self.value(service, queue_token, site)
            if queue is None:
                self.scan["unresolved"].append(dict(site, kind="event", role="subscribe", target=queue_token[:80],
                                                    reason=how))
                continue
            for topic in sorted({rabbit("", queue)} | self.bindings[service][queue]):
                self.scan["subscriptions"].append(dict(site, topic=topic, via="broker-client", resolvedBy=how))
        return self.scan

    def call(self, role, library, spec, args, service, site, path):
        if library == "kafka":
            token = pick(args, spec.get("pos"), spec.get("kw"))
            if token is None:
                return
            inner = prop(token, spec.get("prop", "topic")) or (prop(token, "topic") if spec.get("prop") else None)
            if token.startswith("{"):
                if inner is None:
                    return  # an object argument without a topic property is not a broker call
                token = inner
            elif token.startswith(("&", "*")):
                token = token[1:]
            for element in items(token):
                self.emit(role, service, site, element)
            return
        if spec.get("spring"):
            exchange, key = (args[0], args[1]) if len(args) >= 3 else (None, args[0])
            topic, how = self.rabbit_pair(service, site, exchange if exchange is not None else '""', key)
        elif role == "publish" and "queue" in spec:
            topic, how = self.rabbit_pair(service, site, '""', pick(args, *spec["queue"]))
        elif role == "publish":
            exchange, key = pick(args, *spec["exchange"]), pick(args, *spec["key"])
            if exchange is None or key is None:
                return
            topic, how = self.rabbit_pair(service, site, exchange, key)
        elif role == "consume":
            if "queues" in spec:
                token = pick(args, None, "queues") or pick(args, 0, None)
                for element in items(token or ""):
                    self.consumers.append((site, element))
                return
            token = pick(args, *spec["queue"])
            if token is not None:
                self.consumers.append((site, token))
            return
        else:  # bind
            if spec.get("go_or_cs"):
                go = path.suffix == ".go"  # Go: QueueBind(queue, key, exchange, ...); C#: QueueBind(queue, exchange, key)
                queue, key, exchange = (pick(args, 0, "queue"), pick(args, 1 if go else 2, "routingKey"),
                                        pick(args, 2 if go else 1, "exchange"))
            else:
                queue, exchange, key = (pick(args, *spec["queue"]), pick(args, *spec["exchange"]), pick(args, *spec["key"]))
            if None in (queue, exchange, key):
                return
            q, _ = self.value(service, queue, site)
            topic, how = self.rabbit_pair(service, site, exchange, key)
            if q is not None and topic is not None:
                self.bindings[service][q].add(topic)
                self.scan["subscriptions"].append(dict(site, topic=topic, via="broker-client", resolvedBy=how))
            return
        if topic is None:
            self.scan["unresolved"].append(dict(site, kind="event", role="publish", target=",".join(args[:2])[:80],
                                                reason=how))
        else:
            self.scan["publications"].append(dict(site, topic=topic, via="broker-client", resolvedBy=how))


def rabbit(exchange, key):
    """The C# scanner's RabbitMQ topic identity (csharp_analysis.rabbit_topic)."""
    return "rabbitmq:" + json.dumps([exchange, key], ensure_ascii=False, separators=(",", ":"))


def analyze(index, files, env_value):
    """files: (service, path, text) for every code and configuration file of the services."""
    return Brokers(index, files, env_value).run()
