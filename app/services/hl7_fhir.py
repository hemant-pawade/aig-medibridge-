import re
import uuid
from typing import Any
from fastapi import HTTPException, status

_SEX_MAP = {"M": "male", "F": "female", "O": "other", "U": "unknown"}
_INTERP_MAP = {
    "N": ("N", "Normal"),
    "H": ("H", "High"),
    "L": ("L", "Low"),
    "C": ("AA", "Critical abnormal"),
}


def _hl7_dt_to_iso(raw: str, seg_label: str) -> str:
    s = raw.strip()
    if not s:
        return ""
    if not re.match(r"^\d{8}(\d{4,6})?$", s):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Invalid HL7 datetime '{s}' in {seg_label}",
        )
    if len(s) == 8:
        return f"{s[0:4]}-{s[4:6]}-{s[6:8]}"
    hh = s[8:10]
    mm = s[10:12]
    ss = s[12:14] if len(s) >= 14 else "00"
    return f"{s[0:4]}-{s[4:6]}-{s[6:8]}T{hh}:{mm}:{ss}Z"


def convert_hl7v2_to_fhir(message: str) -> dict[str, Any]:
    raw_lines = [ln.strip() for ln in re.split(r"\r\n|\r|\n", message.strip()) if ln.strip()]
    if not raw_lines or not raw_lines[0].startswith("MSH|"):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="HL7 message must start with 'MSH|' segment (Segment 1)",
        )

    patient_resource: dict[str, Any] | None = None
    patient_id = f"pat-{uuid.uuid4().hex[:8]}"
    observations: list[dict[str, Any]] = []

    for idx, line in enumerate(raw_lines, start=1):
        fields = line.split("|")
        seg = fields[0]

        if seg == "PID":
            if len(fields) < 6 or not fields[3].strip():
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=f"PID segment (line {idx}) missing required patient identifier PID-3",
                )
            pid3 = fields[3].split("^")[0].strip()
            name_parts = fields[5].split("^") if len(fields) > 5 else []
            family = name_parts[0].strip() if len(name_parts) > 0 else ""
            given = name_parts[1].strip() if len(name_parts) > 1 else ""
            if not family and not given:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=f"PID segment (line {idx}) missing patient name PID-5",
                )
            dob_iso = _hl7_dt_to_iso(fields[7], f"PID-7 (line {idx})") if len(fields) > 7 and fields[7] else None
            sex_code = fields[8].strip().upper() if len(fields) > 8 and fields[8] else "U"
            gender = _SEX_MAP.get(sex_code)
            if not gender:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=f"Invalid sex code '{sex_code}' in PID-8 (line {idx})",
                )
            address_raw = fields[11].replace("^", ", ").strip(", ") if len(fields) > 11 and fields[11] else None
            phone_raw = fields[13].split("^")[0].strip() if len(fields) > 13 and fields[13] else None

            patient_resource = {
                "resourceType": "Patient",
                "id": patient_id,
                "identifier": [{"system": "urn:aig:mrn", "value": pid3}],
                "name": [{"family": family, "given": [given] if given else []}],
                "gender": gender,
            }
            if dob_iso:
                patient_resource["birthDate"] = dob_iso
            if phone_raw:
                patient_resource["telecom"] = [{"system": "phone", "value": phone_raw}]
            if address_raw:
                patient_resource["address"] = [{"text": address_raw}]

        elif seg == "OBX":
            if len(fields) < 6:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=f"OBX segment (line {idx}) incomplete; requires at least OBX-1..OBX-5",
                )
            code_parts = fields[3].split("^")
            obs_code = code_parts[0].strip()
            obs_text = code_parts[1].strip() if len(code_parts) > 1 else obs_code
            obs_sys = code_parts[2].strip() if len(code_parts) > 2 else "LN"
            val_raw = fields[5].strip()
            unit_raw = fields[6].split("^")[0].strip() if len(fields) > 6 else ""
            ref_range = fields[7].strip() if len(fields) > 7 else ""
            flag_raw = fields[8].strip().upper() if len(fields) > 8 and fields[8] else "N"
            eff_dt = _hl7_dt_to_iso(fields[14], f"OBX-14 (line {idx})") if len(fields) > 14 and fields[14] else None

            obs: dict[str, Any] = {
                "resourceType": "Observation",
                "id": f"obs-{len(observations) + 1}",
                "status": "final",
                "code": {"coding": [{"system": obs_sys, "code": obs_code, "display": obs_text}], "text": obs_text},
                "subject": {"reference": f"Patient/{patient_id}"},
            }
            try:
                num_val = float(val_raw)
                obs["valueQuantity"] = {"value": num_val, "unit": unit_raw}
            except ValueError:
                obs["valueString"] = val_raw

            if ref_range:
                obs["referenceRange"] = [{"text": ref_range}]
            interp_code, interp_disp = _INTERP_MAP.get(flag_raw, (flag_raw, flag_raw))
            obs["interpretation"] = [{"coding": [{"code": interp_code, "display": interp_disp}]}]
            if eff_dt:
                obs["effectiveDateTime"] = eff_dt
            observations.append(obs)

    if not patient_resource:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="HL7 message is missing a required PID segment",
        )

    entries = [{"resource": patient_resource}] + [{"resource": o} for o in observations]
    return {
        "resourceType": "Bundle",
        "type": "collection",
        "total": len(entries),
        "entry": entries,
    }


def convert_json_to_fhir(payload: dict[str, Any]) -> dict[str, Any]:
    mrn = str(payload.get("mrn", "")).strip()
    first = str(payload.get("first_name", "")).strip()
    last = str(payload.get("last_name", "")).strip()
    if not mrn or not (first or last):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="JSON payload requires 'mrn' and 'first_name'/'last_name'",
        )
    pid = f"pat-{uuid.uuid4().hex[:8]}"
    patient_res: dict[str, Any] = {
        "resourceType": "Patient",
        "id": pid,
        "identifier": [{"system": "urn:aig:mrn", "value": mrn}],
        "name": [{"family": last, "given": [first] if first else []}],
        "gender": _SEX_MAP.get(str(payload.get("gender", "U")).upper(), str(payload.get("gender", "unknown")).lower()),
    }
    if payload.get("dob"):
        patient_res["birthDate"] = str(payload["dob"])
    if payload.get("phone"):
        patient_res["telecom"] = [{"system": "phone", "value": str(payload["phone"])}]

    entries = [{"resource": patient_res}]
    for idx, obs_in in enumerate(payload.get("observations", []), start=1):
        obs_res: dict[str, Any] = {
            "resourceType": "Observation",
            "id": f"obs-{idx}",
            "status": "final",
            "code": {"coding": [{"code": obs_in.get("code", "UNK"), "display": obs_in.get("name", "Test")}]},
            "subject": {"reference": f"Patient/{pid}"},
        }
        val = obs_in.get("value")
        if isinstance(val, (int, float)):
            obs_res["valueQuantity"] = {"value": val, "unit": obs_in.get("unit", "")}
        else:
            obs_res["valueString"] = str(val)
        entries.append({"resource": obs_res})

    return {"resourceType": "Bundle", "type": "collection", "total": len(entries), "entry": entries}
