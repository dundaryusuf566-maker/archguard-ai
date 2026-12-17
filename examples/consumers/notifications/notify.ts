import { subscribe } from "@archguard/events";

subscribe("urn:archguard:LedgerPosted:v1", entry => {
  console.log("Ledger entry posted", entry.currency);
});
