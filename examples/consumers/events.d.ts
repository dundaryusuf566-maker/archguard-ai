declare module "@archguard/events" {
  export function publish(topic: string, payload: { currency: string }): void;
  export function subscribe(topic: string, handler: (event: { currency: string }) => void): void;
}
