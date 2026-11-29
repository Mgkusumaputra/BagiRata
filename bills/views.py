from django.http import QueryDict
from django.shortcuts import render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from .forms import build_draft, confirm_bill
from .splitter import calculate_bill


@require_GET
def index(request):
    return render(request, "bills/harness/index.html")


@require_GET
@never_cache
def manual(request):
    return render(request, "bills/harness/editor.html", build_draft())


@require_POST
@never_cache
def edit(request):
    draft = build_draft(request.POST)
    confirm_bill(draft)
    return render(request, "bills/harness/editor.html", draft)


def confirmed_draft(bill):
    """Serialize the normalized bill, not settlement values, for the edit POST."""
    data = QueryDict(mutable=True)
    for field in (
        "payer_id",
        "tax",
        "service_charge",
        "discount",
        "printed_subtotal",
        "printed_total",
    ):
        data[field] = "" if bill[field] is None else str(bill[field])
    for prefix in ("participants", "items"):
        rows = bill[prefix]
        data[f"{prefix}-TOTAL_FORMS"] = str(len(rows))
        data[f"{prefix}-INITIAL_FORMS"] = "0"
        for index, row in enumerate(rows):
            for field, value in row.items():
                name = f"{prefix}-{index}-{field}"
                if field == "participant_ids":
                    data.setlist(name, value)
                else:
                    data[name] = str(value)
    return build_draft(data)


@require_POST
@never_cache
def calculate(request):
    draft = build_draft(request.POST)
    bill = confirm_bill(draft)
    if bill is None:
        return render(request, "bills/harness/editor.html", draft)

    try:
        settlement = calculate_bill(bill)
    except ValueError:
        draft["bill_form"].add_error(
            None, "Could not reconcile the settlement. Check the bill and try again."
        )
        return render(request, "bills/harness/editor.html", draft)

    names = {person["id"]: person["name"] for person in bill["participants"]}
    item_names = {item["id"]: item["name"] for item in bill["items"]}
    people = [
        {
            "name": names[person.participant_id],
            "breakdown": person,
            "items": [
                {"name": item_names[item_id], "amount": amount}
                for item_id, amount in person.item_shares.items()
            ],
        }
        for person in settlement.participants
    ]
    transfers = [
        {
            "sender": names[transfer.from_participant_id],
            "recipient": names[transfer.to_participant_id],
            "amount": transfer.amount,
        }
        for transfer in settlement.transfers
    ]
    return render(
        request,
        "bills/harness/result.html",
        {
            **confirmed_draft(bill),
            "settlement": settlement,
            "payer_name": names[settlement.payer_id],
            "result_people": people,
            "result_transfers": transfers,
        },
    )
