import { subscribe } from "@archguard/events";

subscribe("urn:archguard:RefundCompleted:v1", refund => {
  console.log(refund.currency);
});
