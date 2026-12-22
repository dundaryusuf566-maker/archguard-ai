// Shipping service: books a courier when an order is placed.
import { subscribe } from "@storefront/bus";
import { bookCourier } from "./courier";

subscribe("orders.placed", async order => {
  const zone = order.shippingAddress.postalCode.slice(0, 2);
  const parcels = order.items.length;
  await bookCourier(order.orderId, zone, parcels);
});
