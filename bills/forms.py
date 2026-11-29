"""Bind a bounded manual draft and normalize it into a confirmed bill."""

import re
from uuid import uuid4

from django import forms

from .splitter import item_subtotal

MAX_PARTICIPANTS = 12
MAX_ITEMS = 40
MAX_QUANTITY = 10_000
MAX_AMOUNT = 1_000_000_000
CURRENCY_PLACES = {"IDR": 0, "USD": 2, "EUR": 2, "SGD": 2}
ID_PATTERN = r"\A[A-Za-z0-9_-]+\Z"
IDR_PATTERN = re.compile(r"(?:Rp ?)?(?:[0-9]+|[0-9]{1,3}(?:\.[0-9]{3})+)")


DECIMAL_PATTERN = re.compile(r"([0-9]+)(?:\.([0-9]{1,2}))?")


def parse_amount(text, currency):
    if currency == "IDR":
        if not IDR_PATTERN.fullmatch(text):
            raise forms.ValidationError("Enter whole rupiah, e.g. 16000 or Rp16.000.")
        return int(text.removeprefix("Rp").strip().replace(".", ""))
    return parse_hundredths(text, "Enter an amount like 10 or 10.50, without grouping.")


def parse_hundredths(text, error):
    match = DECIMAL_PATTERN.fullmatch(text)
    if not match:
        raise forms.ValidationError(error)
    whole, fraction = match.groups()
    return int(whole) * 100 + int((fraction or "").ljust(2, "0"))


class AmountField(forms.CharField):
    def clean(self, value):
        text = super().clean(value)
        if not text:
            return 0
        amount = parse_amount(text, self.currency)
        if amount > MAX_AMOUNT * 10 ** CURRENCY_PLACES[self.currency]:
            raise forms.ValidationError("Enter at most 1 billion currency units.")
        return amount


class BillForm(forms.Form):
    payer_id = forms.ChoiceField(label="Payer")
    currency = forms.ChoiceField(
        choices=[(code, code) for code in CURRENCY_PLACES], initial="IDR"
    )
    tax_mode = forms.ChoiceField(
        choices=[("fixed", "Fixed amount"), ("percent", "Percentage")], initial="fixed"
    )
    tax = forms.CharField(initial="0", max_length=24, label="Tax amount or percentage")
    service_charge = AmountField(required=False, max_length=24)
    discount = AmountField(required=False, max_length=24)

    def __init__(self, *args, currency="IDR", scan_review=False, **kwargs):
        super().__init__(*args, **kwargs)
        if scan_review:
            self.fields["currency"].choices = [("IDR", "IDR")]
        for name in ("service_charge", "discount"):
            self.fields[name].currency = currency
            self.fields[name].required = scan_review

    def clean_tax(self):
        tax = self.cleaned_data["tax"]
        mode = self.cleaned_data.get("tax_mode")
        currency = self.cleaned_data.get("currency")
        if mode is None or currency is None:
            return tax
        if mode == "percent":
            rate = parse_hundredths(
                tax, "Enter a percentage like 11 or 7.50, without %."
            )
            if rate > 10_000:
                raise forms.ValidationError("Percentage tax cannot exceed 100%.")
            return rate
        amount = parse_amount(tax, currency)
        if amount > MAX_AMOUNT * 10 ** CURRENCY_PLACES[currency]:
            raise forms.ValidationError("Enter at most 1 billion currency units.")
        return amount


class ParticipantForm(forms.Form):
    id = forms.RegexField(ID_PATTERN, max_length=64, widget=forms.HiddenInput)
    name = forms.CharField(max_length=100)


