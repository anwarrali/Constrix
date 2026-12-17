from __future__ import annotations

from dataclasses import dataclass, field

UNIT_SCALE_TO_METRES = {"m": 1.0, "mm": 0.001, "cm": 0.01, "dm": 0.1, "km": 1000.0}

STRUCTURAL_DISCIPLINE = "STRUCTURAL"
SERVICE_DISCIPLINES = frozenset({"MECHANICAL", "ELECTRICAL", "PLUMBING", "FIRE_PROTECTION"})

MINIMUM_PENETRATION_METRES = 0.01
HIGH_SEVERITY_PENETRATION_METRES = 0.10
MEDIUM_SEVERITY_PENETRATION_METRES = 0.03

BASE_CONFIDENCE = 0.55
DEEP_OVERLAP_CONFIDENCE_BONUS = 0.15
MAXIMUM_CONFIDENCE = 0.70

CELL_SIZE_METRES = 2.0
MAX_CELLS_PER_ELEMENT = 512
MAX_FINDINGS = 500


@dataclass(frozen=True)
class InterferenceElement:
    element_id: str
    global_id: str
    name: str
    entity_type: str
    discipline: str | None
    minimum: tuple[float, float, float]
    maximum: tuple[float, float, float]
    storey: str | None = None
    space: str | None = None
    system: str | None = None


@dataclass(frozen=True)
class InterferenceFinding:
    structural: InterferenceElement
    service: InterferenceElement
    severity: str
    confidence: float
    penetration_metres: float
    overlap_metres: tuple[float, float, float]
    overlap_min: tuple[float, float, float]
    overlap_max: tuple[float, float, float]
    title: str
    description: str
    evidence: dict = field(default_factory=dict)


def unit_scale(units: dict | None) -> float | None:
    label = (units or {}).get("LENGTHUNIT")
    return UNIT_SCALE_TO_METRES.get(str(label).strip()) if label else None


def _overlap(left: InterferenceElement, right: InterferenceElement):
    low, high, extent = [], [], []
    for axis in range(3):
        start = max(left.minimum[axis], right.minimum[axis])
        end = min(left.maximum[axis], right.maximum[axis])
        if end <= start:
            return None
        low.append(start)
        high.append(end)
        extent.append(end - start)
    return low, high, extent


