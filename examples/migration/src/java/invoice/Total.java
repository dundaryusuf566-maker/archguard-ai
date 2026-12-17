package pilot.invoice;

import pilot.reporting.Money;

public class Total {
    public long cents(Money amount) { return amount.cents(); }
}