class ItemForm(forms.Form):
    id = forms.RegexField(ID_PATTERN, max_length=64, widget=forms.HiddenInput)
    name = forms.CharField(max_length=100)
    quantity = forms.IntegerField(
        required=False, initial=1, min_value=1, max_value=MAX_QUANTITY
    )
    price = AmountField(label="Item price (per unit)", max_length=24)
    participant_ids = forms.MultipleChoiceField(
        label="Who shares this item?",
        widget=forms.CheckboxSelectMultiple,
    )

    def __init__(self, *args, choices=(), currency="IDR", scan_review=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["participant_ids"].choices = choices
        self.fields["price"].currency = currency
        self.fields["quantity"].required = scan_review

    def clean_quantity(self):
        return self.cleaned_data["quantity"] or 1

    def clean_participant_ids(self):
        ids = self.cleaned_data["participant_ids"]
        if len(ids) != len(set(ids)):
            raise forms.ValidationError("Each assignee can only appear once.")
        return ids


class DraftRows(forms.BaseFormSet):
    def get_form_kwargs(self, index):
        kwargs = super().get_form_kwargs(index)
        kwargs["empty_permitted"] = False
        return kwargs

    def clean(self):
        if not self.management_form.is_valid():
            return  # Django supplies the management error.
        management = self.management_form.cleaned_data
        if management["INITIAL_FORMS"] != 0:
            raise forms.ValidationError("Draft rows must have zero initial forms.")
        if any(self.errors):
            return
        seen_ids = set()
        seen_names = set()
        for row in self.forms:
            row_id = row.cleaned_data["id"]
            if row_id in seen_ids:
                row.add_error("id", "Row IDs must be unique.")
            seen_ids.add(row_id)
            if self.form is ParticipantForm:
                name = row.cleaned_data["name"].casefold()
                if name in seen_names:
                    row.add_error("name", "Participant names must be unique.")
                seen_names.add(name)


ParticipantRows = forms.formset_factory(
    ParticipantForm,
    formset=DraftRows,
    min_num=2,
    max_num=MAX_PARTICIPANTS,
    absolute_max=MAX_PARTICIPANTS,
    validate_min=True,
    validate_max=True,
    extra=0,
)
ItemRows = forms.formset_factory(
    ItemForm,
    formset=DraftRows,
    min_num=1,
    max_num=MAX_ITEMS,
    absolute_max=MAX_ITEMS,
    validate_min=True,
    validate_max=True,
    extra=0,
)


def participant_rows(data=None):
    participants = ParticipantRows(data, prefix="participants")
    if data is None:
        for row in participants:
            row.initial["id"] = str(uuid4())
    return participants


def build_draft(participants, data=None, *, scan_review=False, scan=None):
    currency = data.get("currency", "IDR") if data is not None else "IDR"
    if currency not in CURRENCY_PLACES:
        currency = "IDR"
    bill_form = BillForm(
        data,
        currency=currency,
        scan_review=scan_review,
        initial=scan.adjustments if scan is not None else None,
    )

    # Only bounded draft rows can supply labels and choice IDs. Validation still checks every row.
    choices = {}
    for row in participants.forms:
        row_id = (row["id"].value() or "").strip()
        if len(row_id) <= 64 and re.fullmatch(ID_PATTERN, row_id):
            label = (row["name"].value() or "").strip()[:100]
            choices[row_id] = label or f"Participant {len(choices) + 1}"
    bill_form.fields["payer_id"].choices = [("", "Choose payer"), *choices.items()]
    items = ItemRows(
        data,
        prefix="items",
        form_kwargs={
            "choices": list(choices.items()),
            "currency": currency,
            "scan_review": scan_review,
        },
    )
    if data is None:
        if scan is not None:
            items.min_num = len(scan.items)
            for row, values in zip(items, scan.items):
                row.initial.update(values)
        for row in items:
            row.initial["id"] = str(uuid4())
    return {"bill_form": bill_form, "participants": participants, "items": items}


def confirm_bill(draft):
    bill_form = draft["bill_form"]
    participants = draft["participants"]
    items = draft["items"]
    if not all([bill_form.is_valid(), participants.is_valid(), items.is_valid()]):
        return None
    bill = {
        **bill_form.cleaned_data,
        "participants": participants.cleaned_data,
        "items": items.cleaned_data,
    }
    subtotal = sum(item_subtotal(item) for item in bill["items"])
    if not subtotal:
        bill_form.add_error(None, "Item subtotal must be positive.")
    if bill["discount"] > subtotal:
        bill_form.add_error("discount", "Discount cannot exceed the item subtotal.")
    if bill.pop("tax_mode") == "percent":
        # The rate is in hundredths of a percent; round half up in minor units.
        bill["tax"] = (subtotal * bill["tax"] + 5_000) // 10_000
    return None if bill_form.errors else bill
