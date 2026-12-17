import { subscribe } from "@archguard/events";
import { Pool as Store } from "pg";

export const pool = new Store({ connectionString: "postgresql://db.test:5432/finance" });
subscribe("urn:archguard:PaymentCompleted:v1", payment => {
  console.log(payment.currency);
});

export function currentBalance() {
  return fetch("https://ledger.test/balance");
}
