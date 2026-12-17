package payments

import (
	"database/sql"

	bus "example.com/archguard/pilot/events"
)

func Publish(currency string) error {
	return bus.Publish("urn:archguard:PaymentCompleted:v1", map[string]string{"currency": currency})
}

func Store() (*sql.DB, error) {
	return sql.Open("postgres", "postgres://db.test/finance")
}
