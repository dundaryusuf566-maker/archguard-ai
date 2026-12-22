// Accuracy fixture: shipping service (Kotlin, Tur 6e).
package acc.shipping

import org.springframework.kafka.annotation.KafkaListener

object Topics {
    const val PLACED = "urn:acc:OrderPlaced:v1"
}

class ShippingListener {
    @KafkaListener(topics = ["urn:acc:OrderCreated:v1"]) // ACC[kotlin-sub-literal]
    fun created(order: String) {}

    @KafkaListener(topics = [Topics.PLACED], groupId = "shipping") // ACC[kotlin-sub-constant]
    fun placed(order: String) {}
}
