// Accuracy fixture: orders service (Go).
package orders

import (
	"net/http"

	bus "example.com/archguard/pilot/events"
	"example.com/acc/shipping" // ACC[go-import-shipping]
)

const orderPlaced = "urn:acc:OrderPlaced:v1"

func Place(order string) error {
	_ = shipping.Rates
	if err := bus.Publish("urn:acc:OrderCreated:v1", order); err != nil { // ACC[go-pub-literal]
		return err
	}
	if err := bus.Publish(orderPlaced, order); err != nil { // ACC[go-pub-constant]
		return err
	}
	_, err := http.Get("https://shipping.acc/quote") // ACC[go-http-literal]
	return err
}

func Forward(topic, url string, payload any) error {
	if err := bus.Publish(topic, payload); err != nil { // ACC[go-pub-dynamic]
		return err
	}
	_, err := http.Get(url) // ACC[go-http-dynamic]
	return err
}

func Audit() string {
	// bus.Publish("urn:acc:Commented:v1", nil) ACC[go-decoy-comment]
	return "bus.Publish(\"urn:acc:Decoy:v1\") https://decoy.acc/x" // ACC[go-decoy-string]
}

type fakeBus struct{}

func (fakeBus) Publish(topic string, payload any) error { return nil }

func Shadowed() error {
	bus := fakeBus{}
	return bus.Publish("urn:acc:Shadowed:v1", nil) // ACC[go-decoy-shadow]
}

var mutable = "urn:acc:Mutable:v1"

func Changing(payload any) error {
	mutable = "urn:acc:Changed:v1"
	return bus.Publish(mutable, payload) // ACC[go-pub-var]
}
