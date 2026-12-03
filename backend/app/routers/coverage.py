"""图层覆盖核验 API：覆盖报告、凭据签收/复原、复测任务、边界更正与发布前核对。"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.coverage import (
    CORRECTION_LIST_FIELDS,
    CREDENTIAL_LIST_FIELDS,
    RESURVEY_LIST_FIELDS,
    coverage_service,
)
from app.store import store

router = APIRouter(prefix="/api/coverage", tags=["图层覆盖核验"])


class SignCredentialPayload(BaseModel):
    layer_id: int
    benthos_id: int
    depth: str = Field(description="签收深度区间，如 16-18米")
    reviewer: str
    remark: str = ""


class CorrectionPayload(BaseModel):
    applicant_layer_id: int
    affected_layer_id: int
    disputed_depth: str
    applicant: str
    reason: str = ""


class ReviewPayload(BaseModel):
    approve: bool
    reviewer: str
    opinion: str = ""


class ClaimPayload(BaseModel):
    surveyor: str


class CompleteResurveyPayload(BaseModel):
    benthos_id: int


def _rows(module: str, fields: list[str]) -> dict[str, Any]:
    rows = store.rows(module)
    return {
        "items": rows,
        "total": len(rows),
        "fields": fields,
    }


@router.get("/layers/{layer_id}/report")
def coverage_report(layer_id: int) -> dict[str, Any]:
    try:
        return coverage_service.coverage_report(layer_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/layers/{layer_id}/readiness")
def publication_readiness(layer_id: int) -> dict[str, Any]:
    try:
        return coverage_service.publication_readiness(layer_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/layers/{layer_id}/conflicts")
def boundary_conflicts(layer_id: int) -> dict[str, Any]:
    try:
        return {"layer_id": layer_id, "conflicts": coverage_service.boundary_conflicts(layer_id)}
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.post("/credentials")
def sign_credential(payload: SignCredentialPayload) -> dict[str, Any]:
    entry, message = coverage_service.sign_credential(
        layer_id=payload.layer_id,
        benthos_id=payload.benthos_id,
        depth_text=payload.depth,
        reviewer=payload.reviewer,
        remark=payload.remark,
    )
    return {"ok": entry is not None, "message": message, "entry": entry}


@router.get("/credentials")
def list_credentials() -> dict[str, Any]:
    return _rows("coverage_credential", CREDENTIAL_LIST_FIELDS)


@router.get("/credentials/{credential_id}/restore")
def restore_credential(credential_id: int) -> dict[str, Any]:
    try:
        return coverage_service.restore_credential(credential_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.post("/layers/{layer_id}/resurveys")
def issue_resurveys(layer_id: int) -> dict[str, Any]:
    try:
        entries, message = coverage_service.issue_resurveys(layer_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"ok": True, "message": message, "items": entries}


@router.get("/resurveys")
def list_resurveys() -> dict[str, Any]:
    return _rows("resurvey_task", RESURVEY_LIST_FIELDS)


@router.post("/resurveys/{task_id}/claim")
def claim_resurvey(task_id: int, payload: ClaimPayload) -> dict[str, Any]:
    entry, message = coverage_service.claim_resurvey(task_id, payload.surveyor)
    return {"ok": entry is not None, "message": message, "entry": entry}


@router.post("/resurveys/{task_id}/complete")
def complete_resurvey(task_id: int, payload: CompleteResurveyPayload) -> dict[str, Any]:
    entry, message = coverage_service.complete_resurvey(task_id, payload.benthos_id)
    return {"ok": entry is not None, "message": message, "entry": entry}


@router.post("/boundary-corrections")
def apply_correction(payload: CorrectionPayload) -> dict[str, Any]:
    entry, message = coverage_service.apply_boundary_correction(
        applicant_layer_id=payload.applicant_layer_id,
        affected_layer_id=payload.affected_layer_id,
        disputed_text=payload.disputed_depth,
        applicant=payload.applicant,
        reason=payload.reason,
    )
    return {"ok": entry is not None, "message": message, "entry": entry}


@router.get("/boundary-corrections")
def list_corrections() -> dict[str, Any]:
    return _rows("boundary_correction", CORRECTION_LIST_FIELDS)


@router.post("/boundary-corrections/{correction_id}/review")
def review_correction(correction_id: int, payload: ReviewPayload) -> dict[str, Any]:
    entry, message = coverage_service.review_boundary_correction(
        correction_id,
        approve=payload.approve,
        reviewer=payload.reviewer,
        opinion=payload.opinion,
    )
    return {"ok": entry is not None, "message": message, "entry": entry}
