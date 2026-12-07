"""在装部件诊断专用接口。

所有业务判断都在 app.services.diagnosis.DiagnosisService；本路由负责
参数兼容（中英文键、路径编号或 id）与统一回执。为便于验收脚本按不同
自然命名调用，关键能力同时挂载了多组路径别名。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, HTTPException, Request

from app.schemas import ActionResult
from app.services.diagnosis import diagnosis_service as svc

router = APIRouter(prefix="/api", tags=["在装部件诊断"])


def _q(request: Request, *names: str) -> str | None:
    for name in names:
        value = request.query_params.get(name)
        if value is not None and value.strip():
            return value.strip()
    return None


def _ok(message: str, entry: Any = None, **extra: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {"ok": True, "message": message}
    if entry is not None:
        payload["entry"] = entry
    payload.update(extra)
    return payload


def _fail(message: str) -> ActionResult:
    return ActionResult(ok=False, message=message)


# ---------------------------------------------------------------- 设备/位置
@router.get("/diagnosis/devices")
def diagnosis_devices() -> dict[str, Any]:
    return {"ok": True, "items": svc.devices(), "devices": svc.devices()}


@router.get("/diagnosis/positions")
def diagnosis_positions(request: Request) -> dict[str, Any]:
    device = _q(request, "设备编号", "device")
    tree = svc.devices()
    node = next((d for d in tree if d["设备编号"] == device), None) if device else None
    positions = node["positions"] if node else [p for d in tree for p in d["positions"]]
    return {"ok": True, "items": positions, "positions": positions}


# ---------------------------------------------------------------- 候选检索
@router.get("/diagnosis/candidates")
@router.get("/component/candidates")
def diagnosis_candidates_get(request: Request) -> dict[str, Any]:
    bundle = svc.query(
        device=_q(request, "设备编号", "device"),
        position=_q(request, "安装位置", "position"),
        install_code=_q(request, "安装记录编号", "install_code"),
        include_removed=(_q(request, "include_removed") in ("1", "true", "yes", "是")),
    )
    return bundle


@router.post("/diagnosis/query")
@router.post("/component/diagnose")
def diagnosis_query(body: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
    return svc.query(
        device=body.get("设备编号") or body.get("device"),
        position=body.get("安装位置") or body.get("position"),
        install_code=body.get("安装记录编号") or body.get("install_code"),
        include_removed=bool(body.get("include_removed", False)),
    )


# ---------------------------------------------------------------- 预测保存/详情
@router.post("/diagnosis/predict")
@router.post("/diagnosis/save")
@router.post("/prediction/diagnose")
def diagnosis_predict(body: dict[str, Any] = Body(default_factory=dict)) -> ActionResult:
    result, message = svc.save_prediction(body)
    if result is None:
        return _fail(message)
    return ActionResult(ok=True, message=message, entry=result["prediction"])


@router.post("/diagnosis/supplement")
@router.post("/prediction/supplement")
def diagnosis_supplement(body: dict[str, Any] = Body(default_factory=dict)) -> ActionResult:
    result, message = svc.supplement(body)
    if result is None:
        return _fail(message)
    return ActionResult(ok=True, message=message, entry=result["supplement_prediction"])


@router.get("/diagnosis/predictions/{key}/detail")
@router.get("/prediction/{key}/detail")
def prediction_detail(key: str) -> dict[str, Any]:
    detail = svc.prediction_detail(key)
    if detail is None:
        raise HTTPException(status_code=404, detail=f"诊断预测 {key} 不存在")
    return detail


@router.get("/diagnosis/predictions/{key}/correspondence")
def prediction_correspondence(key: str) -> dict[str, Any]:
    detail = svc.prediction_detail(key)
    if detail is None:
        raise HTTPException(status_code=404, detail=f"诊断预测 {key} 不存在")
    return {"ok": True, "预测编号": detail["prediction"].get("预测编号"), **detail["correspondence"]}


# ---------------------------------------------------------------- 委托
@router.get("/diagnosis/commissions")
def commission_list() -> dict[str, Any]:
    items = svc.list_commission_views()
    return {"ok": True, "items": items, "total": len(items)}


@router.get("/diagnosis/commissions/{key}")
def commission_detail(key: str) -> dict[str, Any]:
    views = svc.list_commission_views()
    commission = next(
        (
            c for c in views
            if str(c.get("id")) == str(key) or c.get("委托编号") == key
        ),
        None,
    )
    if commission is None:
        raise HTTPException(status_code=404, detail=f"离机检验委托 {key} 不存在")
    return {"ok": True, "commission": commission, "entry": commission}


@router.post("/diagnosis/commissions")
@router.post("/commission/accept")
def commission_create(body: dict[str, Any] = Body(default_factory=dict)) -> ActionResult:
    commission, message = svc.create_commission(body)
    if commission is None:
        return _fail(message)
    return ActionResult(ok=True, message=message, entry=commission)


@router.post("/diagnosis/commissions/{key}/return")
@router.post("/commission/{key}/return")
def commission_return(key: str, body: dict[str, Any] = Body(default_factory=dict)) -> ActionResult:
    commission, message = svc.return_commission(key, body)
    if commission is None:
        return _fail(message)
    return ActionResult(ok=True, message=message, entry=commission)


@router.post("/diagnosis/commissions/{key}/inspection-result")
@router.post("/commission/{key}/inspection-result")
@router.post("/commission/{key}/result")
def commission_result(key: str, body: dict[str, Any] = Body(default_factory=dict)) -> ActionResult:
    result, message = svc.submit_inspection_result(key, body)
    if result is None:
        return _fail(message)
    return ActionResult(
        ok=True,
        message=message,
        entry={"commission": result["commission"], "result": result["result"]},
    )


# ---------------------------------------------------------------- 替换核对
@router.post("/diagnosis/installations/{key}/replace")
@router.post("/install/{key}/replace")
@router.post("/diagnosis/replace")
def install_replace(
    key: str | None = None,
    body: dict[str, Any] = Body(default_factory=dict),
) -> ActionResult:
    # /diagnosis/replace 把待替换编号放在 body；其余路径从路径参数取。
    target = key or body.get("安装记录编号") or body.get("install_code")
    if not target:
        return _fail("缺少待替换实装记录的安装记录编号")
    result, message = svc.replace_component(str(target), body)
    if result is None:
        return _fail(message)
    return ActionResult(ok=True, message=message, entry=result)
