// Accuracy fixture: shipping service (Java).
package acc.shipping;

import org.springframework.kafka.annotation.KafkaListener;

class ShippingListener {
    @KafkaListener(topics = "urn:acc:OrderCreated:v1") // ACC[java-sub-literal]
    void created(String order) {}

    @KafkaListener(topics = "urn:acc:OrderPlaced:v1") // ACC[java-sub-placed]
    void placed(String order) {}
}
