import { subscribe } from "@archguard/events";

subscribe("urn:archguard:LedgerPosted:v1", record => {
  console.log(record.currency);
});
