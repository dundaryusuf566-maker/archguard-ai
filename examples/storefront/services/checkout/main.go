// Checkout service: publishes OrderPlaced when a customer pays.
package main

import (
	"context"

	bus "example.com/storefront/bus"
)

type Item struct {
	SKU      string `json:"sku"`
	Quantity int    `json:"quantity"`
}

type Address struct {
	Country    string `json:"country"`
	PostalCode string `json:"postalCode"`
}

type OrderPlaced struct {
	OrderID         string  `json:"orderId"`
	CustomerID      string  `json:"customerId"`
	TotalAmount     float64 `json:"totalAmount"`
	TotalAmountText string  `json:"totalAmountText"`
	Currency        string  `json:"currency"`
	Items           []Item  `json:"items"`
	ShippingAddress Address `json:"shippingAddress"`
}

func placeOrder(ctx context.Context, order OrderPlaced) error {
	return bus.Publish(ctx, "orders.placed", order)
}

func main() {
	_ = placeOrder(context.Background(), OrderPlaced{OrderID: "o-1001", Currency: "EUR", TotalAmount: 42.5, TotalAmountText: "42.50"})
}
