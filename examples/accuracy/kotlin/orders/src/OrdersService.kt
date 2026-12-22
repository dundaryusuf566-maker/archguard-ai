// Accuracy fixture: orders service (Kotlin, Tur 6e).
package acc.orders

import acc.shipping.Rates // ACC[kotlin-import-shipping]
import org.springframework.kafka.core.KafkaTemplate
import org.springframework.web.client.RestTemplate

const val ORDER_PLACED = "urn:acc:OrderPlaced:v1"

@FeignClient(name = "billing") // ACC[kotlin-feign-billing]
interface BillingClient

class OrdersService(private val kafka: KafkaTemplate<String, String>, private val http: RestTemplate) {
    fun place(order: String) {
        kafka.send("urn:acc:OrderCreated:v1", order + Rates.DEFAULT) // ACC[kotlin-pub-literal]
        kafka.send(ORDER_PLACED, order) // ACC[kotlin-pub-constant]
        http.getForObject("https://shipping.acc/quote", String::class.java) // ACC[kotlin-http-literal]
        http.getForObject("https://shipping.acc/orders/$order", String::class.java) // ACC[kotlin-http-template]
    }

    fun forward(topic: String, url: String, payload: String) {
        kafka.send(topic, payload) // ACC[kotlin-pub-dynamic]
        kafka.send("orders-$topic", payload) // ACC[kotlin-pub-template]
        http.getForObject(url, String::class.java) // ACC[kotlin-http-dynamic]
    }

    fun audit(): String {
        // kafka.send("urn:acc:Commented:v1", "x") ACC[kotlin-decoy-comment]
        /* nested /* kafka.send("urn:acc:Nested:v1", "x") */ ACC[kotlin-decoy-nested] */
        return """kafka.send("urn:acc:Decoy:v1", x) https://decoy.acc/x""" // ACC[kotlin-decoy-string]
    }

    fun shadowed() {
        val kafka = Fake()
        kafka.send("urn:acc:Shadowed:v1", "x") // ACC[kotlin-decoy-shadow]
    }

    class Fake {
        fun send(topic: String, payload: String) {}
    }
}
