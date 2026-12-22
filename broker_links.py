"""Message broker links through well-known client libraries, with topic names that are not literals
(Tur 6b, "dinamik konular"; more brokers in Tur 6d).

The language scanners see events only through the SDKs declared in events_config.py (Go, Python,
TypeScript) or a few frameworks (Java, C#, Rust), and only when the topic is a literal or a constant of
the same file. In real services the topic is often a constant in another file, an environment variable
set in a Kubernetes manifest or a Compose file, or a Spring property. This module, run by config_links
(--config-root), reads the calls of common broker clients in every language and resolves such names.

Clients (a file must import the library for its patterns to count):
* Kafka: confluent-kafka (Python, Go, .NET), kafka-python, aiokafka, kafkajs, sarama, segmentio/kafka-go,
  the Java client and Spring Kafka;
* RabbitMQ: pika, aio-pika, amqplib, amqp091-go / streadway/amqp, RabbitMQ.Client, Spring AMQP;
* Tur 6d: AWS SQS, SNS and Kinesis (boto3, AWS SDK for JavaScript v2/v3, Go v1/v2, Java v1/v2, .NET, Rust,
  Spring Cloud AWS), Google Cloud Pub/Sub, NATS (core and JetStream), Azure Event Hubs and Azure Service Bus.

Identities: sqs:QUEUE, sns:TOPIC, kinesis:STREAM, pubsub:TOPIC (a subscriber reads pubsub-subscription:NAME
until code or Terraform binds it to a topic), nats:SUBJECT (a wildcard subscription "a.*" / "a.>" subscribes
every published subject it matches), eventhubs:HUB, servicebus:QUEUE_OR_TOPIC. Queue URLs and ARNs are reduced
to the name. An SNS topic reaches an SQS queue when code (sns.subscribe with Protocol sqs) or Terraform
(aws_sns_topic_subscription) subscribes the queue; a Pub/Sub subscription reaches its topic through
create_subscription, topic(...).subscription(...) or Terraform (google_pubsub_subscription).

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
    "sqs": re.compile(r"""(?:client|resource)\(\s*['"]sqs['"]|@aws-sdk/client-sqs|['"]aws-sdk['"]|"""
                      r"""aws-sdk-go(?:-v2)?/service/sqs|services\.sqs|amazonaws\.services\.sqs|Amazon\.SQS|"""
                      r"""aws_sdk_sqs|SqsTemplate|@SqsListener"""),
    "sns": re.compile(r"""(?:client|resource)\(\s*['"]sns['"]|@aws-sdk/client-sns|['"]aws-sdk['"]|"""
                      r"""aws-sdk-go(?:-v2)?/service/sns|services\.sns|amazonaws\.services\.sns|"""
                      r"""Amazon\.SimpleNotificationService|aws_sdk_sns|SnsTemplate"""),
    "kinesis": re.compile(r"""client\(\s*['"]kinesis['"]|@aws-sdk/client-kinesis|['"]aws-sdk['"]|"""
                          r"""aws-sdk-go(?:-v2)?/service/kinesis|services\.kinesis|amazonaws\.services\.kinesis|"""
                          r"""Amazon\.Kinesis|aws_sdk_kinesis|software\.amazon\.kinesis"""),
    "pubsub": re.compile(r"""google\.cloud\s+import\s+pubsub|google\.cloud\.pubsub|@google-cloud/pubsub|"""
                         r"""cloud\.google\.com/go/pubsub|com\.google\.cloud\.pubsub|Google\.Cloud\.PubSub|"""
                         r"""google_cloud_pubsub"""),
    "nats": re.compile(r"""nats-io/nats\.go|^\s*(?:import|from)\s+nats\b|['"]nats['"]|['"]@nats-io/|"""
                       r"""\bio\.nats\b|\bNATS\.(?:Client|Net)\b|\basync_nats\b""", re.M),
    "eventhubs": re.compile(r"""azure\.eventhub|@azure/event-hubs|Azure\.Messaging\.EventHubs|"""
                            r"""messaging\.eventhubs|azeventhubs"""),
    "servicebus": re.compile(r"""azure\.servicebus|@azure/service-bus|Azure\.Messaging\.ServiceBus|"""
                             r"""messaging\.servicebus|azservicebus"""),
}
PREFIX = {"sqs": "sqs:", "sns": "sns:", "kinesis": "kinesis:", "pubsub": "pubsub:", "nats": "nats:",
          "eventhubs": "eventhubs:", "servicebus": "servicebus:"}
