export async function bookCourier(orderId: string, zone: string, parcels: number): Promise<void> {
  console.log(`courier booked for ${orderId}: zone ${zone}, ${parcels} parcel(s)`);
}
