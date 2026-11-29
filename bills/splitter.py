"""Calculate a settlement from an already confirmed bill, in integer IDR."""

from dataclasses import dataclass


@dataclass(frozen=True)
class PersonBreakdown:
    participant_id: str
    item_shares: dict[str, int]
    item_subtotal: int
    tax_share: int
    service_share: int
    discount_share: int
    final_share: int


@dataclass(frozen=True)
class Transfer:
    from_participant_id: str
    to_participant_id: str
    amount: int


@dataclass(frozen=True)
class Settlement:
    payer_id: str
    subtotal: int
    tax: int
    service_charge: int
    discount: int
    total: int
    participants: list[PersonBreakdown]
    transfers: list[Transfer]


def check_amount(amount):
    if type(amount) is not int or amount < 0:
        raise ValueError("Amounts must be nonnegative integer rupiah.")


def split_item(line_total, ordered_ids):
    check_amount(line_total)
    if not ordered_ids or len(set(ordered_ids)) != len(ordered_ids):
        raise ValueError("An item needs at least one unique assignee.")
    share, extra = divmod(line_total, len(ordered_ids))
    return {
        person_id: share + (position < extra)
        for position, person_id in enumerate(ordered_ids)
    }


def allocate_adjustment(amount, subtotals):
    check_amount(amount)
    for subtotal in subtotals.values():
        check_amount(subtotal)
    total = sum(subtotals.values())
    if total <= 0:
        raise ValueError("The item subtotal must be positive.")

    shares = {}
    remainders = {}
    for person_id, subtotal in subtotals.items():
        shares[person_id], remainder = divmod(amount * subtotal, total)
        if subtotal:
            remainders[person_id] = remainder

    # Stable sorting breaks ties in participant order.
    by_remainder = sorted(remainders, key=remainders.__getitem__, reverse=True)
    for person_id in by_remainder[: amount - sum(shares.values())]:
        shares[person_id] += 1
    return shares


def calculate_bill(bill):
    participant_ids = [person["id"] for person in bill["participants"]]
    payer = bill["payer_id"]
    if (
        not 2 <= len(participant_ids) <= 12
        or len(set(participant_ids)) != len(participant_ids)
        or payer not in participant_ids
    ):
        raise ValueError("The bill needs unique participants and a valid payer.")
    items = bill["items"]
    if not 1 <= len(items) <= 40 or len({item["id"] for item in items}) != len(items):
        raise ValueError("The bill needs 1–40 uniquely identified items.")

    item_shares = {person_id: {} for person_id in participant_ids}
    subtotal = 0
    for item in items:
        assigned = set(item["participant_ids"])
        if len(assigned) != len(item["participant_ids"]) or assigned.difference(
            participant_ids
        ):
            raise ValueError("Item assignments must be unique, known participants.")
        ordered_ids = [
            person_id for person_id in participant_ids if person_id in assigned
        ]
        shares = split_item(item["line_total"], ordered_ids)
        if sum(shares.values()) != item["line_total"]:
            raise ValueError("Item allocation does not reconcile.")
        subtotal += item["line_total"]
        for person_id, amount in shares.items():
            item_shares[person_id][item["id"]] = amount

    tax, service, discount = bill["tax"], bill["service_charge"], bill["discount"]
    for adjustment in (tax, service, discount):
        check_amount(adjustment)
    if subtotal <= 0 or discount > subtotal:
        raise ValueError("Invalid subtotal or discount.")
    total = subtotal + tax + service - discount
    for field, computed in (("printed_subtotal", subtotal), ("printed_total", total)):
        printed = bill.get(field)
        if printed is not None:
            check_amount(printed)
            if printed != computed:
                raise ValueError("Printed amount does not reconcile.")

    subtotals = {
        person_id: sum(shares.values()) for person_id, shares in item_shares.items()
    }
    adjustments = []
    for amount in (tax, service, discount):
        shares = allocate_adjustment(amount, subtotals)
        if sum(shares.values()) != amount:
            raise ValueError("Adjustment allocation does not reconcile.")
        adjustments.append(shares)
    tax_shares, service_shares, discount_shares = adjustments

    people = []
    transfers = []
    for person_id in participant_ids:
        base = subtotals[person_id]
        tax_share = tax_shares[person_id]
        service_share = service_shares[person_id]
        discount_share = discount_shares[person_id]
        final = base + tax_share + service_share - discount_share
        if final < 0:
            raise ValueError("A final share cannot be negative.")
        people.append(
            PersonBreakdown(
                person_id,
                item_shares[person_id],
                base,
                tax_share,
                service_share,
                discount_share,
                final,
            )
        )
        if person_id != payer and final > 0:
            transfers.append(Transfer(person_id, payer, final))

    payer_share = next(
        person.final_share for person in people if person.participant_id == payer
    )
    if (
        sum(person.final_share for person in people) != total
        or sum(transfer.amount for transfer in transfers) != total - payer_share
    ):
        raise ValueError("Settlement does not reconcile.")
    return Settlement(payer, subtotal, tax, service, discount, total, people, transfers)
