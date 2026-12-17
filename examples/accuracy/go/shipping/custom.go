// Company SDK declared in examples/accuracy/events.json.
package shipping

import "example.com/acme/bus"

func init() {
	bus.On("urn:acc:OrderShipped:v1", func(event map[string]any) {}) // ACC[go-custom-on]
}
