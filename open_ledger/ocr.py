"""Vendor-invoice OCR capture.

Engine strategy (pluggable, best available wins):
1. LightOnOCR-2-1B via Hugging Face Transformers — a 1B-parameter,
   Apache-2.0, end-to-end OCR model; state of the art on OlmOCR-Bench
   in its class and feasible on CPU for low throughput. Model weights
   (~2 GB) download from Hugging Face on first use, only when the user
   opts in:  pip install "open-ledger-toolkit[ocr]"
2. Tesseract, if the `tesseract` binary is installed.
3. Plain-text / PDF-text fallback for digital invoices.

Whatever the engine, the extracted text goes through the same invoice
field parser (GSTIN, invoice number/date, taxable value, CGST/SGST/
IGST, total) with validation: totals must reconcile within tolerance
and duplicates are blocked by the subledger before anything posts.
Low-confidence captures are flagged for human review — automation
drafts the entry, it does not silently post doubtful data.
"""

from __future__ import annotations

import re
import shutil
import subprocess
from datetime import date
from decimal import Decimal
from pathlib import Path

from .core import ZERO, money
from .importers import parse_date
from .subledger import Invoice, InvoiceLine, Party, Subledger, validate_gstin

LIGHTON_MODEL = "lightonai/LightOnOCR-2-1B"

GSTIN_RE = re.compile(r"\b[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]\b")
AMOUNT = r"(?:₹|Rs\.?|INR)?\s*([0-9][0-9,]*(?:\.[0-9]{1,2})?)"


def ocr_image_lighton(path: Path) -> str:
    """LightOnOCR-2 via Transformers. Raises with install guidance if
    the optional dependencies are missing."""
    try:
        import torch  # noqa: F401
        from PIL import Image
        from transformers import AutoModelForImageTextToText, AutoProcessor
    except ImportError as error:
        raise RuntimeError(
            "LightOnOCR-2 needs optional dependencies. Install with: "
            'pip install "open-ledger-toolkit[ocr]" '
            "(downloads transformers, torch, pillow; model weights "
            f"{LIGHTON_MODEL} download on first use)."
        ) from error
    processor = AutoProcessor.from_pretrained(LIGHTON_MODEL)
    model = AutoModelForImageTextToText.from_pretrained(
        LIGHTON_MODEL, torch_dtype="auto")
    image = Image.open(path).convert("RGB")
    inputs = processor(images=image, text="Transcribe this document.",
                       return_tensors="pt")
    output = model.generate(**inputs, max_new_tokens=2048)
    return processor.batch_decode(output, skip_special_tokens=True)[0]


def ocr_image_tesseract(path: Path) -> str:
    if not shutil.which("tesseract"):
        raise RuntimeError(
            "Tesseract is not installed. Install it (Windows: UB-Mannheim "
            "build; macOS: brew install tesseract; Ubuntu: sudo apt "
            "install tesseract-ocr) or use the LightOnOCR-2 engine.")
    result = subprocess.run(
        ["tesseract", str(path), "stdout", "--psm", "6"],
        capture_output=True, text=True, timeout=120, check=False)
    if result.returncode != 0:
        raise RuntimeError(f"Tesseract failed: {result.stderr.strip()}")
    return result.stdout


def extract_text(path: Path, engine: str = "auto") -> dict:
    """Return {text, engine}. Digital text/PDF-text files are read
    directly; images go through the chosen OCR engine."""
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix in (".txt", ".md", ".csv"):
        return {"text": path.read_text(encoding="utf-8-sig",
                                       errors="replace"),
                "engine": "text"}
    if engine == "lighton":
        return {"text": ocr_image_lighton(path), "engine": "lightonocr-2"}
    if engine == "tesseract":
        return {"text": ocr_image_tesseract(path), "engine": "tesseract"}
    # auto: prefer LightOnOCR-2 when its dependencies exist, else Tesseract.
    try:
        return {"text": ocr_image_lighton(path), "engine": "lightonocr-2"}
    except RuntimeError:
        return {"text": ocr_image_tesseract(path), "engine": "tesseract"}


