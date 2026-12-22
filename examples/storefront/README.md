# Storefront: a sample repository for ArchGuard AI

Four services in four languages share one Kafka topic, `orders.placed`. The topic is described by an
AsyncAPI 3 contract in `contracts/asyncapi.yaml`.

| Service    | Language   | Role                                   | Team        | Criticality |
|------------|------------|----------------------------------------|-------------|-------------|
| `checkout` | Go         | publishes `orders.placed`              | Checkout    | critical    |
| `billing`  | Python     | reads `totalAmount`, `currency`        | Finance     | critical    |
| `shipping` | TypeScript | reads `shippingAddress.postalCode`     | Fulfillment | important   |
| `loyalty`  | Kotlin     | reads `customerId`, `totalAmount`      | Growth      | standard    |

The services publish and subscribe through the company's thin wrapper around Kafka
(`@storefront/bus`, `storefront.bus`, `example.com/storefront/bus`). `archguard-events.json` tells
ArchGuard which functions those are. `loyalty` uses Spring Kafka (`@KafkaListener`), which ArchGuard
recognises without any configuration.

## The pull request

`examples/storefront-pr` is the pull request, branch `money-as-text`. It makes three changes:

1. **`totalAmount` changes from a number to a string.** The aim is that no precision is lost.
2. **`TRY` is removed from the allowed currencies.**
3. **`shippingAddress.postalCode` is no longer required.**

The code still compiles and each team's tests still pass.

## Running it

```
archguard demo --storefront
```

This command does the following:

- Builds `lab-local/storefront` as a Git repository with the two commits.
- Runs `archguard scan --base main` on it.

The check fails with three findings, one for each change, and names who reads each field:

- **Type changed: `totalAmount` (number → string).** It breaks existing consumers and the replay of old events. `billing` reads the field at `invoices.py:9` and `loyalty` at `LoyaltyListener.kt:11`.
- **Allowed values narrowed: `currency` (− "TRY").** Old events can no longer be read. `billing` reads the field at `invoices.py:11`.
- **Required field became optional: `shippingAddress.postalCode`.** `shipping` reads it at `handler.ts:6`.

The reports are written to `lab-local/storefront/archguard-report`:

- `dashboard.html`
- `impact-map.html`
- `report.sarif` for GitHub code scanning
- `report.json`, which the Android viewer opens as the first sample

Nothing is sent anywhere and no network is used.
