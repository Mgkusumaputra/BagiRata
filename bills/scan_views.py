"""Upload validation, scanner settings, and request-scoped scan review."""

import os
from io import BytesIO

from django import forms
from django.core import signing
from django.shortcuts import render
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt, csrf_protect
from django.views.decorators.http import require_POST
from PIL import Image

from .forms import build_draft, participant_rows
from .receipt_reader import ReceiptReadError, read_receipt

MAX_IMAGE_BYTES = 5 * 1024 * 1024
MAX_IMAGE_PIXELS = 20_000_000
MAX_MULTIPART_BYTES = MAX_IMAGE_BYTES + 64 * 1024
MIME_TYPES = {"JPEG": "image/jpeg", "PNG": "image/png"}
NEEDS_REVIEW_SALT = "bills.scan-review"


def scan_config():
    if os.environ.get("RECEIPT_SCAN_ENABLED") != "1":
        return None, None
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    model = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite").strip()
    timeout = os.environ.get("RECEIPT_TIMEOUT_SECONDS", "12")
    if not api_key:
        return (
            None,
            "Receipt scanning is enabled, but GEMINI_API_KEY is missing or blank.",
        )
    if not model:
        return None, "Receipt scanning is enabled, but GEMINI_MODEL is blank."
    if not (
        timeout.isascii()
        and timeout.isdecimal()
        and len(timeout) <= 2
        and 1 <= int(timeout) <= 60
    ):
        return (
            None,
            "Receipt scanning requires RECEIPT_TIMEOUT_SECONDS to be a whole number from 1 to 60.",
        )
    return {"api_key": api_key, "model": model, "timeout_seconds": int(timeout)}, None


class ScanReviewForm(forms.Form):
    token = forms.CharField(widget=forms.HiddenInput, max_length=512)
    reviewed = forms.BooleanField(
        label="I checked the receipt values and corrected any errors."
    )

    def __init__(self, *args, require_confirmation=True, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["reviewed"].required = require_confirmation
        self.printed_amounts = {}

    def clean_token(self):
        token = self.cleaned_data["token"]
        try:
            self.printed_amounts = signing.loads(token, salt=NEEDS_REVIEW_SALT)
        except signing.BadSignature:
            raise forms.ValidationError(
                "Scan review was lost. Start a new scan or enter the bill manually."
            ) from None
        return token


def scan_comparisons(printed_amounts, settlement=None):
    comparisons = []
    for field, label in (("subtotal", "Subtotal"), ("total", "Grand total")):
        printed = printed_amounts.get(field)
        if printed is None:
            continue
        computed = getattr(settlement, field, None)
        comparisons.append(
            {
                "label": label,
                "printed": "Rp" + f"{printed:,}".replace(",", "."),
                "computed": None
                if computed is None
                else "Rp" + f"{computed:,}".replace(",", "."),
                "mismatch": computed is not None and computed != printed,
            }
        )
    return comparisons


def scan_editor(participants, config, *, error=None):
    return {
        **build_draft(participants),
        "scan_available": config is not None,
        "scan_error": error,
    }


def editor_from_post(data, *, require_review=True):
    participants = participant_rows(data)
    has_scan = "scan-token" in data or "scan-reviewed" in data
    draft = build_draft(participants, data, scan_review=has_scan)
    if has_scan:
        form = ScanReviewForm(data, prefix="scan", require_confirmation=require_review)
        form.is_valid()
        draft["scan_form"] = form
        draft["scan_comparisons"] = scan_comparisons(form.printed_amounts)
    return draft


def validated_image(files):
    receipts = files.getlist("receipt")
    if len(receipts) != 1 or set(files) != {"receipt"}:
        raise ReceiptReadError("Upload exactly one JPG or PNG receipt.")
    file = receipts[0]
    if not 0 < file.size <= MAX_IMAGE_BYTES:
        raise ReceiptReadError("The receipt must be no larger than 5 MiB.")
    data = file.read(MAX_IMAGE_BYTES + 1)
    if not 0 < len(data) <= MAX_IMAGE_BYTES:
        raise ReceiptReadError("The receipt must be no larger than 5 MiB.")
    try:
        with Image.open(BytesIO(data), formats=list(MIME_TYPES)) as image:
            if image.width * image.height > MAX_IMAGE_PIXELS:
                raise ReceiptReadError(
                    "The receipt must be no larger than 20 megapixels."
                )
            if getattr(image, "is_animated", False):
                raise ReceiptReadError("Upload a single still image.")
            mime_type = MIME_TYPES[image.format]
            image.verify()
        with Image.open(BytesIO(data), formats=list(MIME_TYPES)) as image:
            image.load()
    except OSError, ValueError, SyntaxError, Image.DecompressionBombError:
        raise ReceiptReadError(
            "The receipt is not a readable JPG or PNG image."
        ) from None
    return data, mime_type


@csrf_protect
def read_upload(request):
    participants = participant_rows(request.POST)
    if not participants.is_valid():
        return render(
            request, "bills/harness/participants.html", {"participants": participants}
        )

    config, setup_error = scan_config()
    try:
        if config is None:
            raise ReceiptReadError(
                setup_error or "Receipt scanning is disabled. Enter the bill manually."
            )
        data, mime_type = validated_image(request.FILES)
        scan = read_receipt(data, mime_type, **config)
    except ReceiptReadError as error:
        draft = scan_editor(participants, config, error=str(error))
    else:
        printed = {"subtotal": scan.printed_subtotal, "total": scan.printed_total}
        token = signing.dumps(printed, salt=NEEDS_REVIEW_SALT)
        draft = build_draft(participants, scan_review=True, scan=scan)
        draft["scan_form"] = ScanReviewForm(initial={"token": token}, prefix="scan")
        draft["scan_comparisons"] = scan_comparisons(printed)
    return render(request, "bills/harness/editor.html", draft)


@require_POST
@never_cache
@csrf_exempt
def scan(request):
    # Check the envelope before CSRF reads multipart data; read_upload enforces CSRF.
    length = request.META.get("CONTENT_LENGTH") or ""
    if not (length.isascii() and length.isdecimal() and len(length) <= 10):
        return render(
            request,
            "bills/harness/index.html",
            {
                "scan_error": "The upload size was not supplied. Start again or enter manually.",
            },
            status=400,
        )
    if int(length) > MAX_MULTIPART_BYTES:
        return render(
            request,
            "bills/harness/index.html",
            {
                "scan_error": "The receipt upload is too large. Start again with an image up to 5 MiB.",
            },
            status=413,
        )
    return read_upload(request)