BUILDER = r"(?:\s*\.\s*\w+\s*\((?:[^()]|\([^()]*\))*\))*?\s*\.\s*"  # Java builder chain up to the setter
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
    # --- AWS SQS
    ("publish", "sqs", r"\.send_messages?(?:_batch)?\s*\(", dict(kw="QueueUrl", receiver=True)),
    ("publish", "sqs", r"\bnew\s+SendMessage(?:Batch)?Command\s*\(", dict(pos=0, prop="QueueUrl", object=True)),
    ("publish", "sqs", r"\.sendMessage(?:Batch)?\s*\(", dict(pos=0, prop="QueueUrl")),
    ("publish", "sqs", r"\bSendMessage(?:Batch)?Request\.builder\(\)" + BUILDER + r"queueUrl\s*\(", dict(pos=0)),
    ("publish", "sqs", r"\bnew\s+SendMessage(?:Batch)?Request\s*(?:\(\s*\))?\s*\{", dict(prop="QueueUrl", initializer=True)),
    ("publish", "sqs", r"\.SendMessage(?:Batch)?Async\s*\(", dict(pos=0, plain=True)),
    ("publish", "sqs", r"\b\w*[sS]qsTemplate\.send\s*\(", dict(pos=0, plain=True)),
    ("subscribe", "sqs", r"\.receive_message\s*\(", dict(kw="QueueUrl")),
    ("subscribe", "sqs", r"\.receive_messages\s*\(", dict(receiver=True)),
    ("subscribe", "sqs", r"\bnew\s+ReceiveMessageCommand\s*\(", dict(pos=0, prop="QueueUrl", object=True)),
    ("subscribe", "sqs", r"\.receiveMessage\s*\(", dict(pos=0, prop="QueueUrl")),
    ("subscribe", "sqs", r"\bReceiveMessageRequest\.builder\(\)" + BUILDER + r"queueUrl\s*\(", dict(pos=0)),
    ("subscribe", "sqs", r"\bnew\s+ReceiveMessageRequest\s*(?:\(\s*\))?\s*\{", dict(prop="QueueUrl", initializer=True)),
    ("subscribe", "sqs", r"\.ReceiveMessageAsync\s*\(", dict(pos=0, plain=True)),
    ("subscribe", "sqs", r"@SqsListener\s*\(", dict(pos=0, kw="value", alt="queueNames")),
    # --- AWS SNS
    ("publish", "sns", r"\.publish\s*\(", dict(kw="TopicArn", prop="TopicArn")),
    ("publish", "sns", r"\bnew\s+PublishCommand\s*\(", dict(pos=0, prop="TopicArn", object=True)),
    ("publish", "sns", r"\bPublishRequest\.builder\(\)" + BUILDER + r"topicArn\s*\(", dict(pos=0)),
    ("publish", "sns", r"\bnew\s+PublishRequest\s*(?:\(\s*\))?\s*\{", dict(prop="TopicArn", initializer=True)),
    ("publish", "sns", r"\.PublishAsync\s*\(", dict(pos=0, plain=True, quoted_or_named=True)),
    ("publish", "sns", r"\b\w*[sS]nsTemplate\s*\.\s*(?:convertAndSend|sendNotification|send)\s*\(", dict(pos=0, plain=True)),
    ("bind", "sns", r"\.subscribe\s*\(", dict(sns_bind=True)),
    # --- AWS Kinesis
    ("publish", "kinesis", r"\.put_records?\s*\(", dict(kw="StreamName")),
    ("publish", "kinesis", r"\bnew\s+PutRecords?Command\s*\(", dict(pos=0, prop="StreamName", object=True)),
    ("publish", "kinesis", r"\.putRecords?\s*\(", dict(pos=0, prop="StreamName", object=True)),
    ("publish", "kinesis", r"\bPutRecords?Request\.builder\(\)" + BUILDER + r"streamName\s*\(", dict(pos=0)),
    ("publish", "kinesis", r"\bnew\s+PutRecords?Request\s*(?:\(\s*\))?\s*\{", dict(prop="StreamName", initializer=True)),
    ("subscribe", "kinesis", r"\.get_shard_iterator\s*\(", dict(kw="StreamName")),
    ("subscribe", "kinesis", r"\bnew\s+GetShardIteratorCommand\s*\(", dict(pos=0, prop="StreamName", object=True)),
    ("subscribe", "kinesis", r"\.getShardIterator\s*\(", dict(pos=0, prop="StreamName", object=True)),
    ("subscribe", "kinesis", r"\bGetShardIteratorRequest\.builder\(\)" + BUILDER + r"streamName\s*\(", dict(pos=0)),
    ("subscribe", "kinesis", r"\bnew\s+GetShardIteratorRequest\s*(?:\(\s*\))?\s*\{", dict(prop="StreamName", initializer=True)),
    ("subscribe", "kinesis", r"\bnew\s+ConfigsBuilder\s*\(", dict(pos=0, plain=True)),
    # --- Google Cloud Pub/Sub
    ("publish", "pubsub", r"\b(?:publisher|publisher_client|client)\.publish\s*\(", dict(pos=0, kw="topic")),
    ("publish", "pubsub", r"\.topic\s*\(", dict(pos=0, follow=r"^\s*\.\s*(?:publish|publishMessage|publishJSON)\b")),
    ("publish", "pubsub", r"\.Topic\s*\(", dict(pos=0, within=r"\.Publish\s*\(")),
    ("publish", "pubsub", r"\bPublisher\.newBuilder\s*\(", dict(pos=0)),
    ("publish", "pubsub", r"\bPublisherClient\.(?:Create|CreateAsync)\s*\(", dict(pos=0)),
    ("subscribe", "pubsub", r"\b(?:subscriber|subscriber_client|client)\.subscribe\s*\(", dict(pos=0, kw="subscription", subscription=True)),
    ("subscribe", "pubsub", r"\.subscription\s*\(", dict(pos=0, subscription=True, within=r"['\"]message['\"]")),
    ("subscribe", "pubsub", r"\.Subscription\s*\(", dict(pos=0, subscription=True, within=r"\.Receive\s*\(")),
    ("subscribe", "pubsub", r"\bSubscriber\.newBuilder\s*\(", dict(pos=0, subscription=True)),
    ("subscribe", "pubsub", r"\bSubscriberClient\.(?:Create|CreateAsync)\s*\(", dict(pos=0, subscription=True)),
    ("bind", "pubsub", r"\.create_subscription\s*\(", dict(pubsub_bind=True)),
    ("bind", "pubsub", r"\.topic\s*\(", dict(pubsub_chain=True)),
    # --- NATS (core and JetStream)
    ("publish", "nats", r"\.(?:Publish|PublishMsg|PublishAsync|publish|Request|request)\s*\(", dict(pos=0, plain=True)),
    ("subscribe", "nats", r"\.(?:Subscribe|QueueSubscribe|SubscribeAsync|SubscribeSync|ChanSubscribe|"
                          r"QueueSubscribeSync|subscribe)\s*\(", dict(pos=0, plain=True)),
    # --- Azure Event Hubs
    ("publish", "eventhubs", r"\bEventHubProducerClient(?:\.from_connection_string)?\s*\(", dict(kw="eventhub_name", pos=1, new_only=True)),
    ("subscribe", "eventhubs", r"\bEventHubConsumerClient(?:\.from_connection_string)?\s*\(", dict(kw="eventhub_name", pos=2, new_only=True)),
    ("subscribe", "eventhubs", r"\bnew\s+EventProcessorClient\s*\(", dict(pos=3)),
    ("publish", "eventhubs", r"\.eventHubName\s*\(", dict(pos=0, ahead=r"buildProducer|buildAsyncProducer")),
    ("subscribe", "eventhubs", r"\.eventHubName\s*\(", dict(pos=0, ahead=r"buildConsumer|buildAsyncConsumer|buildEventProcessor|processEvent")),
    # --- Azure Service Bus
    ("publish", "servicebus", r"\.get_(?:queue|topic)_sender\s*\(", dict(kw="queue_name", alt="topic_name")),
    ("subscribe", "servicebus", r"\.get_queue_receiver\s*\(", dict(kw="queue_name")),
    ("subscribe", "servicebus", r"\.get_subscription_receiver\s*\(", dict(kw="topic_name")),
    ("publish", "servicebus", r"\.(?:createSender|CreateSender)\s*\(", dict(pos=0, plain=True)),
    ("subscribe", "servicebus", r"\.(?:createReceiver|CreateReceiver|CreateProcessor|CreateSessionProcessor)\s*\(", dict(pos=0, plain=True)),
    ("publish", "servicebus", r"\.sender\s*\(\s*\)\s*\.\s*(?:queueName|topicName)\s*\(", dict(pos=0)),
    ("subscribe", "servicebus", r"\.(?:receiver|processor|sessionReceiver)\s*\(\s*\)" + BUILDER.replace("*?", "{0,3}?") + r"(?:queueName|topicName)\s*\(", dict(pos=0)),
    ("publish", "servicebus", r"\.NewSender\s*\(", dict(pos=0, plain=True)),
    ("subscribe", "servicebus", r"\.(?:NewReceiverForQueue|NewReceiverForSubscription)\s*\(", dict(pos=0, plain=True)),
]
# Go struct literals: kafka-go Writer / Message / ReaderConfig, sarama ProducerMessage, confluent TopicPartition.
STRUCTS = [
    ("publish", "kafka", re.compile(r"\b(?:ProducerMessage|Message|Writer|WriterConfig|TopicPartition)\s*\{"), ("Topic",)),
    ("subscribe", "kafka", re.compile(r"\bReaderConfig\s*\{"), ("Topic", "GroupTopics")),
    # AWS SDK for Go: &sqs.SendMessageInput{QueueUrl: aws.String(url)}
    ("publish", "sqs", re.compile(r"\bSendMessage(?:Batch)?Input\s*\{"), ("QueueUrl",)),
    ("subscribe", "sqs", re.compile(r"\bReceiveMessageInput\s*\{"), ("QueueUrl",)),
    ("publish", "sns", re.compile(r"\bPublish(?:Batch)?Input\s*\{"), ("TopicArn",)),
    ("publish", "kinesis", re.compile(r"\bPutRecords?Input\s*\{"), ("StreamName",)),
    ("subscribe", "kinesis", re.compile(r"\bGetShardIteratorInput\s*\{"), ("StreamName",)),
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
# Tur 6d: names built once and used later: Pub/Sub paths, SQS queue URL lookups, queue objects.
ALIAS = [
    re.compile(r"""\b(\w+)\s*(?::\s*[\w.<>]+\s*)?:?=\s*((?:[\w.]+\.)?(?:topic_path|subscription_path)\s*\([^()\n]*\))"""),
    re.compile(r"""\b(\w+)\s*(?::\s*[\w.<>]+\s*)?:?=\s*((?:\w+\.)*(?:TopicName|ProjectTopicName|SubscriptionName|"""
               r"""ProjectSubscriptionName)\.(?:of|Of|FromProjectTopic|FromProjectSubscription|Format)\s*\([^()\n]*\))"""),
    re.compile(r"""\b(\w+)\s*=\s*(?:await\s+)?[\w.]+\.get_queue_(?:url|by_name)\(\s*QueueName\s*=\s*([^,()\n]+?)\s*\)"""),
    re.compile(r"""\{\s*(QueueUrl)\s*\}\s*=\s*await\s+[\w.]+\.send\(\s*new\s+GetQueueUrlCommand\(\s*\{\s*QueueName\s*:\s*([^,}\n]+?)\s*[,}]"""),
    re.compile(r"""\b(\w+)\s*,\s*\w+\s*:?=\s*[\w.]+\.GetQueueUrl\([^&\n]*&\w+\.GetQueueUrlInput\s*\{\s*QueueName:\s*([^,}\n]+?)\s*[,}]"""),
]
WRAPPER = re.compile(r"^(?:aws\.String|aws\.ToString|String|str|ptr\.String|Some|to_string)\s*\((.*)\)$", re.S)
PATH_CALL = re.compile(r"^(?:[\w.]+\.)?(?:topic_path|subscription_path|of|Of|FromProjectTopic|FromProjectSubscription|Format)\s*\(")
TERRAFORM = re.compile(r'^\s*resource\s+"(\w+)"\s+"([\w-]+)"\s*\{', re.M)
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
    if m:
        return m.group(1).strip()
    shorthand = re.search(rf"[{{,]\s*({name})\s*(?=[,}}])", obj)  # {{ QueueUrl, ... }}
    return shorthand.group(1) if shorthand else None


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
        self.aliases = {}  # variable -> the token it was built from (a Pub/Sub path, an SQS queue URL lookup)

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
        self.routes = {}  # subscribed identity -> identities it also receives (SNS -> SQS, Pub/Sub subscription)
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
        for pattern in ALIAS:
            for m in pattern.finditer(text):
                known.aliases.setdefault(m.group(1), m.group(2))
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
        wrapped = WRAPPER.match(token)
        if wrapped:
            return self.value(service, wrapped.group(1), site, depth + 1)
        if PATH_CALL.match(token):
            args, _ = arguments(token, token.index("(") + 1)
            return self.value(service, args[-1], site, depth + 1) if args else (None, "dynamic-topic")
        known = self.services[service]
        head = re.split(r"\.", token.lstrip("*&"))[0]
        if head in known.aliases and (head == token.lstrip("*&") or re.search(r"\.(?:QueueUrl|QueueURL)$", token)):
            return self.value(service, known.aliases[head], site, depth + 1)
        chained = self.property_chain(service, token)
        if chained is not None:
            return chained, "spring-property"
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

    def property_chain(self, service, token):
        """Spring @ConfigurationProperties read through getters: props.getSns().getDestination() (Java) or
        props.sns.destination (Kotlin) is the property whose key ends with "sns.destination" (relaxed binding:
        topicArn = topic-arn), when exactly one key of the service ends so."""
        token = token.strip()
        parts = re.findall(r"\.\s*get([A-Z]\w*)\s*\(\s*\)", token)
        if not parts and re.fullmatch(r"[a-z]\w*(?:\.[a-z]\w*){2,}", token):
            parts = token.split(".")[1:]
        if len(parts) < 2:
            return None

        def norm(text):
            return re.sub(r"[-_]", "", text).lower()
        wanted = [norm(part) for part in parts]
        keys = [k for k in self.services[service].properties
                if [norm(x) for x in k.split(".")][-len(wanted):] == wanted]
        if len(keys) != 1:
            return None
        value = str(self.services[service].properties[keys[0]])
        nested = PLACEHOLDER.match(value)
        if nested:
            found, _ = self.placeholder(service, nested, {})
            return found
        return value or None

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

    def emit(self, role, service, site, token, how=None, prefix=""):
        topic, how = self.value(service, token, site) if how is None else (token, how)
        if topic is not None and prefix:
            topic = named(prefix, topic)
            if topic is None:
                how = "dynamic-topic"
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
            for role, library, pattern, names in STRUCTS:
                if library not in libraries:
                    continue
                for m in pattern.finditer(text):
                    fields, _ = arguments(text, m.end())  # the struct's fields, nested braces kept whole
                    for field in fields:
                        pair = re.match(r"^(\w+)\s*:\s*(.+)$", field, re.S)
                        if pair and pair.group(1) in names:
                            for token in items(pair.group(2).lstrip("&* ")):
                                self.emit(role, service, site_of(m.start()), token, prefix=PREFIX.get(library, ""))
            if "sns" in libraries and re.search(r"\b(?:SnsTemplate|SnsClient|SnsAsyncClient|AmazonSNS\w*)\b", text):
                # Spring: the topic ARN injected with @Value("${...}") into a class that holds an SNS client.
                for m in re.finditer(r'@Value\s*\(\s*("\$\{[^"]+\}")\s*\)\s*(?:(?:private|protected|public|final|lateinit|val|var)\s+)*'
                                     r'(?:String\s+)?(\w+)', text):
                    if "topic" in m.group(2).lower():
                        self.emit("publish", service, site_of(m.start()), m.group(1), prefix="sns:")
            if "kafka" in libraries:
                for m in GROUP.finditer(text):
                    args, _ = arguments(text, text.index("(", m.start()) + 1)
                    if len(args) >= 2 and re.match(r"^(\[\]string\s*\{|\[)", args[1]):
                        for token in items(args[1]):
                            self.emit("subscribe", service, site_of(m.start()), token)
            for role, library, call, spec in CALLS:
                if library not in libraries:
                    continue
                for m in re.finditer(call, text):
                    args, end = arguments(text, m.end())
                    if library in PREFIX:
                        self.generic(role, library, spec, args, service, site_of(m.start()), text, m, end)
                        continue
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
        self.bind_and_expand()
        return self.scan

    def bind_and_expand(self):
        """SNS topics reach the SQS queues subscribed to them, Pub/Sub subscriptions their topic, and a NATS
        wildcard subscription every published subject it matches."""
        extra = []
        for entry in self.scan["subscriptions"]:
            for topic in sorted(self.routes.get(entry["topic"], ())):
                extra.append(dict(entry, topic=topic, via="broker-binding"))
        published = {e["topic"] for e in self.scan["publications"] if e["topic"].startswith("nats:")}
        for entry in self.scan["subscriptions"]:
            subject = entry["topic"]
            if subject.startswith("nats:") and ("*" in subject or subject.endswith(">")):
                for topic in sorted(t for t in published if nats_match(subject[5:], t[5:])):
                    extra.append(dict(entry, topic=topic, via="nats-wildcard"))
        self.scan["subscriptions"].extend(extra)

    def generic(self, role, library, spec, args, service, site, text, match, end):
        """SQS, SNS, Kinesis, Pub/Sub, NATS, Event Hubs and Service Bus calls (Tur 6d)."""
        after = text[end + 1:end + 400] if end > match.end() or args else ""
        if spec.get("within") and not re.search(spec["within"], text):
            return
        if spec.get("follow") and not re.match(spec["follow"], after):
            return
        if spec.get("ahead") and not re.search(spec["ahead"], after[:300]):
            return
        if spec.get("sns_bind"):
            values = {k: pick(args, None, k) or prop(args[0] if args else "", k) for k in ("TopicArn", "Protocol", "Endpoint")}
            protocol, _ = self.value(service, values["Protocol"] or "", site)
            if protocol == "sqs" and values["TopicArn"] and values["Endpoint"]:
                topic, _ = self.value(service, values["TopicArn"], site)
                queue, _ = self.value(service, values["Endpoint"], site)
                if topic and queue:
                    self.routes.setdefault(named("sqs:", queue), set()).add(named("sns:", topic))
            return
        if spec.get("pubsub_bind"):
            request = pick(args, None, "request")
            if request and request.startswith("{"):
                sub = re.search(r"""["']name["']\s*:\s*([^,}]+)""", request)
                top = re.search(r"""["']topic["']\s*:\s*([^,}]+)""", request)
                sub, top = (sub.group(1).strip() if sub else None), (top.group(1).strip() if top else None)
            else:
                sub, top = pick(args, 0, "name"), pick(args, 1, "topic")
            self.pubsub_route(service, site, sub, top)
            return
        if spec.get("pubsub_chain"):
            chained = re.match(r"^\s*\.\s*subscription\s*\(", after)
            if chained and args:
                inner, _ = arguments(after, chained.end())
                if inner:
                    self.pubsub_route(service, site, inner[0], args[0])
            return
        token = None
        if spec.get("initializer"):
            for field in args:
                pair = re.match(rf"^{re.escape(spec['prop'])}\s*=\s*(.+)$", field, re.S)
                if pair:
                    token = pair.group(1).strip()
        else:
            if spec.get("kw"):
                token = pick(args, None, spec["kw"])
            if token is None and spec.get("alt"):
                token = pick(args, None, spec["alt"])
            if token is None and spec.get("pos") is not None:
                token = pick(args, spec["pos"], None)
            if token is not None and spec.get("prop"):
                if token.startswith("{"):
                    token = prop(token, spec["prop"])
                elif spec.get("object"):
                    token = None if re.match(r"^[A-Za-z_$][\w$]*$", token) and not spec.get("kw") else token
            if token is None and spec.get("receiver"):
                receiver = re.search(r"(\w+)\s*\.\s*$", text[max(0, match.start() - 60):match.start() + 1])
                known = self.services[service].aliases
                if receiver and receiver.group(1) in known:
                    token = known[receiver.group(1)]
        if token is None or token.startswith(("{", "[", "(", "new ")) or token in ("", "nil", "null", "None"):
            return
        if spec.get("plain") and not (STRING.match(token) or re.match(r"^[\w.$:]+(?:\(\s*\)(?:\.[\w$]+\(\s*\))*)?$", token)):
            return  # a lambda or an expression: not a broker name
        prefix = "pubsub-subscription:" if spec.get("subscription") else PREFIX[library]
        self.emit(role, service, site, token, prefix=prefix)

    def pubsub_route(self, service, site, subscription, topic):
        if not subscription or not topic:
            return
        sub, _ = self.value(service, subscription, site)
        top, _ = self.value(service, topic, site)
        if sub and top:
            self.routes.setdefault(named("pubsub-subscription:", sub), set()).add(named("pubsub:", top))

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


def named(prefix, name):
    """The identity of a broker name: queue URLs and ARNs reduced to the name, Pub/Sub paths to the last part."""
    name = str(name).strip()
    if not name or "${" in name or "{" in name:
        return None
    if prefix in ("sqs:", "sns:", "kinesis:"):
        if "://" in name:
            name = name.rstrip("/").rsplit("/", 1)[-1]
        elif name.startswith("arn:"):
            name = name.rsplit(":", 1)[-1]
            if prefix == "kinesis:" and name.startswith("stream/"):
                name = name[len("stream/"):]
    if prefix.startswith("pubsub") and "/" in name:
        name = name.rsplit("/", 1)[-1]
    return prefix + name if not name.startswith(prefix) else name


def nats_match(pattern, subject):
    """NATS subject matching: * is one token, > is one or more trailing tokens."""
    want, have = pattern.split("."), subject.split(".")
    for i, token in enumerate(want):
        if token == ">":
            return len(have) > i
        if i >= len(have) or (token != "*" and token != have[i]):
            return False
    return len(want) == len(have)


def terraform(texts):
    """SNS → SQS subscriptions and Pub/Sub subscription → topic from Terraform files (static reading only)."""
    names, blocks = {}, []
    for path, text in texts:
        for m in TERRAFORM.finditer(text):
            body, _ = arguments(text, m.end())
            attrs = {}
            for line in "\n".join(body).splitlines():
                pair = re.match(r"^\s*(\w+)\s*=\s*(.+?)\s*$", line)
                if pair:
                    attrs.setdefault(pair.group(1), pair.group(2))
            literal = STRING.match(attrs.get("name", ""))
            names[(m.group(1), m.group(2))] = literal.group(2) if literal else m.group(2)
            blocks.append((m.group(1), attrs))

    def resolve(token, kinds):
        token = (token or "").strip()
        literal = STRING.match(token)
        if literal:
            return literal.group(2)
        ref = re.match(r"^(\w+)\.([\w-]+)\.(?:arn|id|name|url)$", token)
        if ref and ref.group(1) in kinds:
            return names.get((ref.group(1), ref.group(2)))
        return None
    routes = {}
    for kind, attrs in blocks:
        if kind == "aws_sns_topic_subscription" and STRING.match(attrs.get("protocol", "")) and \
                STRING.match(attrs["protocol"]).group(2) == "sqs":
            topic = resolve(attrs.get("topic_arn"), {"aws_sns_topic"})
            queue = resolve(attrs.get("endpoint"), {"aws_sqs_queue"})
            if topic and queue:
                routes.setdefault(named("sqs:", queue), set()).add(named("sns:", topic))
        elif kind == "google_pubsub_subscription":
            topic = resolve(attrs.get("topic"), {"google_pubsub_topic"})
            literal = STRING.match(attrs.get("name", ""))
            if topic and literal:
                routes.setdefault(named("pubsub-subscription:", literal.group(2)), set()).add(named("pubsub:", topic))
    return routes


IAC_HINT = re.compile(r"AWS::(?:SNS|SQS)::|aws_sns|aws_sqs|google_pubsub|sns\s+subscribe|pubsub\s+subscriptions\s+create|"
                      r"aws-cdk|aws_cdk|@pulumi/|pulumi_aws|pulumi_gcp|SqsSubscription")


def infrastructure_files(folders, walk, read):
    """(path, text) of the files under the configuration roots that may declare broker wiring: Terraform,
    CloudFormation/SAM/Serverless templates, shell scripts and Dockerfiles with aws/awslocal/gcloud commands,
    CDK and Pulumi programs."""
    found = []
    for folder in folders:
        for path in walk(folder):
            name = path.name.lower()
            if path.suffix in (".tf", ".yml", ".yaml", ".json", ".template", ".sh", ".bash", ".ts", ".js", ".py") \
                    or name == "dockerfile" or name.endswith(".dockerfile") or name == "makefile":
                try:
                    if path.stat().st_size > 2_000_000:
                        continue
                except OSError:
                    continue
                text = read(path)
                if path.suffix == ".tf" or IAC_HINT.search(text):
                    found.append((path, text))
    return found


def cloudformation(texts):
    """SNS → SQS subscriptions in CloudFormation, SAM and Serverless templates (YAML with !Ref / !GetAtt tags,
    or JSON)."""
    routes = {}
    for path, text in texts:
        if path.suffix not in (".yml", ".yaml", ".json", ".template") or "AWS::" not in text:
            continue
        document = cfn_load(text, path.suffix)
        if not isinstance(document, dict):
            continue
        resources = document.get("Resources") or (document.get("resources") or {}).get("Resources") or {}
        if not isinstance(resources, dict):
            continue
        names = {}
        for logical, resource in resources.items():
            if not isinstance(resource, dict):
                continue
            props = resource.get("Properties") or {}
            kind = resource.get("Type")
            if kind == "AWS::SNS::Topic":
                names[logical] = ("sns:", props.get("TopicName") if isinstance(props.get("TopicName"), str) else logical)
            elif kind == "AWS::SQS::Queue":
                names[logical] = ("sqs:", props.get("QueueName") if isinstance(props.get("QueueName"), str) else logical)

        def resolve(value, prefix):
            if isinstance(value, str):
                if value.startswith("arn:") or "://" in value:
                    return named(prefix, value)
                entry = names.get(value.split(".")[0])
                return named(prefix, entry[1]) if entry and entry[0] == prefix else None
            if isinstance(value, dict):
                for key in ("Ref", "Fn::GetAtt", "!Ref", "!GetAtt"):
                    if key in value:
                        target = value[key]
                        target = target[0] if isinstance(target, list) else str(target).split(".")[0]
                        entry = names.get(target)
                        return named(prefix, entry[1]) if entry and entry[0] == prefix else None
            return None

        def subscribe(topic, protocol, endpoint):
            if str(protocol).lower() == "sqs":
                t, q = resolve(topic, "sns:"), resolve(endpoint, "sqs:")
                if t and q:
                    routes.setdefault(q, set()).add(t)
        for logical, resource in resources.items():
            if not isinstance(resource, dict):
                continue
            props = resource.get("Properties") or {}
            if resource.get("Type") == "AWS::SNS::Subscription":
                subscribe(props.get("TopicArn"), props.get("Protocol"), props.get("Endpoint"))
            elif resource.get("Type") == "AWS::SNS::Topic":
                for item in props.get("Subscription") or []:
                    if isinstance(item, dict):
                        subscribe(logical, item.get("Protocol"), item.get("Endpoint"))
    return routes


def cfn_load(text, suffix):
    if suffix == ".json":
        try:
            return json.loads(text)
        except ValueError:
            return None
    yaml = __import__("config_links").yaml_module()
    if yaml is None:
        return None

    class Loader(yaml.SafeLoader):
        pass

    def tagged(loader, suffix_tag, node):
        if isinstance(node, yaml.ScalarNode):
            value = loader.construct_scalar(node)
        elif isinstance(node, yaml.SequenceNode):
            value = loader.construct_sequence(node, deep=True)
        else:
            value = loader.construct_mapping(node, deep=True)
        name = "Fn::GetAtt" if suffix_tag == "GetAtt" else ("Ref" if suffix_tag == "Ref" else "Fn::" + suffix_tag)
        return {name: value}
    Loader.add_multi_constructor("!", tagged)
    try:
        return yaml.load(text, Loader=Loader)
    except Exception:  # noqa: BLE001 - not a template
        return None


CLI = re.compile(r"\b(?:aws|awslocal)\b[^\n]*?\bsns\s+subscribe\b([^\n]*)")
GCLOUD = re.compile(r"\bgcloud\b[^\n]*?\bpubsub\s+subscriptions\s+create\s+(\S+)([^\n]*)")


def command_line(texts):
    """aws / awslocal "sns subscribe --protocol sqs" and "gcloud pubsub subscriptions create --topic" commands in
    shell scripts, Dockerfiles, Makefiles and Compose commands (LocalStack and emulator setups)."""
    routes = {}
    for path, text in texts:
        joined = re.sub(r"\\\s*\n\s*", " ", text)  # backslash continuations
        for m in CLI.finditer(joined):
            options = dict(re.findall(r"--([\w-]+)[ =]+(\"[^\"]*\"|'[^']*'|\S+)", m.group(1)))
            options = {k: v.strip("\"'") for k, v in options.items()}
            if options.get("protocol") == "sqs" and options.get("topic-arn") and options.get("notification-endpoint"):
                topic, queue = named("sns:", options["topic-arn"]), named("sqs:", options["notification-endpoint"])
                if topic and queue:
                    routes.setdefault(queue, set()).add(topic)
        for m in GCLOUD.finditer(joined):
            topic = re.search(r"--topic[ =]+(\S+)", m.group(2))
            sub = named("pubsub-subscription:", m.group(1).strip("\"'"))
            if topic and sub:
                routes.setdefault(sub, set()).add(named("pubsub:", topic.group(1).strip("\"'")))
    return routes


CDK_NEW = re.compile(r"""\b(\w+)\s*(?::\s*[\w.]+\s*)?=\s*(?:new\s+)?(?:\w+\.)*(Topic|Queue)\s*\(\s*(?:this|self|scope)\s*,\s*"""
                     r"""(["'])([^"']+)\3([^;\n]*)""")
CDK_SUB = re.compile(r"""\b(\w+)\.(?:addSubscription|add_subscription)\s*\(\s*(?:new\s+)?(?:\w+\.)*SqsSubscription\s*\(\s*(\w+)""")
PULUMI_NEW = re.compile(r"""\b(\w+)\s*(?::\s*[\w.]+\s*)?=\s*(?:new\s+)?(?:aws\.)?(sns\.Topic|sqs\.Queue|pubsub\.Topic)\s*\(\s*(["'])([^"']+)\3([^;\n]*)""")
PULUMI_SUB = re.compile(r"""(?:new\s+)?(?:aws\.)?(sns\.TopicSubscription|pubsub\.Subscription)\s*\(\s*(["'])([^"']+)\2""")


def programs(texts):
    """AWS CDK (topic.addSubscription(new SqsSubscription(queue))) and Pulumi (aws.sns.TopicSubscription,
    gcp.pubsub.Subscription) programs in TypeScript, JavaScript and Python."""
    routes = {}
    for path, text in texts:
        if path.suffix not in (".ts", ".js", ".py"):
            continue
        names = {}
        for m in CDK_NEW.finditer(text):
            given = re.search(r"""(?:topicName|queueName|topic_name|queue_name)\s*[:=]\s*["']([^"']+)""", m.group(5))
            names[m.group(1)] = ("sns:" if m.group(2) == "Topic" else "sqs:", given.group(1) if given else m.group(4))
        for m in PULUMI_NEW.finditer(text):
            given = re.search(r"""\bname\s*[:=]\s*["']([^"']+)""", m.group(5))
            kind = {"sns.Topic": "sns:", "sqs.Queue": "sqs:", "pubsub.Topic": "pubsub:"}[m.group(2)]
            names[m.group(1)] = (kind, given.group(1) if given else m.group(4))
        for m in CDK_SUB.finditer(text):
            topic, queue = names.get(m.group(1)), names.get(m.group(2))
            if topic and queue and topic[0] == "sns:" and queue[0] == "sqs:":
                routes.setdefault(named("sqs:", queue[1]), set()).add(named("sns:", topic[1]))
        for m in PULUMI_SUB.finditer(text):
            args, _ = arguments(text, text.index("(", m.start()) + 1)
            body = " ".join(args)
            ref = lambda key: re.search(rf"""\b{key}\s*[:=]\s*(\w+)\.(?:arn|name|id)""", body)  # noqa: E731
            if m.group(1) == "sns.TopicSubscription" and re.search(r"""protocol\s*[:=]\s*["']sqs""", body):
                topic, queue = ref("topic"), ref("endpoint")
                if topic and queue and topic.group(1) in names and queue.group(1) in names:
                    routes.setdefault(named("sqs:", names[queue.group(1)][1]), set()).add(named("sns:", names[topic.group(1)][1]))
            elif m.group(1) == "pubsub.Subscription":
                topic = ref("topic")
                given = re.search(r"""\bname\s*[:=]\s*["']([^"']+)""", body)
                if topic and topic.group(1) in names:
                    routes.setdefault(named("pubsub-subscription:", given.group(1) if given else m.group(3)),
                                      set()).add(named("pubsub:", names[topic.group(1)][1]))
    return routes


def analyze(index, files, env_value, infrastructure=()):
    """files: (service, path, text) for every code and configuration file of the services; infrastructure:
    (path, text) of the files under the configuration roots that may wire brokers (infrastructure_files)."""
    brokers = Brokers(index, files, env_value)
    infrastructure = list(infrastructure)
    for found in (terraform([(p, t) for p, t in infrastructure if p.suffix == ".tf"]), cloudformation(infrastructure),
                  command_line(infrastructure), programs(infrastructure)):
        for key, topics in found.items():
            brokers.routes.setdefault(key, set()).update(topics)
    return brokers.run()
