import re
from datetime import date, datetime
from typing import Any

_PHONE_RE = re.compile(r"(\+?\d[\d\s\-]{6,}\d{4})")
_EMAIL_RE = re.compile(r"([A-Za-z0-9._%+-]+)@([A-Za-z0-9.-]+\.[A-Za-z]{2,})")
_MRN_RE = re.compile(r"\b(MRN\d{4,})\b", re.IGNORECASE)
_AADHAAR_RE = re.compile(r"\b(\d{4}[\s\-]?\d{4}[\s\-]?\d{4})\b")


def mask_phone(phone: str | None) -> str | None:
    if not phone:
        return phone
    digits = re.sub(r"\D", "", phone)
    if len(digits) <= 4:
        return "****"
    prefix = "+" + digits[:2] if phone.strip().startswith("+") and len(digits) > 10 else ""
    return f"{prefix}{'*' * max(4, len(digits) - len(prefix.lstrip('+')) - 4)}{digits[-4:]}"


def mask_email(email: str | None) -> str | None:
    if not email or "@" not in email:
        return email
    local, domain = email.split("@", 1)
    dom_parts = domain.split(".", 1)
    masked_local = f"{local[0]}***" if local else "***"
    masked_dom = f"{dom_parts[0][0]}***" if dom_parts[0] else "***"
    suffix = f".{dom_parts[1]}" if len(dom_parts) > 1 else ""
    return f"{masked_local}@{masked_dom}{suffix}"


def mask_name(name: str | None) -> str | None:
    if not name:
        return name
    parts = name.strip().split()
    return " ".join(f"{p[0]}***" if len(p) > 1 else "*" for p in parts)


def mask_mrn(mrn: str | None) -> str | None:
    if not mrn:
        return mrn
    if len(mrn) <= 4:
        return "MRN****"
    return f"{mrn[:3]}{'*' * max(4, len(mrn) - 7)}{mrn[-4:]}"


def mask_dob(dob: date | datetime | str | None) -> str | None:
    if dob is None:
        return None
    if isinstance(dob, (date, datetime)):
        return f"{dob.year}-**-**"
    s = str(dob)
    return f"{s[:4]}-**-**" if len(s) >= 4 else "****"


def mask_aadhaar(text: str) -> str:
    def _repl(m: re.Match[str]) -> str:
        digits = re.sub(r"\D", "", m.group(1))
        return f"****-****-{digits[-4:]}"

    return _AADHAAR_RE.sub(_repl, text)


def mask_free_text(text: str) -> str:
    text = _EMAIL_RE.sub(lambda m: mask_email(m.group(0)) or "***", text)
    text = _MRN_RE.sub(lambda m: mask_mrn(m.group(1)) or "MRN****", text)
    text = mask_aadhaar(text)
    text = _PHONE_RE.sub(lambda m: mask_phone(m.group(1)) or "******", text)
    return text


_SENSITIVE_KEYS = {
    "phone", "mobile", "email", "first_name", "last_name", "full_name",
    "patient_name", "name", "mrn", "patient_mrn", "dob", "address", "aadhaar",
}


def mask_dict(data: Any) -> Any:
    if isinstance(data, dict):
        out: dict[str, Any] = {}
        for k, v in data.items():
            kl = k.lower()
            if kl in _SENSITIVE_KEYS and v is not None:
                if "phone" in kl or "mobile" in kl:
                    out[k] = mask_phone(str(v))
                elif "email" in kl:
                    out[k] = mask_email(str(v))
                elif "mrn" in kl:
                    out[k] = mask_mrn(str(v))
                elif "dob" in kl:
                    out[k] = mask_dob(str(v))
                elif "address" in kl:
                    out[k] = "***"
                elif "aadhaar" in kl:
                    out[k] = mask_aadhaar(str(v))
                else:
                    out[k] = mask_name(str(v))
            else:
                out[k] = mask_dict(v)
        return out
    if isinstance(data, list):
        return [mask_dict(i) for i in data]
    if isinstance(data, str):
        return mask_free_text(data)
    return data
