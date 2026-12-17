import { subscribe } from "@archguard/events";

subscribe("urn:archguard:NotificationSent:v1", notification => {
  console.log(notification.currency);
});
