from django.http import QueryDict
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from .forms import CURRENCY_PLACES, confirm_bill, participant_rows
from .scan_views import editor_from_post, scan_config, scan_editor
from .splitter import calculate_bill


@require_GET
def index(request):
    return render(request, "bills/harness/index.html")


@require_http_methods(["GET", "POST"])
@never_cache
def manual(request):
    participants = participant_rows(request.POST if request.method == "POST" else None)
    if participants.is_valid():
        config, setup_error = scan_config()
        return render(
            request,
            "bills/harness/editor.html",
            scan_editor(participants, config, error=setup_error),
        )
    return render(
        request, "bills/harness/participants.html", {"participants": participants}
    )


@require_POST
@never_cache
def edit(request):
    draft = editor_from_post(request.POST, require_review=False)
    confirm_bill(draft)
    return render(request, "bills/harness/editor.html", draft)


def format_money(amount, currency):
    places = CURRENCY_PLACES[currency]
    if not places:
        return "Rp" + f"{amount:,}".replace(",", ".")
    whole, fraction = divmod(amount, 10**places)
    return f"{currency} {whole:,}.{fraction:0{places}d}"


@require_http_methods(["GET", "POST"])
@never_cache
def calculate(request):
    if request.method == "POST":
        request.session["last_calculate_post"] = request.POST.urlencode()
        post_data = request.POST
    else:
        saved_post = request.session.get("last_calculate_post")
        if not saved_post:
            return redirect("bills:index")
        post_data = QueryDict(saved_post)

    draft = editor_from_post(post_data)
    bill = confirm_bill(draft)
    scan_form = draft.get("scan_form")
    if bill is None or (scan_form is not None and not scan_form.is_valid()):
        return render(request, "bills/harness/editor.html", draft)

    try:
        settlement = calculate_bill(bill)
    except ValueError:
        draft["bill_form"].add_error(
            None, "Could not reconcile the settlement. Check the bill and try again."
        )
        return render(request, "bills/harness/editor.html", draft)

    currency = bill["currency"]

    def display(amount):
        return format_money(amount, currency)

    names = {person["id"]: person["name"] for person in bill["participants"]}
    item_names = {item["id"]: item["name"] for item in bill["items"]}
    people = [
        {
            "name": names[person.participant_id],
            "breakdown": person,
            "display": {
                "item_subtotal": display(person.item_subtotal),
                "tax_share": display(person.tax_share),
                "service_share": display(person.service_share),
                "discount_share": display(person.discount_share),
                "final_share": display(person.final_share),
            },
            "items": [
                {
                    "name": item_names[item_id],
                    "amount": amount,
                    "display_amount": display(amount),
                }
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
            "display_amount": display(transfer.amount),
        }
        for transfer in settlement.transfers
    ]
    return render(
        request,
        "bills/harness/result.html",
        {
            **draft,
            "currency": currency,
            "settlement": settlement,
            "display_totals": {
                "subtotal": display(settlement.subtotal),
                "tax": display(settlement.tax),
                "service_charge": display(settlement.service_charge),
                "discount": display(settlement.discount),
                "total": display(settlement.total),
            },
            "draft_fields": [
                field
                for form in (
                    draft["bill_form"],
                    *draft["participants"],
                    *draft["items"],
                )
                for field in form
            ],
            "payer_name": names[settlement.payer_id],
            "result_people": people,
            "result_transfers": transfers,
        },
    )


@require_POST
@never_cache
def invoice(request):
    context = {
        "event_name": request.POST.get("event_name", "Makan Bareng"),
        "person_name": request.POST.get("person_name", ""),
        "payer_name": request.POST.get("payer_name", ""),
        "bank_name": request.POST.get("bank_name", ""),
        "account_number": request.POST.get("account_number", ""),
        "account_holder": request.POST.get("account_holder", ""),
        "item_subtotal": request.POST.get("item_subtotal", "Rp0"),
        "tax_share": request.POST.get("tax_share", "Rp0"),
        "service_share": request.POST.get("service_share", "Rp0"),
        "discount_share": request.POST.get("discount_share", "Rp0"),
        "final_share": request.POST.get("final_share", "Rp0"),
        "items_raw": request.POST.get("items_raw", ""),
    }
    return render(request, "bills/harness/invoice.html", context)