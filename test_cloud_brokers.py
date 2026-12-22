"""Tur 6d: AWS SQS, SNS and Kinesis, Google Pub/Sub, NATS, Azure Event Hubs and Service Bus client calls."""
import tempfile
import textwrap
import unittest
from pathlib import Path

import broker_links
import config_links


def write(base, name, text):
    path = base / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(textwrap.dedent(text).lstrip(), encoding="utf-8")


SOURCES = {
    # --- SQS: boto3 client and resource, JS v3 with a queue URL lookup, Go v2, Java v2 builder, C#, Spring
    "orders/app.py": '''
        import boto3
        sqs = boto3.client("sqs")
        sqs.send_message(QueueUrl="https://sqs.eu-west-1.amazonaws.com/123456789012/orders", MessageBody="x")
        ''',
    "stock/worker.py": '''
        import boto3
        sqs = boto3.resource("sqs")
        queue = sqs.get_queue_by_name(QueueName="orders")
        for message in queue.receive_messages():
            pass
        ''',
    "mailer/index.mjs": '''
        import { SQSClient, GetQueueUrlCommand, ReceiveMessageCommand } from "@aws-sdk/client-sqs";
        const client = new SQSClient({});
        const { QueueUrl } = await client.send(new GetQueueUrlCommand({ QueueName: "emails" }));
        await client.send(new ReceiveMessageCommand({ QueueUrl, MaxNumberOfMessages: 1 }));
        ''',
    "accounts/main.go": '''
        package main
        import (
        	"github.com/aws/aws-sdk-go-v2/aws"
        	"github.com/aws/aws-sdk-go-v2/service/sqs"
        )
        const emailQueue = "https://sqs.eu-west-1.amazonaws.com/123456789012/emails"
        func run(c *sqs.Client) {
        	c.SendMessage(ctx, &sqs.SendMessageInput{QueueUrl: aws.String(emailQueue), MessageBody: aws.String("x")})
        }
        ''',
    "ledger/src/main/java/Ledger.java": '''
        import software.amazon.awssdk.services.sqs.SqsClient;
        class Ledger {
          void run(SqsClient sqs) {
            sqs.receiveMessage(ReceiveMessageRequest.builder().maxNumberOfMessages(5).queueUrl(System.getenv("LEDGER_QUEUE")).build());
          }
        }
        ''',
    "audit/Program.cs": '''
        using Amazon.SQS;
        using Amazon.SQS.Model;
        var request = new SendMessageRequest { QueueUrl = "https://sqs.eu-west-1.amazonaws.com/1/ledger", MessageBody = "x" };
        ''',
    # --- SNS: publish in Python and JS v3; subscription of a queue in code; Terraform for another one
    "billing/app.py": '''
        import boto3
        sns = boto3.client("sns")
        sns.publish(TopicArn="arn:aws:sns:eu-west-1:123456789012:invoices", Message="x")
        sns.subscribe(TopicArn="arn:aws:sns:eu-west-1:123456789012:invoices", Protocol="sqs",
                      Endpoint="arn:aws:sqs:eu-west-1:123456789012:invoice-copies")
        ''',
    "archive/handler.py": '''
        import boto3
        client = boto3.client("sqs")
        client.receive_message(QueueUrl="https://sqs.eu-west-1.amazonaws.com/1/invoice-copies")
        ''',
    "shipping/index.ts": '''
        import { SNSClient, PublishCommand } from "@aws-sdk/client-sns";
        const sns = new SNSClient({});
        await sns.send(new PublishCommand({ TopicArn: process.env.SHIPPED_TOPIC_ARN, Message: "x" }));
        ''',
    "tracking/app.py": '''
        import boto3
        boto3.client("sqs").receive_message(QueueUrl="https://sqs.eu-west-1.amazonaws.com/1/tracking")
        ''',
    # --- Kinesis
    "clicks/app.py": '''
        import boto3
        kinesis = boto3.client("kinesis")
        kinesis.put_record(StreamName="clickstream", Data=b"x", PartitionKey="k")
        ''',
    "analytics/main.go": '''
        package main
        import "github.com/aws/aws-sdk-go-v2/service/kinesis"
        func run(k *kinesis.Client) {
        	k.GetShardIterator(ctx, &kinesis.GetShardIteratorInput{StreamName: aws.String("clickstream")})
        }
        ''',
    # --- Pub/Sub: Python publish via topic_path, JS subscription bound to a topic in code, Go, Terraform
    "catalog/app.py": '''
        from google.cloud import pubsub_v1
        publisher = pubsub_v1.PublisherClient()
        topic = publisher.topic_path("my-project", "products")
        publisher.publish(topic, b"x")
        ''',
    "search/index.js": '''
        const { PubSub } = require("@google-cloud/pubsub");
        const pubsub = new PubSub();
        pubsub.topic("products").subscription("search-products");
        const sub = pubsub.subscription("search-products");
        sub.on("message", m => m.ack());
        ''',
    "recommend/main.go": '''
        package main
        import "cloud.google.com/go/pubsub"
        func run(client *pubsub.Client) {
        	client.Subscription("recommend-products").Receive(ctx, handle)
        }
        ''',
    # --- NATS: Go publish, Python wildcard subscription, JS queue
    "payments/main.go": '''
        package main
        import "github.com/nats-io/nats.go"
        func run(nc *nats.Conn) {
        	nc.Publish("payments.completed", data)
        	nc.Publish("payments.failed", data)
        }
        ''',
    "fraud/app.py": '''
        import nats
        async def main(nc):
            await nc.subscribe("payments.*", cb=handle)
        ''',
    "receipts/index.ts": '''
        import { connect } from "nats";
        const nc = await connect();
        nc.subscribe("payments.completed", { queue: "receipts" });
        ''',
    # --- Event Hubs and Service Bus
    "telemetry/app.py": '''
        from azure.eventhub import EventHubProducerClient
        producer = EventHubProducerClient.from_connection_string(conn, eventhub_name="telemetry")
        ''',
    "dashboard/Program.cs": '''
        using Azure.Messaging.EventHubs;
        var processor = new EventProcessorClient(storage, "$Default", conn, "telemetry");
        ''',
    "booking/app.py": '''
        from azure.servicebus import ServiceBusClient
        with client.get_topic_sender(topic_name="bookings") as sender:
            sender.send_messages(message)
        ''',
    "hotel/Worker.cs": '''
        using Azure.Messaging.ServiceBus;
        var processor = client.CreateProcessor("bookings", "hotel");
        ''',
}
TERRAFORM = '''
resource "aws_sns_topic" "shipped" {
  name = "shipped"
}
resource "aws_sqs_queue" "tracking" {
  name = "tracking"
}
resource "aws_sns_topic_subscription" "tracking" {
  topic_arn = aws_sns_topic.shipped.arn
  protocol  = "sqs"
  endpoint  = aws_sqs_queue.tracking.arn
}
resource "google_pubsub_topic" "products" {
  name = "products"
}
resource "google_pubsub_subscription" "recommend" {
  name  = "recommend-products"
  topic = google_pubsub_topic.products.id
}
'''


class CloudBrokerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if config_links.yaml_module() is None:
            raise unittest.SkipTest("PyYAML yok: python tools/project.py api")
        cls.tmp = tempfile.TemporaryDirectory()
        base = Path(cls.tmp.name).resolve()
        src = base / "src"
        for name, text in SOURCES.items():
            write(src, name, text)
        write(base, "infra/main.tf", TERRAFORM)
        write(base, "infra/compose.yaml", '''
            services:
              ledger:
                build: ../src/ledger
                environment:
                  LEDGER_QUEUE: https://sqs.eu-west-1.amazonaws.com/1/ledger
              shipping:
                build: ../src/shipping
                environment:
                  SHIPPED_TOPIC_ARN: arn:aws:sns:eu-west-1:1:shipped
            ''')
        cls.scan = config_links.analyze([src], [base / "infra", src])

    def topics(self, key, service):
        return sorted({s["topic"] for s in self.scan[key] if s["service"] == service})

    def test_sqs_in_five_languages(self):
        self.assertEqual(self.topics("publications", "orders"), ["sqs:orders"])
        self.assertEqual(self.topics("subscriptions", "stock"), ["sqs:orders"])
        self.assertEqual(self.topics("subscriptions", "mailer"), ["sqs:emails"])
        self.assertEqual(self.topics("publications", "accounts"), ["sqs:emails"])
        self.assertEqual(self.topics("subscriptions", "ledger"), ["sqs:ledger"])
        self.assertEqual(self.topics("publications", "audit"), ["sqs:ledger"])

    def test_sns_reaches_subscribed_queues(self):
        self.assertEqual(self.topics("publications", "billing"), ["sns:invoices"])
        self.assertEqual(self.topics("subscriptions", "archive"), ["sns:invoices", "sqs:invoice-copies"])
        self.assertEqual(self.topics("publications", "shipping"), ["sns:shipped"])
        self.assertEqual(self.topics("subscriptions", "tracking"), ["sns:shipped", "sqs:tracking"])  # Terraform

    def test_kinesis_pubsub_nats_azure(self):
        self.assertEqual(self.topics("publications", "clicks"), ["kinesis:clickstream"])
        self.assertEqual(self.topics("subscriptions", "analytics"), ["kinesis:clickstream"])
        self.assertEqual(self.topics("publications", "catalog"), ["pubsub:products"])
        self.assertEqual(self.topics("subscriptions", "search"), ["pubsub-subscription:search-products", "pubsub:products"])
        self.assertEqual(self.topics("subscriptions", "recommend"),
                         ["pubsub-subscription:recommend-products", "pubsub:products"])
        self.assertEqual(self.topics("publications", "payments"), ["nats:payments.completed", "nats:payments.failed"])
        self.assertEqual(self.topics("subscriptions", "fraud"),
                         ["nats:payments.*", "nats:payments.completed", "nats:payments.failed"])
        self.assertEqual(self.topics("subscriptions", "receipts"), ["nats:payments.completed"])
        self.assertEqual(self.topics("publications", "telemetry"), ["eventhubs:telemetry"])
        self.assertEqual(self.topics("subscriptions", "dashboard"), ["eventhubs:telemetry"])
        self.assertEqual(self.topics("publications", "booking"), ["servicebus:bookings"])
        self.assertEqual(self.topics("subscriptions", "hotel"), ["servicebus:bookings"])

    def test_graph_edges(self):
        import erosion
        services = sorted({s.split("/")[0] for s in SOURCES})
        policy = {"layers": {s: "app" for s in services}, "allows": {"app": ["app"]}, "forbidden": []}
        edges = {(e["consumer"], e["provider"]) for e in erosion.inspect([self.scan], policy)["edges"]
                 if e["kind"] == "event"}
        expected = {("stock", "orders"), ("mailer", "accounts"), ("ledger", "audit"), ("archive", "billing"),
                    ("tracking", "shipping"), ("analytics", "clicks"), ("search", "catalog"), ("recommend", "catalog"),
                    ("fraud", "payments"), ("receipts", "payments"), ("dashboard", "telemetry"), ("hotel", "booking")}
        self.assertEqual(edges, expected)

    def test_names(self):
        self.assertEqual(broker_links.named("sqs:", "https://sqs.x.amazonaws.com/1/q"), "sqs:q")
        self.assertEqual(broker_links.named("kinesis:", "arn:aws:kinesis:eu:1:stream/s"), "kinesis:s")
        self.assertEqual(broker_links.named("pubsub:", "projects/p/topics/t"), "pubsub:t")
        self.assertIsNone(broker_links.named("sqs:", "${QUEUE}"))
        self.assertTrue(broker_links.nats_match("a.>", "a.b.c"))
        self.assertFalse(broker_links.nats_match("a.*", "a.b.c"))
        self.assertFalse(broker_links.nats_match("a.>", "a"))


