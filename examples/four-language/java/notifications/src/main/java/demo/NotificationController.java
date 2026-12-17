package demo;

import com.pilot.invoice.Invoice;
import org.springframework.kafka.annotation.KafkaListener;
import org.springframework.kafka.core.KafkaTemplate;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.client.RestTemplate;

@RestController
@RequestMapping("/notifications")
class NotificationController {
    private final KafkaTemplate<String, Invoice> events;
    private final RestTemplate http;

    NotificationController(KafkaTemplate<String, Invoice> events, RestTemplate http) {
        this.events = events;
        this.http = http;
    }

    @KafkaListener(topics = "urn:archguard:LedgerPosted:v1")
    void onPosted(Invoice invoice) {
        events.send("urn:archguard:NotificationSent:v1", invoice);
    }

    @GetMapping("/status")
    String status() {
        return http.getForObject("https://reporting.test/status", String.class);
    }
}
