declare module "@archguard/events" {
  export function subscribe(topic: string, handler: (event: { currency: string }) => void): void;
}
