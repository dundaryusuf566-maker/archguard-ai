// Company SDK declared in examples/accuracy/events.json.
package orders

import acme "example.com/acme/bus"

func Ship(order string) error {
	return acme.Emit("urn:acc:OrderShipped:v1", order) // ACC[go-custom-emit]
}

func Resend(topic, order string) error {
	return acme.Emit(topic, order) // ACC[go-custom-dynamic]
}
