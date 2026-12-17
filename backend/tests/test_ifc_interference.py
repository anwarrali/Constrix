import pytest

from app.services.ifc_interference import (
    BASE_CONFIDENCE,
    MAXIMUM_CONFIDENCE,
    InterferenceElement,
    detect_interferences,
    unit_scale,
)

METRES = {"LENGTHUNIT": "m"}


def element(name, discipline, low, high, entity_type="IfcBeam", **kwargs):
    return InterferenceElement(
        element_id=f"id-{name}", global_id=f"gid-{name}", name=name,
        entity_type=entity_type, discipline=discipline,
        minimum=tuple(low) if low else None, maximum=tuple(high) if high else None,
        **kwargs,
    )


def beam(name="B1", low=(0, 0, 3.0), high=(0.3, 4.0, 3.4), **kwargs):
    return element(name, "STRUCTURAL", low, high, "IfcBeam", **kwargs)


def duct(name="D1", low=(0, 0, 3.1), high=(4.0, 0.5, 3.6), **kwargs):
    return element(name, "MECHANICAL", low, high, "IfcDuctSegment", **kwargs)


def test_a_duct_through_a_beam_is_reported():
    findings, report = detect_interferences([beam(), duct()], units=METRES)
    assert len(findings) == 1
    assert report["analysed"] is True
    finding = findings[0]
    assert finding.structural.name == "B1"
    assert finding.service.name == "D1"
    assert finding.penetration_metres == pytest.approx(0.3)
    assert finding.severity == "HIGH"


def test_the_finding_carries_evidence_that_can_be_traced_back():
    findings, _ = detect_interferences([beam(storey="Level 1"), duct(storey="Level 1")], units=METRES)
    evidence = findings[0].evidence
    assert evidence["structural"]["globalId"] == "gid-B1"
    assert evidence["service"]["globalId"] == "gid-D1"
    assert evidence["structural"]["boundingBox"]["min"] == [0, 0, 3.0]
    assert evidence["overlapBox"]["min"] == [0, 0, 3.1]
    assert evidence["overlapBox"]["max"] == [0.3, 0.5, 3.4]
    assert evidence["location"]["storey"] == "Level 1"
    assert evidence["lengthUnit"] == "m"


def test_the_claim_is_a_candidate_and_says_how_to_verify_it():
    findings, _ = detect_interferences([beam(), duct()], units=METRES)
    finding = findings[0]
    assert finding.evidence["claim"] == "potential-interference"
    assert "not the elements" in finding.description or "not prove" in finding.evidence["verification"]
    assert "Potential interference" in finding.title
    assert "clash detected" not in finding.title.casefold()


def test_confidence_never_reaches_certainty_however_deep_the_overlap():
    massive = beam(low=(-50, -50, -50), high=(50, 50, 50))
    findings, _ = detect_interferences([massive, duct()], units=METRES)
    assert findings[0].confidence <= MAXIMUM_CONFIDENCE
    assert findings[0].confidence < 1.0


def test_a_shallow_overlap_is_less_confident_than_a_deep_one():
    shallow = duct(low=(0, 0, 3.38), high=(4.0, 0.5, 3.6))
    deep, _ = detect_interferences([beam(), duct()], units=METRES)
    thin, _ = detect_interferences([beam(), shallow], units=METRES)
    assert thin[0].confidence == BASE_CONFIDENCE
    assert deep[0].confidence > thin[0].confidence


def test_elements_that_only_touch_are_not_interfering():
    tray = element("CT1", "ELECTRICAL", (0, 0, 3.4), (4.0, 0.3, 3.9), "IfcCableCarrierSegment")
    findings, report = detect_interferences([beam(), tray], units=METRES)
    assert findings == []
    assert report["analysed"] is True


def test_a_sub_millimetre_overlap_is_treated_as_modelling_noise():
    grazing = duct(low=(0, 0, 3.3995), high=(4.0, 0.5, 3.9))
    assert detect_interferences([beam(), grazing], units=METRES)[0] == []


def test_separated_elements_produce_nothing():
    high_duct = duct(low=(0, 0, 6.0), high=(4.0, 0.5, 6.5))
    assert detect_interferences([beam(), high_duct], units=METRES)[0] == []


def test_two_structural_elements_are_not_paired_with_each_other():
    findings, report = detect_interferences([beam("B1"), beam("B2")], units=METRES)
    assert findings == []
    assert report["skippedReason"] == "NO_STRUCTURAL_AND_SERVICE_PAIR_AVAILABLE"


def test_services_overlapping_each_other_are_not_reported_by_this_rule():
    findings, _ = detect_interferences([duct("D1"), duct("D2")], units=METRES)
    assert findings == []


def test_architectural_elements_are_not_paired_with_services():
    wall = element("W1", "ARCHITECTURAL", (0, 0, 3.0), (0.3, 4.0, 3.4), "IfcWall")
    assert detect_interferences([wall, duct()], units=METRES)[0] == []


