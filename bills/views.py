from django.shortcuts import render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from .forms import build_draft, confirm_bill, participant_rows
from .splitter import calculate_bill


@require_GET
def index(request):
    return render(request, "bills/harness/index.html")


@require_http_methods(["GET", "POST"])
@never_cache
def manual(request):
    participants = participant_rows(request.POST if request.method == "POST" else None)
    if participants.is_valid():
        return render(request, "bills/harness/editor.html", build_draft(participants))
    return render(
        request, "bills/harness/participants.html", {"participants": participants}
    )


@require_POST
@never_cache
def edit(request):
    draft = build_draft(participant_rows(request.POST), request.POST)
    confirm_bill(draft)
    return render(request, "bills/harness/editor.html", draft)


@require_POST
@never_cache
def calculate(request):
    draft = build_draft(participant_rows(request.POST), request.POST)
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
            **draft,
            "currency": bill["currency"],
            "settlement": settlement,
            "payer_name": names[settlement.payer_id],
            "result_people": people,
            "result_transfers": transfers,
        },
    )
