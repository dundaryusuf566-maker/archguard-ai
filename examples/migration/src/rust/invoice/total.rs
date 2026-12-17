use reporting::money::Money as Amount;

pub fn cents(value: &Amount) -> i64 {
    value.cents
}
