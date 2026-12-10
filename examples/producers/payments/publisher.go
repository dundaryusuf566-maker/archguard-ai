package payments

import bus "example.com/archguard/pilot/events"

func PaymentCompleted(paymentID, currency string) error {
	return bus.Publish("urn:archguard:PaymentCompleted:v1", map[string]string{
		"paymentId": paymentID,
		"currency":  currency,
	})
}
