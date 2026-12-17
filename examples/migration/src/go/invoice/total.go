package invoice

import amount "pilot.local/reporting/money"

func Cents(value amount.Money) int64 {
	return value.Cents
}
