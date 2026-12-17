// Accuracy fixture: orders service (Java).
package acc.orders;

import acc.shipping.Rates; // ACC[java-import-shipping]
import org.springframework.kafka.core.KafkaTemplate;
import org.springframework.web.client.RestTemplate;

class OrdersService {
    static final String ORDER_PLACED = "urn:acc:OrderPlaced:v1";
    private final KafkaTemplate<String, String> kafka;
    private final RestTemplate http;

    OrdersService(KafkaTemplate<String, String> kafka, RestTemplate http) {
        this.kafka = kafka;
        this.http = http;
    }

    void place(String order) {
        kafka.send("urn:acc:OrderCreated:v1", order + Rates.DEFAULT); // ACC[java-pub-literal]
        kafka.send(ORDER_PLACED, order); // ACC[java-pub-constant]
        http.getForObject("https://shipping.acc/quote", String.class); // ACC[java-http-literal]
    }

    void forward(String topic, String url, String payload) {
        kafka.send(topic, payload); // ACC[java-pub-dynamic]
        http.getForObject(url, String.class); // ACC[java-http-dynamic]
    }

    String audit() {
        // kafka.send("urn:acc:Commented:v1", "x"); ACC[java-decoy-comment]
        return "kafka.send(\"urn:acc:Decoy:v1\") https://decoy.acc/x"; // ACC[java-decoy-string]
    }

    void shadowed() {
        Fake kafka = new Fake();
        kafka.send("urn:acc:Shadowed:v1", "x"); // ACC[java-decoy-shadow]
    }

    static class Fake {
        void send(String topic, String payload) {}
    }
}
