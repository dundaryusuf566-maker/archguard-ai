// Accuracy fixture: shipping service (Rust).
use rdkafka::consumer::{Consumer, StreamConsumer};

pub mod rates {
    pub const DEFAULT: &str = "standard";
}

pub fn listen(consumer: &StreamConsumer) -> Result<(), Box<dyn std::error::Error>> {
    consumer.subscribe(&["urn:acc:OrderCreated:v1", "urn:acc:OrderPlaced:v1"])?; // ACC[rust-sub-literal] ACC[rust-sub-placed]
    Ok(())
}