def _find_amount(text: str, labels: list[str]) -> Decimal | None:
    for label in labels:
        pattern = re.compile(
            label + r"(?:\s*@?\s*[0-9]+(?:\.[0-9]+)?\s*%)?"
            r"[^0-9₹]{0,24}" + AMOUNT, re.IGNORECASE)
        match = pattern.search(text)
        if match:
            return money(match.group(1))
    return None


def parse_invoice_text(text: str) -> dict:
    """Extract structured fields from OCR/invoice text with a
    confidence score and a list of validation warnings."""
    warnings: list[str] = []
    gstins = GSTIN_RE.findall(text.upper())
    vendor_gstin = gstins[0] if gstins else ""
    if not vendor_gstin:
        warnings.append("Vendor GSTIN not found.")

    number_match = re.search(
        r"(?:invoice\s*(?:no\.?|number|#)|inv\.?\s*no\.?|bill\s*no\.?)"
        r"\s*[:\-]?\s*([A-Z0-9][A-Z0-9/\-]{2,})",
        text, re.IGNORECASE)
    invoice_number = number_match.group(1).strip() if number_match else ""
    if not invoice_number:
        warnings.append("Invoice number not found.")

    invoice_date = None
    date_match = re.search(
        r"(?:invoice\s*date|date)\s*[:\-]?\s*"
        r"([0-9]{1,2}[/\- ][A-Za-z0-9]{2,9}[/\- ][0-9]{2,4}|"
        r"[0-9]{4}-[0-9]{2}-[0-9]{2})",
        text, re.IGNORECASE)
    if date_match:
        try:
            invoice_date = parse_date(date_match.group(1))
        except ValueError:
            warnings.append(f"Unparsed date: {date_match.group(1)}")
    if invoice_date is None:
        warnings.append("Invoice date not found; today will be used.")

    taxable = _find_amount(text, [
        r"taxable\s*(?:value|amount)", r"sub\s*-?\s*total",
        r"amount\s*before\s*tax", r"net\s*amount"])
    cgst = _find_amount(text, [r"\bcgst\b"]) or ZERO
    sgst = _find_amount(text, [r"\bsgst\b", r"\butgst\b"]) or ZERO
    igst = _find_amount(text, [r"\bigst\b"]) or ZERO
    total = _find_amount(text, [
        r"grand\s*total", r"total\s*(?:payable|amount|invoice)",
        r"amount\s*payable", r"\btotal\b"])
    tax = cgst + sgst + igst
    if taxable is None and total is not None and tax:
        taxable = total - tax
    if total is None and taxable is not None:
        total = taxable + tax
    if taxable is None or total is None:
        warnings.append("Taxable value / total could not be determined.")
    elif abs((taxable + tax) - total) > Decimal("1.00"):
        warnings.append(
            f"Amounts do not reconcile: taxable {taxable} + tax {tax} "
            f"!= total {total}. Review before posting.")

    # Vendor name: first non-empty line that is not a heading.
    vendor_name = ""
    for line in text.splitlines():
        cleaned = line.strip(" #*")
        if len(cleaned) >= 3 and not re.search(
                r"tax invoice|invoice|gstin|original", cleaned,
                re.IGNORECASE):
            vendor_name = cleaned[:80]
            break

    fields_found = sum(bool(value) for value in (
        vendor_gstin, invoice_number, invoice_date, taxable, total))
    confidence = round(fields_found / 5 * 100)
    if warnings and confidence > 60:
        confidence = 60
    return {
        "vendor_name": vendor_name,
        "vendor_gstin": vendor_gstin,
        "invoice_number": invoice_number,
        "invoice_date": invoice_date,
        "taxable_value": taxable,
        "cgst": cgst, "sgst": sgst, "igst": igst,
        "tax_amount": tax,
        "total": total,
        "confidence_percent": confidence,
        "warnings": warnings,
        "needs_review": bool(warnings) or confidence < 80,
    }


