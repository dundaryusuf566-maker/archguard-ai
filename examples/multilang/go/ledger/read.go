package ledger

import (
	web "net/http"

	"example.com/archguard/pilot/payments"
)

func Reconcile() error {
	_, err := payments.Store()
	if err != nil {
		return err
	}
	response, err := web.Get("https://billing.test/invoices")
	if err != nil {
		return err
	}
	return response.Body.Close()
}
