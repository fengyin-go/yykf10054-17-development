"""在装部件诊断的纯计算引擎。

职责：
- 维护失效类别对应的真实指标阈值画像（规则来自诊断规则模块的业务口径）；
- 把采样特征按“实装记录 -> 采样 -> 测点”的对应关系聚合；
- 为每个在装部件计算真实故障得分，并生成逐条判定依据（证据必须落到测点）；
- 给出本地分类模型的原始故障结论（“原模型故障”）。

本模块不读写 store，方便被服务层、种子数据构造和测试共同复用。
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

# 疑似部件命中阈值：得分达到该值才作为“附判定依据的疑似部件”保存/生成换件建议。
HIT_SCORE = 0.60

# 得分等级展示口径。
def score_level(score: float) -> str:
    if score >= 0.85:
        return "高"
    if score >= HIT_SCORE:
        return "中"
    if score >= 0.35:
        return "低"
    return "无"


@dataclass(frozen=True)
class Rule:
    feature: str
    label: str
    threshold: float
    strong: float
    weight: float
    unit: str = ""
    op: str = ">="

    def evaluate(self, value: float) -> dict[str, Any] | None:
        """返回该规则的判定结果；未越限返回 None。"""
        if value is None:
            return None
        try:
            value = float(value)
        except (TypeError, ValueError):
            return None
        if self.op == ">=":
            crossed = value >= self.threshold
            strong_hit = value >= self.strong
        else:
            crossed = value <= self.threshold
            strong_hit = value <= self.strong
        if not crossed:
            return None
        if self.op == ">=":
            span = max(self.strong - self.threshold, 1e-9)
            strength = min(max((value - self.threshold) / span, 0.0), 1.0)
        else:
            span = max(self.threshold - self.strong, 1e-9)
            strength = min(max((self.threshold - value) / span, 0.0), 1.0)
        # 刚过阈值给 0.55 的基础贡献，达到强阈值给满权重。
        factor = 0.55 + 0.45 * strength
        contribution = round(self.weight * factor, 4)
        return {
            "feature": self.feature,
            "指标": self.label,
            "实测值": round(value, 3),
            "阈值": self.threshold,
            "强阈值": self.strong,
            "单位": self.unit,
            "是否显著超标": strong_hit,
            "权重": self.weight,
            "得分贡献": contribution,
            "判定": "显著超标" if strong_hit else "超过阈值",
            "strength": round(strength, 3),
        }


# 失效类别画像：键为规范失效类别，aliases 用于把实装记录上的中文类别归一化。
PROFILES: dict[str, dict[str, Any]] = {
    "轴承外圈故障": {
        "aliases": ["轴承外圈故障", "外圈剥落", "外圈点蚀", "外圈异响", "轴承外圈"],
        "model_fault": "轴承外圈故障",
        "现象": "周期性金属异响，包络谱在 BPFO（外圈通过频率）处出现峰值，冲击指标升高",
        "rules": [
            Rule("峭度", "峭度指标", 4.0, 6.5, 0.30),
            Rule("RMS", "振动有效值 RMS", 4.5, 7.5, 0.25, "mm/s"),
            Rule("BPFO幅值", "BPFO 外圈特征频率幅值", 2.0, 4.5, 0.30, "g"),
            Rule("峰值因子", "峰值因子", 4.0, 5.5, 0.15),
        ],
        "依据模板": "测点{point}的{label}实测{value}{unit}，{judge}（阈值{threshold}），"
        "与外圈通过频率 BPFO 异常共同支持轴承外圈故障",
    },
    "轴承内圈故障": {
        "aliases": ["轴承内圈故障", "内圈剥落", "内圈点蚀", "内圈异响", "轴承内圈", "润滑不良"],
        "model_fault": "轴承内圈故障",
        "现象": "振动能量升高，包络谱在 BPFI（内圈通过频率）处出现峰值，常伴润滑不良",
        "rules": [
            Rule("峭度", "峭度指标", 3.8, 6.0, 0.28),
            Rule("RMS", "振动有效值 RMS", 4.2, 7.0, 0.24, "mm/s"),
            Rule("BPFI幅值", "BPFI 内圈特征频率幅值", 1.8, 3.8, 0.32, "g"),
            Rule("峰值因子", "峰值因子", 3.6, 5.2, 0.16),
        ],
        "依据模板": "测点{point}的{label}实测{value}{unit}，{judge}（阈值{threshold}），"
        "BPFI 特征异常支持轴承内圈故障（可能伴润滑不良）",
    },
    "机械密封泄漏": {
        "aliases": ["机械密封泄漏", "机封泄漏", "密封泄漏", "机械密封"],
        "model_fault": "机械密封泄漏",
        "现象": "密封腔温度升高、泄漏量超阈，振动以低频摩擦成分为主",
        "rules": [
            Rule("密封腔温度", "密封腔温度", 65.0, 85.0, 0.40, "℃"),
            Rule("泄漏量", "密封泄漏量", 0.5, 1.5, 0.35, "L/h"),
            Rule("RMS", "振动有效值 RMS", 3.5, 6.0, 0.25, "mm/s"),
        ],
        "依据模板": "测点{point}的{label}实测{value}{unit}，{judge}（阈值{threshold}），支持机械密封泄漏",
    },
}

# 模型版本与画像的对应（本地分类模型）。
MODEL_VERSION = "MODEL-VIB-2026.11"
MODEL_NAME = "泵用振动轴承故障分类模型"


def normalize_category(category: str | None) -> str | None:
    """把实装部件上的失效类别文案归一到画像键；匹配不到返回 None。"""
    if not category:
        return None
    text = str(category)
    # 先按更具体的别名匹配（“外圈”优先于泛化的“轴承”）。
    best: tuple[int, str] | None = None
    for canonical, profile in PROFILES.items():
        for alias in profile["aliases"]:
            if alias in text:
                # 选最长命中别名，避免“润滑不良”这类被泛化词抢匹配。
                if best is None or len(alias) > best[0]:
                    best = (len(alias), canonical)
    return best[1] if best else None


def _feature_values(samples: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """聚合一批采样：每个特征取最大实测值，并记录来自哪个测点/采样。

    返回 feature -> {value, 测点编号, 采样编号, 采样时间}。
    """
    aggregated: dict[str, dict[str, Any]] = {}
    for sample in samples:
        features = sample.get("特征")
        if not isinstance(features, dict):
            # 兼容把特征平铺在采样行上的写法。
            features = {
                k: v
                for k, v in sample.items()
                if k in {r.feature for p in PROFILES.values() for r in p["rules"]}
            }
        for feature, raw in features.items():
            try:
                value = float(raw)
            except (TypeError, ValueError):
                continue
            current = aggregated.get(feature)
            if current is None or value > current["value"]:
                aggregated[feature] = {
                    "value": value,
                    "测点编号": sample.get("测点编号"),
                    "采样编号": sample.get("采样编号"),
                    "采样时间": sample.get("采样时间"),
                }
    return aggregated


def _point_map(points: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {str(p.get("测点编号")): p for p in points if p.get("测点编号")}


def evaluate_profile(
    canonical: str,
    samples: list[dict[str, Any]],
    points_by_id: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """对单个失效类别画像评分，生成证据列表。"""
    profile = PROFILES[canonical]
    aggregated = _feature_values(samples)
    evidence: list[dict[str, Any]] = []
    score = 0.0
    used_point_ids: list[str] = []
    for rule in profile["rules"]:
        stat = aggregated.get(rule.feature)
        if not stat:
            continue
        verdict = rule.evaluate(stat["value"])
        if not verdict:
            continue
        point_id = stat.get("测点编号") or ""
        point = points_by_id.get(str(point_id), {})
        point_name = point.get("测点名称") or point.get("测点编号") or "未知测点"
        score += verdict["得分贡献"]
        if point_id and point_id not in used_point_ids:
            used_point_ids.append(point_id)
        basis = profile["依据模板"].format(
            point=point_name,
            label=verdict["指标"],
            value=verdict["实测值"],
            unit=verdict["单位"],
            judge=verdict["判定"],
            threshold=verdict["阈值"],
        )
        evidence.append(
            {
                **verdict,
                "特征": rule.feature,
                "测点编号": point_id,
                "测点名称": point_name,
                "测点类型": point.get("测点类型"),
                "采样编号": stat.get("采样编号"),
                "采样时间": stat.get("采样时间"),
                "依据": basis,
            }
        )
    score = round(min(score, 1.0), 3)
    evidence.sort(key=lambda item: item["得分贡献"], reverse=True)
    return {
        "失效类别": canonical,
        "模型故障": profile["model_fault"],
        "现象": profile["现象"],
        "故障得分": score,
        "得分等级": score_level(score),
        "命中": score >= HIT_SCORE,
        "证据": evidence,
        "判定依据": [item["依据"] for item in evidence],
        "使用测点": used_point_ids,
    }


def score_install(
    install: dict[str, Any],
    samples: list[dict[str, Any]],
    points: list[dict[str, Any]],
) -> dict[str, Any]:
    """评估一个实装部件：按其声明的失效类别选画像，并用该实装记录名下的采样评分。"""
    points_by_id = _point_map(points)
    category_text = install.get("失效类别") or ""
    canonical = normalize_category(category_text)
    if canonical is None:
        # 没有可识别失效类别画像的部件：不产生故障得分与证据（不能凭目录联想）。
        return {
            "安装记录编号": install.get("安装记录编号"),
            "故障得分": 0.0,
            "得分等级": score_level(0.0),
            "命中": False,
            "失效类别": category_text or "未登记失效类别",
            "画像类别": None,
            "证据": [],
            "判定依据": [],
            "使用测点": [],
            "评分说明": "该实装部件未登记可评分的失效类别画像",
        }
    result = evaluate_profile(canonical, samples, points_by_id)
    result["安装记录编号"] = install.get("安装记录编号")
    result["画像类别"] = canonical
    # 部件声明类别与画像规范名不一致时，保留原文供展示。
    result["声明失效类别"] = category_text
    # 评分取各特征峰值（证据落到产出峰值的测点），但分类实际消费了该实装记录
    # 名下全部采样测点，因此“使用测点”要包含所有参与采样的测点，保证与实装对应。
    sampled_points = [
        str(s.get("测点编号")) for s in samples if s.get("测点编号")
    ]
    result["使用测点"] = list(
        dict.fromkeys([*result.get("使用测点", []), *sampled_points])
    )
    return result


def classify_model(
    samples: list[dict[str, Any]],
    points: list[dict[str, Any]],
) -> dict[str, Any]:
    """本地分类模型：对所有画像打分，取最高者作为原模型故障结论。

    没有任何采样特征时返回“不可用”，调用方仍可查询已保存的历史模型故障。
    """
    if not samples:
        return {
            "可用": False,
            "故障类型": None,
            "预测故障": None,
            "置信度": None,
            "模型版本": MODEL_VERSION,
            "模型名称": MODEL_NAME,
            "判定依据": [],
            "使用测点": [],
            "说明": "该对象名下暂无采样，分类模型未产生新结论",
        }
    evaluations = [
        evaluate_profile(canonical, samples, _point_map(points))
        for canonical in PROFILES
    ]
    evaluations = [e for e in evaluations if e["证据"]]
    if not evaluations:
        return {
            "可用": True,
            "故障类型": "未见典型故障特征",
            "预测故障": "未见典型故障特征",
            "置信度": 0.0,
            "模型版本": MODEL_VERSION,
            "模型名称": MODEL_NAME,
            "判定依据": [],
            "使用测点": [],
            "说明": "采样特征均在规则阈值内，模型未检出故障",
            "画像得分": {},
        }
    top = max(evaluations, key=lambda e: e["故障得分"])
    sampled_points = [str(s.get("测点编号")) for s in samples if s.get("测点编号")]
    top["使用测点"] = list(dict.fromkeys([*top.get("使用测点", []), *sampled_points]))
    return {
        "可用": True,
        "故障类型": top["模型故障"],
        "预测故障": top["模型故障"],
        "置信度": top["故障得分"],
        "置信度值": f"{top['故障得分']:.2f}",
        "模型版本": MODEL_VERSION,
        "模型名称": MODEL_NAME,
        "判定依据": top["判定依据"],
        "使用测点": top["使用测点"],
        "现象": top["现象"],
        "画像得分": {e["失效类别"]: e["故障得分"] for e in evaluations},
    }
