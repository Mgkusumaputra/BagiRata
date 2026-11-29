"""Bind a bounded manual draft and normalize it into a confirmed bill."""

import re
from uuid import uuid4

from django import forms

MAX_PARTICIPANTS = 12
MAX_ITEMS = 40
MAX_AMOUNT = 1_000_000_000
MAX_TOTAL = 42_000_000_000
ID_PATTERN = r"\A[A-Za-z0-9_-]+\Z"
IDR_PATTERN = re.compile(r"(?:Rp ?)?(?:[0-9]+|[0-9]{1,3}(?:\.[0-9]{3})+)")


class RupiahField(forms.CharField):
    def __init__(self, *, limit=MAX_AMOUNT, **kwargs):
        super().__init__(**kwargs)
        self.limit = limit

    def to_python(self, value):
        text = super().to_python(value)
        if not text:
            return None
        if len(text) > 24 or not IDR_PATTERN.fullmatch(text):
            raise forms.ValidationError("Enter whole rupiah, e.g. 16000 or Rp16.000.")
        amount = int(text.removeprefix("Rp").strip().replace(".", ""))
        if amount > self.limit:
            raise forms.ValidationError(
                f"Enter at most Rp{self.limit:,}.".replace(",", ".")
            )
        return amount


class BillForm(forms.Form):
    payer_id = forms.ChoiceField(label="Payer")
    tax = RupiahField(initial=0)
    service_charge = RupiahField(initial=0)
    discount = RupiahField(initial=0)
    printed_subtotal = RupiahField(required=False, limit=MAX_TOTAL)
    printed_total = RupiahField(required=False, limit=MAX_TOTAL)


class ParticipantForm(forms.Form):
    id = forms.RegexField(ID_PATTERN, max_length=64, widget=forms.HiddenInput)
    name = forms.CharField(max_length=100)


class ItemForm(forms.Form):
    id = forms.RegexField(ID_PATTERN, max_length=64, widget=forms.HiddenInput)
    name = forms.CharField(max_length=100)
    quantity = forms.CharField(max_length=30, required=False)
    line_total = RupiahField()
    participant_ids = forms.MultipleChoiceField(label="Assigned participants")

    def __init__(self, *args, choices=(), **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["participant_ids"].choices = choices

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


def build_draft(data=None):
    participants = ParticipantRows(data, prefix="participants")
    bill_form = BillForm(data)
    if data is None:
        items = ItemRows(prefix="items")
        for row in (*participants.forms, *items.forms):
            row.initial["id"] = str(uuid4())
        return {"bill_form": bill_form, "participants": participants, "items": items}

    # Only bounded draft rows can supply labels and choice IDs. Validation still checks every row.
    choices = {}
    for row in participants.forms:
        row_id = row["id"].value() or ""
        if len(row_id) <= 64 and re.fullmatch(ID_PATTERN, row_id):
            label = (row["name"].value() or "").strip()[:100]
            choices[row_id] = label or f"Participant {len(choices) + 1}"
    bill_form.fields["payer_id"].choices = [("", "Choose payer"), *choices.items()]
    items = ItemRows(
        data, prefix="items", form_kwargs={"choices": list(choices.items())}
    )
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
    subtotal = sum(item["line_total"] for item in bill["items"])
    if not subtotal:
        bill_form.add_error(None, "Item subtotal must be positive.")
    if bill["discount"] > subtotal:
        bill_form.add_error("discount", "Discount cannot exceed the item subtotal.")
    total = subtotal + bill["tax"] + bill["service_charge"] - bill["discount"]
    for field, computed in (("printed_subtotal", subtotal), ("printed_total", total)):
        printed = bill[field]
        if printed is not None and printed != computed:
            bill_form.add_error(
                field,
                f"Printed: {printed} IDR; computed: {computed} IDR; "
                f"difference (computed minus printed): {computed - printed:+d} IDR.",
            )
    return None if bill_form.errors else bill
