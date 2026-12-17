import type { Money as Amount } from "@pilot/reporting-money";

export function cents(value: Amount) {
    return value.cents;
}
