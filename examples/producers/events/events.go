package events

import (
	"encoding/json"
	"os"
)

// Subscribe registers a handler in this single-threaded example bus.
var handlers = make(map[string][]func(map[string]string))

func Subscribe(topic string, handle func(map[string]string)) {
	handlers[topic] = append(handlers[topic], handle)
}

// Publish dispatches locally and writes the pilot envelope to standard output.
func Publish(topic string, payload map[string]string) error {
	for _, handle := range handlers[topic] {
		handle(payload)
	}
	return json.NewEncoder(os.Stdout).Encode(map[string]any{"topic": topic, "payload": payload})
}
