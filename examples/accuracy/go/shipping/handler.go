// Accuracy fixture: shipping service (Go).
package shipping

import bus "example.com/archguard/pilot/events"

var Rates = 1

func init() {
	bus.Subscribe("urn:acc:OrderCreated:v1", func(event map[string]any) { _ = event["id"] }) // ACC[go-sub-literal]
	bus.Subscribe("urn:acc:OrderPlaced:v1", func(event map[string]any) {})                    // ACC[go-sub-placed]
}
