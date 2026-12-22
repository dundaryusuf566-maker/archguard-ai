// Loyalty service: one point for every full unit spent.
package storefront.loyalty

import org.springframework.kafka.annotation.KafkaListener

data class OrderPlaced(val orderId: String, val customerId: String, val totalAmount: Double)

class LoyaltyListener(private val points: PointsLedger) {
    @KafkaListener(topics = ["orders.placed"], groupId = "loyalty")
    fun onOrderPlaced(order: OrderPlaced) {
        points.add(order.customerId, order.totalAmount.toInt())
    }
}

interface PointsLedger {
    fun add(customerId: String, points: Int)
}
