"""Server-enforced monetary bounds; amounts are integer VND."""

def cap(*values):
    valid = [v for v in values if v is not None]
    return min(valid) if valid else None


def within(row, minimum=None, maximum=None):
    amount = row['sale_vnd']
    return ((minimum is None or (amount is not None and amount >= minimum))
            and (maximum is None or (amount is not None and amount <= maximum)))


def effective(maximum, planned, context):
    # A new explicit maximum supersedes the previous session preference.
    return cap(maximum, planned.budget_vnd,
               context.get('budget_vnd') if maximum is None and planned.use_previous_budget else None)
