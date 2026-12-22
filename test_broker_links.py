"""Tur 6b: Kafka and RabbitMQ client calls with topics from constants, the environment and Spring properties."""
import tempfile
import textwrap
import unittest
from pathlib import Path

import config_links


def write(base, name, text):
    path = base / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(textwrap.dedent(text).lstrip(), encoding="utf-8")


class BrokerLinkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if config_links.yaml_module() is None:
            raise unittest.SkipTest("PyYAML yok: python tools/project.py api")
        cls.tmp = tempfile.TemporaryDirectory()
        base = Path(cls.tmp.name).resolve()
        src = base / "src"
        # Kafka, Python: a constant from another file of the same service; a topic from the environment.
        write(src, "orders/topics.py", 'ORDERS = "orders"\n')
        write(src, "orders/app.py", '''
            from confluent_kafka import Producer
            from .topics import ORDERS
            producer = Producer({"bootstrap.servers": "kafka:9092"})
            producer.produce(ORDERS, value=b"x")
            producer.produce(topic_for(order), value=b"x")
            ''')
        write(src, "billing/app.py", '''
            import os
            from kafka import KafkaConsumer
            TOPIC = os.getenv("ORDERS_TOPIC", "orders-default")
            consumer = KafkaConsumer(TOPIC, bootstrap_servers="kafka:9092")
            ''')
        # Kafka, Go: sarama with a const; kafka-go reader with the topic from a Kubernetes manifest.
        write(src, "payments/main.go", '''
            package main
            import "github.com/IBM/sarama"
            const topicName = "payments"
            func send(p sarama.SyncProducer) {
            	p.SendMessage(&sarama.ProducerMessage{
            		Topic: topicName,
            		Value: sarama.StringEncoder("x"),
            	})
            }
            ''')
        write(src, "ledger/main.go", '''
            package main
            import (
            	"os"
            	"github.com/segmentio/kafka-go"
            )
            func read() *kafka.Reader {
            	return kafka.NewReader(kafka.ReaderConfig{Brokers: []string{"kafka:9092"}, Topic: os.Getenv("PAYMENTS_TOPIC")})
            }
            ''')
        # Kafka, TypeScript: kafkajs through a chain, topic constant in another file.
        write(src, "shipping/topics.ts", "export const SHIPPED = 'shipped';\n")
        write(src, "shipping/send.ts", '''
            import { Kafka } from 'kafkajs';
            import { SHIPPED } from './topics';
            await new Kafka({ brokers: ['kafka:9092'] }).producer().send({
              topic: SHIPPED,
              messages: [{ value: 'x' }],
            });
            ''')
        write(src, "notify/listen.ts", '''
            import { Kafka } from 'kafkajs';
            const consumer = new Kafka({ brokers: ['kafka:9092'] }).consumer({ groupId: 'n' });
            await consumer.subscribe({ topics: ['shipped'] });
            ''')
        # Kafka, Java: Spring placeholder from application.yml, constant on the producer side.
        write(src, "invoice/src/main/java/Listener.java", '''
            import org.springframework.kafka.annotation.KafkaListener;
            class Listener {
                @KafkaListener(topics = "${app.topics.invoices}", groupId = "invoice")
                void on(String body) {}
            }
            ''')
        write(src, "invoice/src/main/resources/application.yml", "app:\n  topics:\n    invoices: invoices\n")
        write(src, "billing/Publisher.java", '''
            import org.springframework.kafka.core.KafkaTemplate;
            class Publisher {
                static final String INVOICES = "invoices";
                void go(KafkaTemplate<String, String> t) { t.send(INVOICES, "x"); }
            }
            ''')
        # RabbitMQ: pika publisher to an exchange, Go amqp consumer that binds and consumes the queue.
        write(src, "payment/publish.py", '''
            import pika
            EXCHANGE = "robot-shop"
            channel = pika.BlockingConnection(params).channel()
            channel.basic_publish(exchange=EXCHANGE, routing_key="orders", body=b"x")
            ''')
        write(src, "dispatch/main.go", '''
            package main
            import amqp "github.com/rabbitmq/amqp091-go"
            func run(ch *amqp.Channel) {
            	q, _ := ch.QueueDeclare("orders", true, false, false, false, nil)
            	ch.QueueBind(q.Name, "orders", "robot-shop", false, nil)
            	msgs, _ := ch.Consume("orders", "", true, false, false, false, nil)
            	_ = msgs
            }
            ''')
        write(base, "deploy/k8s.yaml", '''
            apiVersion: apps/v1
            kind: Deployment
            metadata: {name: ledger}
            spec:
              template:
                spec:
                  containers:
                    - name: ledger
                      env:
                        - {name: PAYMENTS_TOPIC, value: payments}
            ''')
        write(base, "deploy/compose.yaml", '''
            services:
              billing:
                build: ../src/billing
                environment:
                  ORDERS_TOPIC: orders
            ''')
        cls.scan = config_links.analyze([src], [base / "deploy", src])

    def topics(self, key, service):
        return sorted({s["topic"] for s in self.scan[key] if s["service"] == service})

    def test_kafka_topics_from_constants_environment_and_properties(self):
        self.assertEqual(self.topics("publications", "orders"), ["orders"])
        self.assertEqual(self.topics("subscriptions", "billing"), ["orders"])  # the Compose value wins over the default
        self.assertEqual(self.topics("publications", "payments"), ["payments"])
        self.assertEqual(self.topics("subscriptions", "ledger"), ["payments"])
        self.assertEqual(self.topics("publications", "shipping"), ["shipped"])
        self.assertEqual(self.topics("subscriptions", "notify"), ["shipped"])
        self.assertEqual(self.topics("subscriptions", "invoice"), ["invoices"])
        self.assertEqual(self.topics("publications", "billing"), ["invoices"])
        how = {s["service"]: s["resolvedBy"] for s in self.scan["subscriptions"] + self.scan["publications"]}
        self.assertEqual(how["billing"], "constant")
        self.assertEqual(how["ledger"], "configuration")
        self.assertEqual(how["invoice"], "spring-property")

    def test_rabbitmq_exchange_and_queue(self):
        pair = 'rabbitmq:["robot-shop","orders"]'
        self.assertEqual(self.topics("publications", "payment"), [pair])
        self.assertEqual(self.topics("subscriptions", "dispatch"), ['rabbitmq:["","orders"]', pair])

    def test_unresolved_topics_are_reported(self):
        unresolved = [u for u in self.scan["unresolved"] if u.get("kind") == "event"]
        self.assertEqual([(u["service"], u["reason"]) for u in unresolved], [("orders", "dynamic-topic")])

    def test_links_through_the_graph(self):
        import erosion
        services = ["billing", "dispatch", "invoice", "ledger", "notify", "orders", "payment", "payments", "shipping"]
        policy = {"layers": {s: "app" for s in services}, "allows": {"app": ["app"]}, "forbidden": []}
        edges = {(e["consumer"], e["provider"]) for e in erosion.inspect([self.scan], policy)["edges"]
                 if e["kind"] == "event"}
        self.assertEqual(edges, {("billing", "orders"), ("ledger", "payments"), ("notify", "shipping"),
                                 ("invoice", "billing"), ("dispatch", "payment")})
        unresolved, = erosion.inspect([self.scan], policy)["unresolvedReferences"]
        self.assertEqual((unresolved["reason"], unresolved["target"]), ("dynamic-topic", "topic_for(order)"))


if __name__ == "__main__":
    unittest.main()
