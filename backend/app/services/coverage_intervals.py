"""深度区间领域逻辑：解析、合并与缺口计算（纯函数，不依赖数据仓库）。

底栖调查深度段验收规则：
- 只有图层划定站位的底栖调查材料可以作为该图层的覆盖凭据，邻站同深度不计；
- 重叠深度只能算一次，因此先合并再比对；
- 留缺口的深度段必须能回溯到底栖调查原样详情页。
"""
from __future__ import annotations

import re
from typing import Any

INTERVAL_PATTERN = re.compile(
    r"^\s*(-?\d+(?:\.\d+)?)\s*[\-–—~～至]\s*(-?\d+(?:\.\d+)?)\s*(?:m|米)?\s*$",
    re.IGNORECASE,
)
SINGLE_PATTERN = re.compile(r"^\s*(-?\d+(?:\.\d+)?)\s*(?:m|米)?\s*$", re.IGNORECASE)
UNIT_PATTERN = re.compile(r"(米|m|M)")


def parse_interval(text: Any) -> tuple[float, float]:
    """把「10-14米」「13–16m」之类的深度段解析成 ``(起点, 终点)`` 浮点元组。

    单点深度（如 ``"12米"``）退化为零长度区间 ``(12.0, 12.0)``。
    解析失败时抛出 :class:`ValueError`，由调用方决定如何提示。
    """
    if not isinstance(text, str) or not text.strip():
        raise ValueError("深度段不能为空")
    raw = text.strip()
    match = INTERVAL_PATTERN.match(raw)
    if match:
        start, end = float(match.group(1)), float(match.group(2))
    else:
        single = SINGLE_PATTERN.match(raw)
        if not single:
            raise ValueError(f"深度段格式无法识别：{raw}")
        start = end = float(single.group(1))
    if start > end:
        raise ValueError(f"深度段起点不能大于终点：{raw}")
    return start, end


def format_interval(interval: tuple[float, float]) -> str:
    """把数值区间还原成统一展示文本，整数深度不带小数点。"""
    start, end = interval

    def render(value: float) -> str:
        return str(int(value)) if float(value).is_integer() else str(value)

    return f"{render(start)}-{render(end)}米"


def merge_intervals(intervals: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """合并相交或首尾相接的深度区间；重叠深度只保留一次。"""
    ordered = sorted(intervals, key=lambda item: (item[0], item[1]))
    merged: list[tuple[float, float]] = []
    for start, end in ordered:
        if not merged or start > merged[-1][1]:
            merged.append((start, end))
        elif end > merged[-1][1]:
            merged[-1] = (merged[-1][0], end)
    return merged


def subtract_intervals(
    required: tuple[float, float],
    covered: list[tuple[float, float]],
) -> list[tuple[float, float]]:
    """计算 ``required`` 区间扣除已覆盖区间后剩余的缺口区间。"""
    req_start, req_end = required
    gaps: list[tuple[float, float]] = []
    cursor = req_start
    for start, end in merge_intervals(covered):
        if end <= cursor or start >= req_end:
            continue
        if start > cursor:
            gaps.append((cursor, min(start, req_end)))
        cursor = max(cursor, end)
        if cursor >= req_end:
            break
    if cursor < req_end:
        gaps.append((cursor, req_end))
    return gaps


def station_matches(station_name: str, candidate: str) -> bool:
    """判断底栖调查站位是否属于图层划定的站位。

    图层的 ``覆盖海域`` 是该图层划定的站位名，必须精确归属；
    邻站恰好达到同一深度也不能作为覆盖，因此不做包含/模糊匹配。
    """
    return bool(station_name) and station_name == candidate
