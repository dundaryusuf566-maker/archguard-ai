// Accuracy fixture: orders service (Rust).
use acc_shipping::rates; // ACC[rust-import-shipping]
use rdkafka::producer::{FutureProducer, FutureRecord};
use std::time::Duration;

const ORDER_PLACED: &str = "urn:acc:OrderPlaced:v1";

pub async fn place(producer: &FutureProducer, order: &str) -> Result<(), Box<dyn std::error::Error>> {
    let _ = rates::DEFAULT;
    producer.send(FutureRecord::to("urn:acc:OrderCreated:v1").key(order).payload(order), Duration::from_secs(1)).await.map_err(|(e, _)| e)?; // ACC[rust-pub-literal]
    producer.send(FutureRecord::to(ORDER_PLACED).key(order).payload(order), Duration::from_secs(1)).await.map_err(|(e, _)| e)?; // ACC[rust-pub-constant]
    reqwest::get("https://shipping.acc/quote").await?; // ACC[rust-http-literal]
    Ok(())
}

pub async fn forward(producer: &FutureProducer, topic: &str, url: &str, payload: &str) -> Result<(), Box<dyn std::error::Error>> {
    producer.send(FutureRecord::to(topic).key(payload).payload(payload), Duration::from_secs(1)).await.map_err(|(e, _)| e)?; // ACC[rust-pub-dynamic]
    reqwest::get(url).await?; // ACC[rust-http-dynamic]
    Ok(())
}

pub fn audit() -> &'static str {
    // producer.send(FutureRecord::to("urn:acc:Commented:v1"), d) ACC[rust-decoy-comment]
    "producer.send(FutureRecord::to(\"urn:acc:Decoy:v1\")) https://decoy.acc/x" // ACC[rust-decoy-string]
}

struct Fake;

impl Fake {
    fn send(&self, _topic: &str) {}
}

pub fn shadowed() {
    let producer = Fake;
    producer.send("urn:acc:Shadowed:v1"); // ACC[rust-decoy-shadow]
}
