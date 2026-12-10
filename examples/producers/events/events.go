package events

import (
	"encoding/json"
	"os"
)

// Publish writes the pilot event envelope to standard output.
func Publish(topic string, payload map[string]string) error {
	return json.NewEncoder(os.Stdout).Encode(map[string]any{"topic": topic, "payload": payload})
}