def _cells(item: InterferenceElement, cell_size: float):
    ranges = []
    total = 1
    for axis in range(3):
        first = int(item.minimum[axis] // cell_size)
        last = int(item.maximum[axis] // cell_size)
        total *= (last - first + 1)
        if total > MAX_CELLS_PER_ELEMENT:
            return None
        ranges.append(range(first, last + 1))
    return [(x, y, z) for x in ranges[0] for y in ranges[1] for z in ranges[2]]


def _severity(penetration_metres: float) -> str:
    if penetration_metres >= HIGH_SEVERITY_PENETRATION_METRES:
        return "HIGH"
    if penetration_metres >= MEDIUM_SEVERITY_PENETRATION_METRES:
        return "MEDIUM"
    return "LOW"


def _confidence(penetration_metres: float) -> float:
    value = BASE_CONFIDENCE
    if penetration_metres >= 0.05:
        value += DEEP_OVERLAP_CONFIDENCE_BONUS
    return round(min(value, MAXIMUM_CONFIDENCE), 2)


def _location(structural: InterferenceElement, service: InterferenceElement) -> dict:
    return {
        "storey": structural.storey or service.storey,
        "space": structural.space or service.space,
        "storeySource": "IFC_SPATIAL_CONTAINMENT" if (structural.storey or service.storey) else "MISSING",
        "system": service.system,
    }


def detect_interferences(
    elements: list[InterferenceElement],
    *,
    units: dict | None = None,
    max_findings: int = MAX_FINDINGS,
) -> tuple[list[InterferenceFinding], dict]:
    scale = unit_scale(units)
    report = {
        "method": "AXIS_ALIGNED_BOUNDING_BOX_OVERLAP",
        "structuralElements": 0,
        "serviceElements": 0,
        "elementsWithoutGeometry": 0,
        "comparisons": 0,
        "lengthUnit": (units or {}).get("LENGTHUNIT"),
        "analysed": False,
        "skippedReason": None,
        "truncated": False,
    }
    if scale is None:
        report["skippedReason"] = "UNKNOWN_LENGTH_UNIT"
        return [], report

    structural, services = [], []
    for item in elements:
        if item.minimum is None or item.maximum is None:
            report["elementsWithoutGeometry"] += 1
            continue
        if item.discipline == STRUCTURAL_DISCIPLINE:
            structural.append(item)
        elif item.discipline in SERVICE_DISCIPLINES:
            services.append(item)
    report["structuralElements"] = len(structural)
    report["serviceElements"] = len(services)
    if not structural and not services and report["elementsWithoutGeometry"]:
        report["skippedReason"] = "NO_ELEMENT_GEOMETRY_AVAILABLE"
        return [], report
    if not structural or not services:
        report["skippedReason"] = "NO_STRUCTURAL_AND_SERVICE_PAIR_AVAILABLE"
        return [], report

    report["analysed"] = True
    cell_size = CELL_SIZE_METRES / scale
    minimum_penetration = MINIMUM_PENETRATION_METRES / scale

    grid: dict[tuple, list[InterferenceElement]] = {}
    oversized: list[InterferenceElement] = []
    for item in structural:
        cells = _cells(item, cell_size)
        if cells is None:
            oversized.append(item)
            continue
        for cell in cells:
            grid.setdefault(cell, []).append(item)

    findings: list[InterferenceFinding] = []
    for service in services:
        cells = _cells(service, cell_size)
        candidates: dict[str, InterferenceElement] = {item.element_id: item for item in oversized}
        if cells is None:
            for bucket in grid.values():
                for item in bucket:
                    candidates[item.element_id] = item
        else:
            for cell in cells:
                for item in grid.get(cell, ()):
                    candidates[item.element_id] = item
        for candidate in candidates.values():
            report["comparisons"] += 1
            result = _overlap(candidate, service)
            if not result:
                continue
            low, high, extent = result
            penetration = min(extent)
            if penetration < minimum_penetration:
                continue
            penetration_metres = penetration * scale
            findings.append(InterferenceFinding(
                structural=candidate,
                service=service,
                severity=_severity(penetration_metres),
                confidence=_confidence(penetration_metres),
                penetration_metres=round(penetration_metres, 4),
                overlap_metres=tuple(round(value * scale, 4) for value in extent),
                overlap_min=tuple(low),
                overlap_max=tuple(high),
                title=(
                    f"Potential interference between {candidate.entity_type} "
                    f"'{candidate.name}' and {service.entity_type} '{service.name}'"
                ),
                description=(
                    f"The measured extents of {candidate.entity_type} '{candidate.name}' "
                    f"({STRUCTURAL_DISCIPLINE.lower()}) and {service.entity_type} "
                    f"'{service.name}' ({(service.discipline or '').lower()}) overlap by "
                    f"{round(penetration_metres, 3)} m at their shallowest axis. "
                    "Bounding boxes are not the elements themselves, so this is a candidate "
                    "for review, not a confirmed clash."
                ),
                evidence={
                    "claim": "potential-interference",
                    "method": "AXIS_ALIGNED_BOUNDING_BOX_OVERLAP",
                    "verification": (
                        "Open both elements in the 3D viewer or the authoring model and check "
                        "the solid geometry. Bounding-box overlap does not prove the solids intersect."
                    ),
                    "penetrationMetres": round(penetration_metres, 4),
                    "overlapMetres": [round(value * scale, 4) for value in extent],
                    "overlapBox": {"min": list(low), "max": list(high)},
                    "lengthUnit": (units or {}).get("LENGTHUNIT"),
                    "structural": _describe(candidate),
                    "service": _describe(service),
                    "location": _location(candidate, service),
                },
            ))
            if len(findings) >= max_findings:
                report["truncated"] = True
                break
        if report["truncated"]:
            break

    order = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}
    findings.sort(key=lambda item: (
        order[item.severity], -item.penetration_metres,
        item.structural.global_id, item.service.global_id,
    ))
    report["findingCount"] = len(findings)
    return findings, report


def _describe(item: InterferenceElement) -> dict:
    return {
        "elementId": item.element_id, "globalId": item.global_id, "name": item.name,
        "entityType": item.entity_type, "discipline": item.discipline,
        "storey": item.storey, "system": item.system,
        "boundingBox": {"min": list(item.minimum), "max": list(item.maximum)},
    }
