package ledger

import bus "example.com/archguard/pilot/events"

func Register() {
	bus.Subscribe("urn:archguard:InvoiceStored:v1", func(invoice map[string]string) {
		currency := invoice["currency"]
		if currency != "" {
			bus.Publish("urn:archguard:LedgerPosted:v1", map[string]string{"currency": currency})
		}
	})
}