def test_a_model_with_no_geometry_at_all_says_so_rather_than_reporting_clean():
    blind = [element("B1", "STRUCTURAL", None, None), element("D1", "MECHANICAL", None, None)]
    findings, report = detect_interferences(blind, units=METRES)
    assert findings == []
    assert report["skippedReason"] == "NO_ELEMENT_GEOMETRY_AVAILABLE"
    assert report["elementsWithoutGeometry"] == 2


def test_elements_without_geometry_are_counted_not_guessed():
    findings, report = detect_interferences(
        [beam(), duct(), element("D2", "MECHANICAL", None, None, "IfcDuctSegment")],
        units=METRES,
    )
    assert len(findings) == 1
    assert report["elementsWithoutGeometry"] == 1


def test_a_millimetre_model_uses_millimetre_thresholds():
    findings, report = detect_interferences(
        [beam(low=(0, 0, 3000), high=(300, 4000, 3400)),
         duct(low=(0, 0, 3100), high=(4000, 500, 3600))],
        units={"LENGTHUNIT": "mm"},
    )
    assert len(findings) == 1
    assert findings[0].penetration_metres == pytest.approx(0.3)
    assert findings[0].severity == "HIGH"
    assert report["lengthUnit"] == "mm"


def test_a_millimetre_model_still_discards_noise():
    findings, _ = detect_interferences(
        [beam(low=(0, 0, 3000), high=(300, 4000, 3400)),
         duct(low=(0, 0, 3399.5), high=(4000, 500, 3600))],
        units={"LENGTHUNIT": "mm"},
    )
    assert findings == []


def test_an_unstated_length_unit_stops_the_analysis_instead_of_assuming_metres():
    findings, report = detect_interferences([beam(), duct()], units={})
    assert findings == []
    assert report["analysed"] is False
    assert report["skippedReason"] == "UNKNOWN_LENGTH_UNIT"


def test_no_findings_and_could_not_look_are_distinguishable():
    _, looked = detect_interferences([beam(), duct(low=(0, 0, 9), high=(1, 1, 9.5))], units=METRES)
    _, blind = detect_interferences([beam(), duct()], units=None)
    assert looked["analysed"] is True and looked["skippedReason"] is None
    assert blind["analysed"] is False and blind["skippedReason"]


@pytest.mark.parametrize("label, expected", [("m", 1.0), ("mm", 0.001), ("cm", 0.01), ("km", 1000.0)])
def test_known_units_scale_to_metres(label, expected):
    assert unit_scale({"LENGTHUNIT": label}) == expected


def test_an_unrecognised_unit_is_not_guessed():
    assert unit_scale({"LENGTHUNIT": "furlong"}) is None


@pytest.mark.parametrize("depth, expected", [(0.30, "HIGH"), (0.10, "HIGH"), (0.05, "MEDIUM"), (0.02, "LOW")])
def test_severity_follows_penetration_depth(depth, expected):
    service = duct(low=(0, 0, 3.4 - depth), high=(4.0, 0.5, 3.9))
    assert detect_interferences([beam(), service], units=METRES)[0][0].severity == expected


def test_worst_findings_are_listed_first():
    deep = duct("Deep", low=(0, 0, 3.1), high=(4.0, 0.5, 3.6))
    shallow = duct("Shallow", low=(0, 0, 3.38), high=(4.0, 0.5, 3.9))
    findings, _ = detect_interferences([beam(), shallow, deep], units=METRES)
    assert [item.service.name for item in findings] == ["Deep", "Shallow"]


def test_the_same_model_always_produces_the_same_order():
    items = [beam(), duct("D1"), duct("D2", low=(0, 0, 3.1), high=(4.0, 0.5, 3.6))]
    first, _ = detect_interferences(items, units=METRES)
    second, _ = detect_interferences(list(reversed(items)), units=METRES)
    assert [(f.structural.global_id, f.service.global_id) for f in first] \
        == [(f.structural.global_id, f.service.global_id) for f in second]


def test_a_pair_is_reported_once_not_from_both_sides():
    findings, _ = detect_interferences([beam(), duct()], units=METRES)
    assert len(findings) == 1


def test_the_queue_is_capped_so_a_bad_model_stays_reviewable():
    ducts = [duct(f"D{index}", low=(0, 0, 3.1), high=(4.0, 0.5, 3.6)) for index in range(40)]
    findings, report = detect_interferences([beam(), *ducts], units=METRES, max_findings=10)
    assert len(findings) == 10
    assert report["truncated"] is True


def test_a_large_model_does_not_compare_every_pair():
    beams = [beam(f"B{i}", low=(i * 10, 0, 3.0), high=(i * 10 + 0.3, 4.0, 3.4)) for i in range(300)]
    ducts = [duct(f"D{i}", low=(i * 10, 0, 3.1), high=(i * 10 + 1, 0.5, 3.6)) for i in range(300)]
    findings, report = detect_interferences([*beams, *ducts], units=METRES)
    assert len(findings) == 300
    assert report["comparisons"] < 5000
