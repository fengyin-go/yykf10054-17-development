"""在装部件诊断领域服务。

把“按设备+安装位置检索实装部件 -> 真实故障得分与判定依据 -> 持久化疑似部件预测 ->
受理离机检验委托 -> 登记部件替换并核对委托去向 -> 按实际检验对象办理结果”这条
业务链集中在服务层，路由只做参数搬运。
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from app.diagnosis_engine import (
    HIT_SCORE,
    classify_model,
    score_install,
)
from app.store import store

ACTIVE_COMMISSION_STATUSES = {"已受理", "待执行", "检验中"}
FINISHED_COMMISSION_STATUSES = {"已完成", "已取消"}
RETURNED_STATUS = "已退回"


def now_text() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def today_compact() -> str:
    return datetime.now().strftime("%Y%m%d")


def pick(payload: dict[str, Any], *keys: str, default: Any = None) -> Any:
    """按中英文字段名依次取第一个非空值。"""
    if not isinstance(payload, dict):
        return default
    for key in keys:
        value = payload.get(key)
        if value is not None and value != "":
            return value
    return default


def resolve_row(rows: list[dict[str, Any]], key: Any, code_fields: tuple[str, ...] = ("编号",)) -> dict[str, Any] | None:
    """按整数 id 或任意业务编号字段定位记录。"""
    if key is None:
        return None
    text = str(key).strip()
    if text == "":
        return None
    for row in rows:
        if str(row.get("id")) == text:
            return row
    for row in rows:
        for field, value in row.items():
            if field.endswith(code_fields) and value is not None and str(value) == text:
                return row
    return None


def next_code(rows: list[dict[str, Any]], field: str, prefix: str, date_part: str | None = None) -> str:
    """生成 ``prefix-YYYYMMDD-NN`` 形式且不与现有编号冲突的业务编号。"""
    date_part = date_part or today_compact()
    head = f"{prefix}-{date_part}-"
    seq = 0
    for row in rows:
        code = str(row.get(field) or "")
        if code.startswith(head):
            tail = code[len(head):]
            if tail.isdigit():
                seq = max(seq, int(tail))
    # 同时兼容历史编号里日期段不同但前缀相同的情况，避免同秒并发撞号。
    existing = {str(r.get(field) or "") for r in rows}
    candidate = f"{head}{seq + 1:02d}"
    bump = seq + 1
    while candidate in existing:
        bump += 1
        candidate = f"{head}{bump:02d}"
    return candidate


def next_id(rows: list[dict[str, Any]]) -> int:
    return max((int(row.get("id", 0)) for row in rows), default=0) + 1


class DiagnosisService:
    # ================================================================ 检索
    def devices(self) -> list[dict[str, Any]]:
        """汇总存在实装记录的设备及其安装位置（定位部件的入口）。"""
        installs = store.rows("install")
        device_rows = {str(d.get("设备编号")): d for d in store.rows("device")}
        tree: dict[str, dict[str, Any]] = {}
        for ins in installs:
            code = str(ins.get("设备编号") or "")
            if not code:
                continue
            node = tree.setdefault(
                code,
                {
                    "设备编号": code,
                    "device": code,
                    "设备名称": ins.get("设备名称")
                    or device_rows.get(code, {}).get("设备名称")
                    or code,
                    "设备类型": device_rows.get(code, {}).get("设备类型", ""),
                    "positions": {},
                },
            )
            pos = str(ins.get("安装位置") or "未登记位置")
            pos_node = node["positions"].setdefault(
                pos,
                {"安装位置": pos, "position": pos, "install_codes": [], "在装数": 0},
            )
            pos_node["install_codes"].append(ins.get("安装记录编号"))
            if ins.get("status") == "在装":
                pos_node["在装数"] += 1
        result = []
        for node in tree.values():
            positions = [
                {
                    "安装位置": p["安装位置"],
                    "position": p["position"],
                    "install_codes": p["install_codes"],
                    "在装数": p["在装数"],
                }
                for p in node["positions"].values()
            ]
            node["安装位置列表"] = [p["安装位置"] for p in positions]
            node["positions"] = positions
            result.append(node)
        result.sort(key=lambda d: d["设备编号"])
        return result

    def _candidate(self, install: dict[str, Any], score: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": install.get("id"),
            "安装记录编号": install.get("安装记录编号"),
            "install_code": install.get("安装记录编号"),
            "部件编号": install.get("部件编号"),
            "component_code": install.get("部件编号"),
            "部件名称": install.get("部件名称"),
            "部件类别": install.get("部件类别"),
            "型号": install.get("型号"),
            "model": install.get("型号"),
            "部件实例号": install.get("部件实例号"),
            "serial": install.get("部件实例号"),
            "设备编号": install.get("设备编号"),
            "device": install.get("设备编号"),
            "设备名称": install.get("设备名称"),
            "安装位置": install.get("安装位置"),
            "position": install.get("安装位置"),
            "失效类别": install.get("失效类别"),
            "failure_category": install.get("失效类别"),
            "安装状态": install.get("status"),
            "status": install.get("status"),
            "故障得分": score.get("故障得分", 0.0),
            "score": score.get("故障得分", 0.0),
            "得分等级": score.get("得分等级", "无"),
            "命中": bool(score.get("命中")),
            "hit": bool(score.get("命中")),
            "画像类别": score.get("画像类别"),
            "评分说明": score.get("评分说明"),
            "证据": score.get("证据", []),
            "evidence": score.get("证据", []),
            "判定依据": score.get("判定依据", []),
            "basis": score.get("判定依据", []),
            "使用测点": score.get("使用测点", []),
        }

    def _correspondence(self, candidates: list[dict[str, Any]], points: list[dict[str, Any]]) -> dict[str, Any]:
        pmap = {str(p.get("测点编号")): p for p in points}
        checks: list[dict[str, Any]] = []
        for cand in candidates:
            for ev in cand.get("证据", []):
                pid = str(ev.get("测点编号") or "")
                point = pmap.get(pid)
                match = bool(
                    point
                    and str(point.get("设备编号") or "") == str(cand.get("设备编号") or "")
                    and str(point.get("安装位置") or "") == str(cand.get("安装位置") or "")
                )
                checks.append(
                    {
                        "安装记录编号": cand.get("安装记录编号"),
                        "测点编号": pid,
                        "测点名称": ev.get("测点名称") or (point or {}).get("测点名称"),
                        "实装设备": cand.get("设备编号"),
                        "测点设备": (point or {}).get("设备编号"),
                        "实装位置": cand.get("安装位置"),
                        "测点位置": (point or {}).get("安装位置"),
                        "匹配": match,
                    }
                )
        ok = all(item["匹配"] for item in checks)
        return {
            "checks": checks,
            "ok": ok,
            "对应条数": len(checks),
            "说明": (
                "分类使用的测点与候选部件实装记录的设备、安装位置全部对应"
                if ok
                else "存在测点与实装记录设备/位置不一致，该依据不能用于此部件"
            ),
        }

    def query(
        self,
        *,
        device: str | None = None,
        position: str | None = None,
        install_code: str | None = None,
        include_removed: bool = False,
    ) -> dict[str, Any]:
        """按设备/位置（或指定实装记录）诊断在装部件，返回模型故障与得分候选。"""
        installs = store.rows("install")
        points = store.rows("measure_point")
        samples = store.rows("sample")
        predictions = store.rows("prediction")

        if install_code:
            target = resolve_row(installs, install_code)
            targets = [target] if target else []
            device = device or (target or {}).get("设备编号")
            position = position or (target or {}).get("安装位置")
        else:
            targets = []
            for ins in installs:
                if device and str(ins.get("设备编号") or "") != str(device):
                    continue
                if position and str(ins.get("安装位置") or "") != str(position):
                    continue
                if not include_removed and ins.get("status") != "在装":
                    continue
                targets.append(ins)

        ranked: list[dict[str, Any]] = []
        all_used_point_ids: list[str] = []
        scope_samples: list[dict[str, Any]] = []
        for ins in targets:
            code = str(ins.get("安装记录编号"))
            ins_samples = [s for s in samples if str(s.get("安装记录编号") or "") == code]
            scope_samples.extend(ins_samples)
            score = score_install(ins, ins_samples, points)
            cand = self._candidate(ins, score)
            ranked.append(cand)
            for pid in cand["使用测点"]:
                if pid not in all_used_point_ids:
                    all_used_point_ids.append(pid)
        ranked.sort(key=lambda c: c["故障得分"], reverse=True)
        candidates = [c for c in ranked if c["命中"]]
        suggestions = [self._suggestion(c) for c in candidates]

        model_fault = classify_model(scope_samples, points)
        point_views = [
            {k: p.get(k) for k in (
                "测点编号", "测点名称", "设备编号", "安装位置", "测点类型",
                "测量方向", "传感器编号", "关注特征", "对应安装记录编号", "status",
            )}
            for p in points if str(p.get("测点编号")) in set(all_used_point_ids)
        ]
        correspondence = self._correspondence(ranked, points)

        # 最近一次同设备/位置的已保存模型故障，保证未命中时“原模型故障仍可查询”。
        historical = None
        for pred in reversed(predictions):
            cond = pred.get("查询条件") or {}
            p_device = pred.get("设备编号") or cond.get("设备编号")
            p_position = cond.get("安装位置") or pred.get("安装位置")
            if device and str(p_device or "") != str(device):
                continue
            if position and str(p_position or "") != str(position):
                continue
            mf = pred.get("模型故障") or {}
            if mf.get("可用") is False and not pred.get("预测故障"):
                continue
            historical = {
                "预测编号": pred.get("预测编号"),
                "prediction_id": pred.get("id"),
                "诊断时间": pred.get("诊断时间"),
                "故障类型": mf.get("故障类型") or pred.get("预测故障"),
                "预测故障": pred.get("预测故障"),
                "置信度": mf.get("置信度", pred.get("置信度值")),
                "模型版本": pred.get("模型版本") or mf.get("模型版本"),
            }
            break

        device_info = next((d for d in self.devices() if d["设备编号"] == device), None) if device else None
        matched = bool(candidates)
        message = (
            f"按真实故障得分筛出 {len(candidates)} 个疑似部件"
            if matched
            else "未命中候选部件：原模型故障仍可查询，本次不生成换件建议"
        )
        return {
            "ok": True,
            "message": message,
            "查询条件": {"设备编号": device or "", "安装位置": position or "", "安装记录编号": install_code or ""},
            "query": {"device": device or "", "position": position or "", "install_code": install_code or ""},
            "设备": device_info or {"设备编号": device or "", "设备名称": ""},
            "设备编号": device or "",
            "安装位置": position or "",
            "模型故障": model_fault,
            "model_fault": model_fault,
            "原模型故障": historical,
            "original_model_fault": historical,
            "使用测点": point_views,
            "used_measurement_points": point_views,
            "部件排名": ranked,
            "ranked": ranked,
            "ranked_components": ranked,
            "疑似部件": candidates,
            "candidates": candidates,
            "命中数": len(candidates),
            "matched": matched,
            "筛选阈值": HIT_SCORE,
            "threshold": HIT_SCORE,
            "换件建议": suggestions,
            "replacement_suggestions": suggestions,
            "测点对应": correspondence,
            "correspondence": correspondence,
        }

    def _suggestion(self, cand: dict[str, Any]) -> dict[str, Any]:
        return {
            "建议编号": f"SUG-{cand['安装记录编号']}",
            "安装记录编号": cand["安装记录编号"],
            "install_code": cand["安装记录编号"],
            "部件编号": cand.get("部件编号"),
            "部件名称": cand.get("部件名称"),
            "型号": cand.get("型号"),
            "部件实例号": cand.get("部件实例号"),
            "设备编号": cand["设备编号"],
            "安装位置": cand["安装位置"],
            "失效类别": cand.get("失效类别"),
            "故障得分": cand["故障得分"],
            "建议动作": "换件核对：受理换件前离机检验，按判定依据核对该部件后再换件",
            "建议说明": (
                f"{cand['设备编号']} {cand['安装位置']}的在装{cand.get('部件名称')}"
                f"（型号 {cand.get('型号')}，实例 {cand.get('部件实例号')}）真实故障得分 "
                f"{cand['故障得分']}（{cand['得分等级']}），含 {len(cand['判定依据'])} 条测点依据。"
            ),
            "判定依据": cand["判定依据"],
        }

    # ================================================================ 预测持久化
    def save_prediction(self, payload: dict[str, Any]) -> tuple[dict[str, Any] | None, str]:
        device = pick(payload, "设备编号", "device", "设备", default=None)
        position = pick(payload, "安装位置", "position", default=None)
        install_code = pick(payload, "安装记录编号", "install_code", default=None)
        include_removed = bool(pick(payload, "include_removed", "含已拆卸", default=False))
        bundle = self.query(
            device=str(device) if device else None,
            position=str(position) if position else None,
            install_code=str(install_code) if install_code else None,
            include_removed=include_removed,
        )
        actor = str(pick(payload, "负责人", "受理人", "actor", default="值班员"))
        remark = str(pick(payload, "附注", "备注", "remark", default=""))
        pred_code = pick(payload, "预测编号", "prediction_code")
        with store.unit() as rows:
            predictions = rows("prediction")
            if not pred_code:
                pred_code = next_code(predictions, "预测编号", "PRED")
            if resolve_row(predictions, pred_code) is not None:
                return None, f"预测编号 {pred_code} 已存在"
            candidates = bundle["疑似部件"]
            top_fault = bundle["模型故障"].get("预测故障")
            if not top_fault and candidates:
                top_fault = candidates[0].get("失效类别")
            row = {
                "id": next_id(predictions),
                "status": "待确认",
                "pending": True,
                "abnormal": bool(candidates),
                "预测编号": pred_code,
                "设备编号": bundle["设备编号"],
                "设备名称": (bundle.get("设备") or {}).get("设备名称"),
                "安装位置": bundle["安装位置"],
                "预测故障": top_fault or "未命中候选部件",
                "置信度值": (
                    f"{bundle['模型故障']['置信度']:.2f}"
                    if isinstance(bundle["模型故障"].get("置信度"), (int, float))
                    else "—"
                ),
                "负责人": actor,
                "附注": remark or "在装部件筛选诊断保存",
                "诊断类型": str(pick(payload, "诊断类型", default="在装部件筛选诊断")),
                "诊断时间": now_text(),
                "模型版本": bundle["模型故障"].get("模型版本", "MODEL-VIB-2026.11"),
                "模型名称": bundle["模型故障"].get("模型名称", "泵用振动轴承故障分类模型"),
                "模型故障": bundle["模型故障"],
                "原模型故障": bundle.get("原模型故障"),
                "查询条件": bundle["查询条件"],
                "使用测点": [p["测点编号"] for p in bundle["使用测点"]],
                "候选筛选阈值": HIT_SCORE,
                "疑似部件": candidates,
                "排名部件": bundle["部件排名"],
                "换件建议": bundle["换件建议"],
                "测点对应": bundle["测点对应"],
                "诊断说明": bundle["message"],
            }
            predictions.append(row)
        message = (
            f"诊断预测 {pred_code} 已保存，含 {len(candidates)} 个附判定依据的疑似部件"
            if candidates
            else f"诊断预测 {pred_code} 已保存：未命中候选部件，原模型故障可查询，未生成换件建议"
        )
        return {"prediction": row, "diagnosis": bundle}, message

    def supplement(self, payload: dict[str, Any]) -> tuple[dict[str, Any] | None, str]:
        """按在装新件补诊：严格使用新实装记录名下采样；新件未采样则无候选、无建议。"""
        source_pred = None
        commission = None
        commission_key = pick(payload, "委托编号", "commission_id", "commission_key")
        pred_key = pick(payload, "预测编号", "prediction_id", "prediction_key")
        with store.unit() as rows:
            commissions = rows("commission")
            predictions = rows("prediction")
            if commission_key:
                commission = resolve_row(commissions, commission_key)
                if commission is None:
                    return None, f"委托 {commission_key} 不存在"
                pred_key = pred_key or commission.get("预测编号")
            if pred_key:
                source_pred = resolve_row(predictions, pred_key)
                if source_pred is None:
                    return None, f"原预测 {pred_key} 不存在"
            target_code = pick(payload, "安装记录编号", "install_code", "补诊安装记录编号")
            if not target_code and commission and commission.get("补诊安装记录编号"):
                target_code = commission["补诊安装记录编号"]
            device = pick(payload, "设备编号", "device")
            position = pick(payload, "安装位置", "position")
            if source_pred and not device:
                cond = source_pred.get("查询条件") or {}
                device = source_pred.get("设备编号") or cond.get("设备编号")
                position = position or cond.get("安装位置") or source_pred.get("安装位置")
            if not target_code and device and position:
                current = next(
                    (
                        i for i in rows("install")
                        if str(i.get("设备编号")) == str(device)
                        and str(i.get("安装位置")) == str(position)
                        and i.get("status") == "在装"
                    ),
                    None,
                )
                target_code = current.get("安装记录编号") if current else None
            if not target_code:
                return None, "补诊必须指定在装新件的安装记录编号或设备+安装位置"

            bundle = self.query(install_code=str(target_code))
            target_install = resolve_row(rows("install"), str(target_code))
            new_code = next_code(predictions, "预测编号", "PRED")
            source_model = (source_pred or {}).get("模型故障") or {}
            row = {
                "id": next_id(predictions),
                "status": "待确认",
                "pending": True,
                "abnormal": bool(bundle["疑似部件"]),
                "预测编号": new_code,
                "设备编号": bundle["设备编号"] or (target_install or {}).get("设备编号"),
                "设备名称": (target_install or {}).get("设备名称"),
                "安装位置": bundle["安装位置"] or (target_install or {}).get("安装位置"),
                "预测故障": (
                    bundle["模型故障"].get("预测故障")
                    or ("在装新件暂无采样，未形成新的模型故障" if not bundle["疑似部件"] else "补诊命中候选部件")
                ),
                "置信度值": (
                    f"{bundle['模型故障']['置信度']:.2f}"
                    if isinstance(bundle["模型故障"].get("置信度"), (int, float))
                    else "—"
                ),
                "负责人": str(pick(payload, "负责人", "actor", default="值班员")),
                "附注": str(pick(payload, "备注", "remark", default="按在装新件补诊")),
                "诊断类型": "在装新件补诊",
                "诊断时间": now_text(),
                "补充自预测编号": source_pred.get("预测编号") if source_pred else None,
                "补充自prediction_id": source_pred.get("id") if source_pred else None,
                "关联委托编号": commission.get("委托编号") if commission else None,
                "模型版本": bundle["模型故障"].get("模型版本", "MODEL-VIB-2026.11"),
                "模型故障": bundle["模型故障"],
                "原模型故障": source_model or (source_pred or {}).get("预测故障"),
                "查询条件": bundle["查询条件"],
                "使用测点": [p["测点编号"] for p in bundle["使用测点"]],
                "候选筛选阈值": HIT_SCORE,
                "疑似部件": bundle["疑似部件"],
                "排名部件": bundle["部件排名"],
                "换件建议": bundle["换件建议"],
                "测点对应": bundle["测点对应"],
                "诊断说明": (
                    f"按在装新件 {target_code}（{(target_install or {}).get('型号', '')}）补诊："
                    + (
                        f"命中 {len(bundle['疑似部件'])} 个候选并生成建议。"
                        if bundle["疑似部件"]
                        else "新部件尚未采样/无命中候选，不生成换件建议；原模型故障仍可在原预测详情查询。"
                    )
                ),
            }
            predictions.append(row)
            if commission is not None:
                commission["补诊预测编号"] = new_code
                commission.setdefault("事件时间线", []).append(
                    {"时间": now_text(), "事件": f"已按在装新件 {target_code} 发起补诊 {new_code}",
                     "操作人": str(pick(payload, "负责人", "actor", default="值班员"))}
                )
        message = (
            f"补诊预测 {new_code} 已保存：命中 {len(bundle['疑似部件'])} 个候选"
            if bundle["疑似部件"]
            else f"补诊预测 {new_code} 已保存：在装新件未命中候选，未生成换件建议"
        )
        return {
            "supplement_prediction": row,
            "prediction": row,
            "source_prediction": source_pred,
            "original_model_fault": source_model or (source_pred or {}).get("预测故障"),
            "diagnosis": bundle,
        }, message

    # ================================================================ 预测详情
    def _commission_view(self, commission: dict[str, Any], installs: list[dict[str, Any]]) -> dict[str, Any]:
        view = dict(commission)
        expected = commission.get("实际检验对象安装记录编号") or (
            commission.get("检验对象") or {}
        ).get("安装记录编号")
        obj_install = resolve_row(installs, expected) if expected else None
        view["实际检验对象编号"] = expected
        view["实际检验对象实装记录"] = obj_install
        status = commission.get("status")
        if status == "已完成":
            disposition = "委托已完成"
        elif status == "已取消":
            disposition = "委托已取消"
        elif status == "已退回":
            disposition = "已退回-需按在装新件补诊"
        elif obj_install is None:
            disposition = "检验对象实装记录缺失"
        elif obj_install.get("status") == "已拆卸":
            if obj_install.get("拆后去向") == "报废":
                disposition = "被拆件已报废-委托应退回补诊"
            else:
                disposition = "可按被拆件做离机检验"
        elif obj_install.get("status") == "在装":
            disposition = "可按在装部件做离机检验"
        else:
            disposition = f"对象状态：{obj_install.get('status')}"
        view["处置去向"] = disposition
        view["可办理结果"] = status in ACTIVE_COMMISSION_STATUSES and obj_install is not None
        view["期望检验对象编号"] = expected
        return view

    def prediction_detail(self, key: Any) -> dict[str, Any] | None:
        predictions = store.rows("prediction")
        pred = resolve_row(predictions, key)
        if pred is None:
            return None
        commissions = store.rows("commission")
        installs = store.rows("install")
        linked = [
            c for c in commissions
            if c.get("预测编号") == pred.get("预测编号") or c.get("prediction_id") == pred.get("id")
        ]
        commission_views = [self._commission_view(c, installs) for c in linked]
        candidate_codes = [c.get("安装记录编号") for c in pred.get("疑似部件", [])]
        candidate_codes += [c.get("安装记录编号") for c in pred.get("排名部件", [])]
        install_states = {
            code: resolve_row(installs, code) for code in dict.fromkeys(candidate_codes) if code
        }
        supplements = [
            p for p in predictions
            if p.get("补充自预测编号") == pred.get("预测编号")
            or p.get("补充自prediction_id") == pred.get("id")
        ]
        correspondence = self._correspondence(
            pred.get("疑似部件", []) + pred.get("排名部件", []),
            store.rows("measure_point"),
        )
        active = [v for v in commission_views if v.get("可办理结果")]
        returned = [v for v in commission_views if v.get("status") == RETURNED_STATUS]
        if returned:
            headline = "原委托已退回，需按在装新件补诊"
        elif any(v.get("处置去向") == "可按被拆件做离机检验" for v in active):
            headline = "委托仍可按被拆件做离机检验（结果须引用被拆件实装记录）"
        elif active:
            headline = "委托可按当前检验对象办理"
        elif commission_views:
            headline = f"委托当前状态：{commission_views[0].get('status')}"
        else:
            headline = "该预测暂无关联离机检验委托"
        return {
            "prediction": pred,
            "detail": pred,
            "correspondence": correspondence,
            "correspondence_ok": correspondence["ok"],
            "install_states": install_states,
            "commissions": commission_views,
            "commission": commission_views[0] if commission_views else None,
            "supplements": supplements,
            "补诊记录": supplements,
            "disposition": headline,
            "处置提示": headline,
        }

    def list_commission_views(self) -> list[dict[str, Any]]:
        installs = store.rows("install")
        return [self._commission_view(c, installs) for c in store.rows("commission")]

    # ================================================================ 委托受理
    def create_commission(self, payload: dict[str, Any]) -> tuple[dict[str, Any] | None, str]:
        pred_key = pick(payload, "预测编号", "prediction_id", "prediction_key")
        if not pred_key:
            return None, "受理委托必须指定诊断预测（预测编号或 id）"
        candidate_code = pick(
            payload, "安装记录编号", "install_code", "检验对象安装记录编号", "对象安装记录编号",
        )
        actor = str(pick(payload, "受理人", "actor", default="值班员"))
        ctype = str(pick(payload, "委托类型", "commission_type", default="换件前离机检验"))
        with store.unit() as rows:
            predictions = rows("prediction")
            pred = resolve_row(predictions, pred_key)
            if pred is None:
                return None, f"诊断预测 {pred_key} 不存在，不能凭无依据分析受理委托"
            pool = list(pred.get("疑似部件", [])) + list(pred.get("排名部件", []))
            if candidate_code:
                cand = next((c for c in pool if str(c.get("安装记录编号")) == str(candidate_code)), None)
                if cand is None:
                    return None, (
                        f"检验对象 {candidate_code} 不在预测 {pred.get('预测编号')} 保存的"
                        "附判定依据疑似部件中，不能受理为该委托对象"
                    )
            else:
                hits = pred.get("疑似部件", [])
                cand = hits[0] if hits else (pred.get("排名部件") or [None])[0]
                if cand is None:
                    return None, "该预测未保存任何疑似部件，无法确定委托检验对象"
            commissions = rows("commission")
            code = pick(payload, "委托编号", "commission_code") or next_code(commissions, "委托编号", "COMM")
            if resolve_row(commissions, code) is not None:
                return None, f"委托编号 {code} 已存在"
            commission = {
                "id": next_id(commissions),
                "status": "已受理",
                "pending": True,
                "abnormal": bool(cand.get("命中", True)),
                "委托编号": code,
                "委托类型": ctype,
                "预测编号": pred.get("预测编号"),
                "prediction_id": pred.get("id"),
                "设备编号": cand.get("设备编号"),
                "设备名称": cand.get("设备名称"),
                "安装位置": cand.get("安装位置"),
                "检验对象": {
                    "对象类型": "实装部件",
                    "安装记录编号": cand.get("安装记录编号"),
                    "部件编号": cand.get("部件编号"),
                    "部件名称": cand.get("部件名称"),
                    "型号": cand.get("型号"),
                    "部件实例号": cand.get("部件实例号"),
                    "失效类别": cand.get("失效类别"),
                    "设备编号": cand.get("设备编号"),
                    "安装位置": cand.get("安装位置"),
                    "状态快照": cand.get("安装状态"),
                },
                "引用测点": list(cand.get("使用测点", [])),
                "受理人": actor,
                "受理时间": now_text(),
                "计划执行时间": str(pick(payload, "计划执行时间", default="")),
                "实际检验对象安装记录编号": cand.get("安装记录编号"),
                "检验结果": None,
                "事件时间线": [
                    {"时间": pred.get("诊断时间") or now_text(),
                     "事件": f"诊断预测 {pred.get('预测编号')} 保存疑似部件 {cand.get('安装记录编号')}（附判定依据）",
                     "操作人": pred.get("负责人") or "值班员"},
                    {"时间": now_text(),
                     "事件": f"受理{ctype}，检验对象 {cand.get('安装记录编号')}（{cand.get('部件名称')}）",
                     "操作人": actor},
                ],
                "备注": str(pick(payload, "备注", "remark", default="")),
            }
            commissions.append(commission)
            pred["委托编号"] = code
            pred["关联委托编号"] = code
        return commission, f"委托 {code} 已受理，检验对象锁定为 {commission['实际检验对象安装记录编号']}"

    # ================================================================ 结果办理
    def submit_inspection_result(self, commission_key: Any, payload: dict[str, Any]) -> tuple[dict[str, Any] | None, str]:
        incoming = pick(
            payload,
            "检验对象安装记录编号", "对象安装记录编号", "实际检验对象安装记录编号",
            "install_code", "object_install_code",
        )
        nested_object = payload.get("检验对象") or payload.get("object")
        if not incoming and isinstance(nested_object, dict):
            incoming = nested_object.get("安装记录编号") or nested_object.get("install_code")
        conclusion = str(pick(payload, "结论", "conclusion", default="") or "").strip()
        if not conclusion:
            return None, "缺少检验结论，不能办理委托"
        inspector = str(pick(payload, "检验人", "inspector", default="检修方"))
        with store.unit() as rows:
            commissions = rows("commission")
            commission = resolve_row(commissions, commission_key)
            if commission is None:
                return None, f"委托 {commission_key} 不存在"
            status = commission.get("status")
            if status == RETURNED_STATUS:
                return None, (
                    f"委托 {commission.get('委托编号')} 已退回：{commission.get('退回原因') or '需按在装新件补诊'}；"
                    "请完成补诊并重新受理后再提交检验结果"
                )
            if status == "已完成":
                return None, f"委托 {commission.get('委托编号')} 已完成办理，不能重复提交结果"
            if status in FINISHED_COMMISSION_STATUSES:
                return None, f"委托 {commission.get('委托编号')} 当前状态为 {status}，不能办理结果"
            expected = commission.get("实际检验对象安装记录编号") or (
                commission.get("检验对象") or {}
            ).get("安装记录编号")
            if not incoming:
                return None, "检验结果必须引用实际检验对象的安装记录编号"
            if str(incoming) != str(expected):
                obj = commission.get("检验对象") or {}
                return None, (
                    f"只有引用实际检验对象的结果可用来办理：本次结果引用 {incoming}，"
                    f"而委托 {commission.get('委托编号')} 的实际检验对象是 {expected}"
                    f"（{obj.get('部件名称', '')} {obj.get('型号', '')}）；"
                    "同型号但未装在本泵/已替换的部件不能替代该对象"
                )
            installs = rows("install")
            obj_install = resolve_row(installs, expected)
            if obj_install is None:
                return None, f"实际检验对象实装记录 {expected} 缺失，无法办理"
            inspections = rows("inspection")
            result_code = pick(payload, "结果编号", "result_code") or next_code(
                inspections, "结果编号", "INSP"
            )
            result = {
                "id": next_id(inspections),
                "status": "已提交",
                "pending": False,
                "abnormal": bool(pick(payload, "确认故障", default=True)),
                "结果编号": result_code,
                "委托编号": commission.get("委托编号"),
                "预测编号": commission.get("预测编号"),
                "检验对象安装记录编号": expected,
                "检验对象快照": {
                    "安装记录编号": expected,
                    "部件编号": obj_install.get("部件编号"),
                    "部件名称": obj_install.get("部件名称"),
                    "型号": obj_install.get("型号"),
                    "部件实例号": obj_install.get("部件实例号"),
                    "设备编号": obj_install.get("设备编号"),
                    "安装位置": obj_install.get("安装位置"),
                    "当前状态": obj_install.get("status"),
                    "拆后去向": obj_install.get("拆后去向"),
                },
                "对象一致": True,
                "结论": conclusion,
                "检验意见": str(pick(payload, "检验意见", "判定依据", "opinion", default="")),
                "检验数据": payload.get("检验数据") or payload.get("findings") or {},
                "检验人": inspector,
                "检验时间": now_text(),
            }
            inspections.append(result)
            commission["检验结果"] = result
            commission["status"] = "已完成"
            commission["pending"] = False
            commission["abnormal"] = result["abnormal"]
            commission["完成时间"] = result["检验时间"]
            commission.setdefault("事件时间线", []).append(
                {
                    "时间": result["检验时间"],
                    "事件": f"检验结果 {result_code} 引用实际检验对象 {expected} 办理完成：{conclusion}",
                    "操作人": inspector,
                }
            )
        return {
            "commission": commission,
            "result": result,
        }, f"检验结果 {result_code} 已引用实际检验对象 {expected} 办理，委托 {commission['委托编号']} 已完成"

    def return_commission(self, commission_key: Any, payload: dict[str, Any]) -> tuple[dict[str, Any] | None, str]:
        reason = str(pick(payload, "退回原因", "reason", default="") or "").strip()
        actor = str(pick(payload, "退回人", "actor", default="检修方"))
        with store.unit() as rows:
            commissions = rows("commission")
            commission = resolve_row(commissions, commission_key)
            if commission is None:
                return None, f"委托 {commission_key} 不存在"
            if commission.get("status") == "已完成":
                return None, "已完成委托不能退回"
            commission["status"] = RETURNED_STATUS
            commission["pending"] = True
            commission["退回时间"] = now_text()
            commission["退回人"] = actor
            commission["退回原因"] = reason or "检验对象与当前在装部件不一致，需按在装新件补诊"
            commission["需要补诊"] = True
            commission.setdefault("事件时间线", []).append(
                {"时间": commission["退回时间"], "事件": f"委托退回：{commission['退回原因']}", "操作人": actor}
            )
        return commission, f"委托 {commission['委托编号']} 已退回，需按在装新件补诊"

    # ================================================================ 部件替换核对
    def replace_component(self, install_key: Any, payload: dict[str, Any]) -> tuple[dict[str, Any] | None, str]:
        new_part = payload.get("新部件") if isinstance(payload.get("新部件"), dict) else {}
        new_component_code = pick(
            new_part, "部件编号", "component_code",
        ) or pick(payload, "新部件编号", "部件编号", "component_code")
        new_name = pick(new_part, "部件名称", "name") or pick(payload, "新部件名称", "部件名称")
        new_model = pick(new_part, "型号", "model") or pick(payload, "新型号", "型号", "new_model")
        new_serial = pick(new_part, "部件实例号", "serial") or pick(payload, "新部件实例号", "部件实例号")
        category = pick(new_part, "失效类别", "failure_category") or pick(payload, "新失效类别", "失效类别")
        disposition_raw = str(pick(payload, "拆后去向", "old_disposition", "disposition",
                                   default="留存待检")).strip()
        if disposition_raw in ("报废", "销毁", "报废处理"):
            disposition = "报废"
        elif disposition_raw in ("移交检验", "移交", "外送检验"):
            disposition = "移交检验"
        else:
            disposition = "留存待检"
        actor = str(pick(payload, "操作人", "actor", default="检修方-陈工"))
        today_iso = datetime.now().strftime("%Y-%m-%d")
        remove_date = str(pick(payload, "拆卸日期", default=today_iso))
        install_date = str(pick(payload, "新件安装日期", "安装日期", default=today_iso))
        remark = str(pick(payload, "备注", "remark", default=""))

        with store.unit() as rows:
            installs = rows("install")
            old = resolve_row(installs, install_key)
            if old is None:
                return None, f"实装记录 {install_key} 不存在"
            old_code = str(old.get("安装记录编号"))
            if old.get("status") != "在装":
                return None, (
                    f"实装记录 {old_code} 当前状态为「{old.get('status')}」"
                    f"（拆后去向：{old.get('拆后去向') or '未登记'}），不能重复登记替换"
                )
            components = rows("component")
            catalog = resolve_row(components, new_component_code) if new_component_code else None
            if catalog is not None:
                new_component_code = catalog.get("部件编号")
                new_name = new_name or catalog.get("部件名称")
                new_model = new_model or catalog.get("型号")
                category = category or catalog.get("失效类别")
            elif new_component_code:
                # 目录里没有的新型号：登记一条部件目录，保证引用可核对。
                components.append({
                    "id": next_id(components), "status": "已确认", "pending": False, "abnormal": False,
                    "部件编号": new_component_code,
                    "部件名称": new_name or new_component_code,
                    "部件类别": "滚动轴承", "型号": new_model or "",
                    "失效类别": category or old.get("失效类别") or "",
                    "适用设备": f"{old.get('设备编号')} {old.get('设备名称', '')}",
                    "适用设备编号": [old.get("设备编号")],
                    "现有数量": 1, "负责人": "李备件",
                    "附注": f"替换登记时新增型号，用于 {old_code} 位置换装",
                })
            else:
                new_component_code = f"COMP-{old_code}-NEW"
                new_name = new_name or f"{old.get('部件名称', '部件')}（新型号）"

            new_install_id = next_id(installs)
            new_code = next_code(installs, "安装记录编号", "INST")
            new_install = {
                "id": new_install_id,
                "status": "在装",
                "pending": False,
                "abnormal": False,
                "安装记录编号": new_code,
                "设备编号": old.get("设备编号"),
                "设备名称": old.get("设备名称"),
                "安装位置": old.get("安装位置"),
                "部件编号": new_component_code,
                "部件名称": new_name,
                "部件类别": old.get("部件类别") or "滚动轴承",
                "型号": new_model or "",
                "部件实例号": new_serial or f"SN-{new_model or new_component_code}-{today_compact()}",
                "失效类别": category or old.get("失效类别"),
                "安装日期": install_date,
                "拆卸日期": "",
                "拆后去向": "",
                "替换为": "",
                "替换自": old_code,
                "负责人": old.get("负责人"),
                "变更记录": [
                    {"时间": now_text(), "动作": "部件替换安装", "操作人": actor,
                     "说明": f"由 {old_code}（{old.get('型号')}）替换为 {new_code}（{new_model}）；新件尚未采样" if not remark else remark},
                ],
                "附注": f"替换 {old_code} 后在装；新部件尚未采样。{remark}",
            }
            installs.append(new_install)

            old["status"] = "已拆卸"
            old["拆卸日期"] = remove_date
            old["拆后去向"] = disposition
            old["替换为"] = new_code
            old.setdefault("变更记录", []).append(
                {"时间": now_text(), "动作": "确认部件替换并拆卸", "操作人": actor,
                 "说明": f"旧件 {disposition}；新件 {new_code}（{new_model}）已在同位置安装"}
            )

            reconciled: list[dict[str, Any]] = []
            for commission in rows("commission"):
                obj_code = commission.get("实际检验对象安装记录编号") or (
                    commission.get("检验对象") or {}
                ).get("安装记录编号")
                if str(obj_code) != old_code:
                    continue
                if commission.get("status") not in ACTIVE_COMMISSION_STATUSES:
                    continue
                commission.setdefault("检验对象", {})["状态快照"] = "已拆卸"
                event = {
                    "时间": now_text(),
                    "事件": f"实际执行前核对实装：{old_code} 已替换为 {new_code}（{new_model}），旧件{disposition}",
                    "操作人": actor,
                }
                commission.setdefault("事件时间线", []).append(event)
                if disposition == "报废":
                    commission["status"] = RETURNED_STATUS
                    commission["pending"] = True
                    commission["退回时间"] = now_text()
                    commission["退回人"] = actor
                    commission["退回原因"] = (
                        f"检验对象 {old_code}（{old.get('部件名称')} {old.get('型号')}）已被新型号 "
                        f"{new_model or new_component_code}（{new_code}）替换，且被拆件已{disposition}、"
                        "不能按被拆件做离机检验；原委托退回，需按在装新件 "
                        f"{new_code} 补诊后重新受理。"
                    )
                    commission["需要补诊"] = True
                    commission["补诊安装记录编号"] = new_code
                    commission["可按被拆件检验"] = False
                    outcome = "已退回-需按在装新件补诊"
                else:
                    commission["可按被拆件检验"] = True
                    commission["被拆件安装记录编号"] = old_code
                    commission["需要补诊"] = False
                    commission["委托处置"] = "可按被拆件做离机检验"
                    commission["退回原因"] = ""
                    outcome = f"可按被拆件 {old_code} 继续离机检验"
                commission.setdefault("事件时间线", []).append(
                    {"时间": now_text(), "事件": f"预测详情重新核对结论：{outcome}", "操作人": actor}
                )
                reconciled.append(
                    {
                        "委托编号": commission.get("委托编号"),
                        "status": commission.get("status"),
                        "状态": commission.get("status"),
                        "处置结论": outcome,
                        "实际检验对象": old_code,
                        "新在装记录": new_code,
                        "需要补诊": disposition == "报废",
                    }
                )
        message = f"已登记替换：{old_code} 已拆卸（{disposition}），新件 {new_code} 在装"
        if reconciled:
            message += f"；核对关联委托 {len(reconciled)} 份"
        return {
            "old_install": old,
            "new_install": new_install,
            "reconciled": reconciled,
        }, message


diagnosis_service = DiagnosisService()
