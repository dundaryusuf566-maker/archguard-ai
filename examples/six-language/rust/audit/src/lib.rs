use axum::{Router, routing::get};
use rdkafka::{consumer::{Consumer, StreamConsumer}, producer::{FutureProducer, FutureRecord}, Message};
use std::time::Duration;

const READY: &str = "urn:archguard:ReportReady:v1";

pub fn routes() -> Router {
    Router::new().route("/audit", get(|| async { "ok" }))
}

pub async fn audit(consumer: &StreamConsumer, producer: &FutureProducer)
    -> Result<(), Box<dyn std::error::Error>>
{
    consumer.subscribe(&[READY])?;
    let message = consumer.recv().await?;
    let payload = message.payload().ok_or("missing report")?;
    reqwest::get("https://billing.test/api/billing/status").await?.error_for_status()?;
    producer.send(
        FutureRecord::to("urn:archguard:ReportAudited:v1").key("report").payload(payload),
        Duration::from_secs(2),
    ).await.map_err(|(err, _)| err)?;
    Ok(())
}