if __name__ == "__main__":
    unittest.main()


class InfrastructureTests(unittest.TestCase):
    """Tur 6e: broker wiring from CloudFormation, Serverless, shell commands, CDK, Pulumi and Spring idioms."""

    @classmethod
    def setUpClass(cls):
        if config_links.yaml_module() is None:
            raise unittest.SkipTest("PyYAML yok: python tools/project.py api")
        cls.tmp = tempfile.TemporaryDirectory()
        base = Path(cls.tmp.name).resolve()
        src = base / "src"
        consumers = {"a": "cfn-q", "b": "sls-q", "c": "cli-q", "d": "cdk-q", "e": "pulumi-q"}
        for service, queue in consumers.items():
            write(src, f"{service}/app.py", f'''
                import boto3
                boto3.client("sqs").receive_message(QueueUrl="https://sqs.x.amazonaws.com/1/{queue}")
                ''')
        write(src, "gsub/app.py", '''
            from google.cloud import pubsub_v1
            subscriber = pubsub_v1.SubscriberClient()
            subscriber.subscribe(subscriber.subscription_path("p", "cli-sub"), callback=print)
            ''')
        # Spring: @Value topic ARN in a class holding SnsTemplate; @ConfigurationProperties getter chain.
        write(src, "orders/src/main/java/OrderProducer.java", '''
            import io.awspring.cloud.sns.core.SnsTemplate;
            class OrderProducer extends BaseProducer {
              OrderProducer(SnsTemplate sns, @Value("${app.topics.order-created}") String topicArn) { super(sns, topicArn); }
            }
            ''')
        write(src, "orders/src/main/resources/application.yml", "app:\n  topics:\n    order-created: cfn-topic\n")
        write(src, "news/src/main/java/Publisher.java", '''
            import io.awspring.cloud.sns.core.SnsTemplate;
            class Publisher {
              void publish(Object e) { snsTemplate.convertAndSend(awsProperties.getSns().getDestination(), e); }
            }
            ''')
        write(src, "news/src/main/resources/application.properties", "aws.sns.destination=cli-topic\n")
        write(base, "infra/template.yaml", '''
            AWSTemplateFormatVersion: "2010-09-09"
            Resources:
              Topic:
                Type: AWS::SNS::Topic
                Properties: {TopicName: cfn-topic}
              Queue:
                Type: AWS::SQS::Queue
                Properties: {QueueName: cfn-q}
              Sub:
                Type: AWS::SNS::Subscription
                Properties:
                  Protocol: sqs
                  TopicArn: !Ref Topic
                  Endpoint: !GetAtt Queue.Arn
            ''')
        write(base, "infra/serverless.yml", '''
            service: shop
            resources:
              Resources:
                Events:
                  Type: AWS::SNS::Topic
                  Properties:
                    TopicName: sls-topic
                    Subscription:
                      - Protocol: sqs
                        Endpoint: {"Fn::GetAtt": [Inbox, Arn]}
                Inbox:
                  Type: AWS::SQS::Queue
                  Properties: {QueueName: sls-q}
            ''')
        write(base, "infra/init.sh", '''
            awslocal sns subscribe \\
              --topic-arn arn:aws:sns:us-east-1:000000000000:cli-topic \\
              --protocol sqs \\
              --notification-endpoint arn:aws:sqs:us-east-1:000000000000:cli-q
            gcloud pubsub subscriptions create cli-sub --topic=cli-pubsub --project=p
            ''')
        write(base, "infra/cdk/stack.ts", '''
            import * as sns from "aws-cdk-lib/aws-sns";
            import * as subs from "aws-cdk-lib/aws-sns-subscriptions";
            const topic = new sns.Topic(this, "Shipped", { topicName: "cdk-topic" });
            const queue = new sqs.Queue(this, "Tracking", { queueName: "cdk-q" });
            topic.addSubscription(new subs.SqsSubscription(queue));
            ''')
        write(base, "infra/pulumi/index.ts", '''
            import * as aws from "@pulumi/aws";
            const topic = new aws.sns.Topic("events", { name: "pulumi-topic" });
            const queue = new aws.sqs.Queue("inbox", { name: "pulumi-q" });
            new aws.sns.TopicSubscription("link", { topic: topic.arn, protocol: "sqs", endpoint: queue.arn });
            ''')
        cls.scan = config_links.analyze([src], [base / "infra", src])

    def topics(self, key, service):
        return sorted({s["topic"] for s in self.scan[key] if s["service"] == service})

    def test_iac_subscriptions(self):
        self.assertIn("sns:cfn-topic", self.topics("subscriptions", "a"))
        self.assertIn("sns:sls-topic", self.topics("subscriptions", "b"))
        self.assertIn("sns:cli-topic", self.topics("subscriptions", "c"))
        self.assertIn("sns:cdk-topic", self.topics("subscriptions", "d"))
        self.assertIn("sns:pulumi-topic", self.topics("subscriptions", "e"))
        self.assertIn("pubsub:cli-pubsub", self.topics("subscriptions", "gsub"))

    def test_spring_idioms(self):
        self.assertEqual(self.topics("publications", "orders"), ["sns:cfn-topic"])
        self.assertEqual(self.topics("publications", "news"), ["sns:cli-topic"])
