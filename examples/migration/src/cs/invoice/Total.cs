using Pilot.Reporting.Money;

namespace Invoice;
public class Total {
    public long Cents(Amount value) => value.Cents;
}