def capture_vendor_invoice(
    subledger: Subledger,
    text: str,
    expense_description: str = "Purchases / expenses",
    auto_create_vendor: bool = True,
    buyer_state: str = "",
) -> dict:
    """Parse invoice text, resolve/create the vendor in the master,
    register the purchase invoice in the subledger, and draft the
    journal entry. Returns the invoice, journal, and parse report.
    The caller decides whether to post the journal into the ledger —
    needs_review captures should be approved by a human first."""
    parsed = parse_invoice_text(text)
    if parsed["taxable_value"] is None or parsed["total"] is None:
        raise ValueError(
            "Could not capture invoice amounts. Warnings: "
            + "; ".join(parsed["warnings"]))
    party = None
    if parsed["vendor_gstin"]:
        party = subledger.find_party_by_gstin(parsed["vendor_gstin"])
    if party is None and parsed["vendor_name"]:
        party = subledger.find_party_by_name(parsed["vendor_name"])
    created_vendor = False
    if party is None:
        if not auto_create_vendor:
            raise ValueError("Vendor not in master and auto-create is off.")
        party = subledger.create_party(
            parsed["vendor_name"] or "Unknown vendor", "vendor",
            gstin=parsed["vendor_gstin"]
            if validate_gstin(parsed["vendor_gstin"]) else "")
        created_vendor = True

    taxable = parsed["taxable_value"]
    gst_rate = (parsed["tax_amount"] / taxable * 100) if taxable else ZERO
    # Keep a clean 18.00 when it reproduces the printed tax exactly;
    # otherwise keep the precision, or large invoices drift by rupees.
    rounded_rate = round(gst_rate, 2)
    if money(taxable * rounded_rate / 100) != parsed["tax_amount"]:
        rounded_rate = round(gst_rate, 10)
    # The invoice itself says whether the supply is inter-state (IGST).
    seller_state, supply_state = party.state_code, party.state_code
    if parsed["igst"]:
        supply_state = buyer_state or "own"
        if seller_state in ("", supply_state):
            seller_state = "other"
    invoice = Invoice(
        invoice_id=f"PI-OCR-{party.party_id}-"
                   f"{parsed['invoice_number'] or 'UNKNOWN'}",
        party_id=party.party_id,
        invoice_type="purchase",
        invoice_number=parsed["invoice_number"] or "UNKNOWN",
        invoice_date=parsed["invoice_date"] or date.today(),
        lines=[InvoiceLine(
            description=expense_description,
            quantity=Decimal("1"),
            rate=taxable,
            gst_rate_percent=rounded_rate,
        )],
        seller_state=seller_state,
        place_of_supply_state=supply_state,
        source="ocr",
        narration=f"OCR capture, confidence "
                  f"{parsed['confidence_percent']}%",
    )
    subledger.add_invoice(invoice)  # duplicate check happens here
    journal = subledger.invoice_journal(invoice)
    return {
        "party": party,
        "created_vendor": created_vendor,
        "invoice": invoice,
        "journal": journal,
        "parse": parsed,
    }


def _drop_unposted_capture(store, subledger: Subledger, text: str) -> None:
    """Version 1.6.0 saved flagged invoices without their journal, which
    then blocked re-capture as duplicates. Forget such a leftover."""
    parsed = parse_invoice_text(text)
    vendor = (subledger.find_party_by_gstin(parsed["vendor_gstin"])
              or subledger.find_party_by_name(parsed["vendor_name"]))
    # 1.6.0 ids had no vendor part.
    invoice = subledger.invoices.get(f"PI-OCR-{parsed['invoice_number']}")
    if (vendor and invoice and invoice.party_id == vendor.party_id
            and not invoice.amount_paid
            and not any(row["entry_id"] == f"JE-{invoice.invoice_id}"
                        for row in store.data["journal"])):
        del subledger.invoices[invoice.invoice_id]


def capture_and_post(store, text: str, force: bool = False) -> dict:
    """Capture an invoice into the store: the invoice and its journal are
    saved together or not at all. A capture needing review is only
    previewed unless force is True. Adds "posted" to the result."""
    subledger = store.subledger()
    _drop_unposted_capture(store, subledger, text)
    result = capture_vendor_invoice(
        subledger, text,
        buyer_state=store.settings.get("company_state", ""))
    result["posted"] = force or not result["parse"]["needs_review"]
    if result["posted"]:
        store.post_journal(result["journal"], subledger=subledger,
                           invoice_id=result["invoice"].invoice_id)
    return result
