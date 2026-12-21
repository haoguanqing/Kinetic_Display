import copy
import json

import pytest

from kinetic.calibration import (
    Calibration,
    CalibrationError,
    PositionCalibration,
    height_to_mm,
    load_calibration,
    mm_to_us,
    parse_calibration,
    save_calibration,
    to_json_obj,
)

# Eight positions. The channel map is reversed (position p drives channel 7 - p), position 0 has a
# reversed pulse pair, and the shared range is [12.0, 29.0]: the highest retracted height is
# position 1's, the lowest extended height is position 2's.
RETRACTED_MM = [10.0, 12.0, 10.5, 11.0, 10.0, 10.0, 10.0, 10.0]
EXTENDED_MM = [30.0, 30.0, 29.0, 31.0, 30.0, 30.0, 30.0, 30.0]


def entry(p):
    return {
        "position": p,
        "channel": 7 - p,
        "retracted_us": 2000.0 if p == 0 else 1000.0,
        "extended_us": 1000.0 if p == 0 else 2000.0,
        "retracted_mm": RETRACTED_MM[p],
        "extended_mm": EXTENDED_MM[p],
    }


FULL = {"version": 1, "positions": [entry(p) for p in range(8)], "shared_range_mm": [12.0, 29.0]}


def full():
    return copy.deepcopy(FULL)


# --- height -> mm -> us ------------------------------------------------------


def test_height_to_mm_endpoints_are_exact():
    assert height_to_mm(0, 12.4, 30.8) == 12.4
    assert height_to_mm(1, 12.4, 30.8) == 30.8
    assert height_to_mm(0.0, 0.1, 0.7) == 0.1
    assert height_to_mm(1.0, 0.1, 0.7) == 0.7


def test_height_to_mm_midpoint():
    assert height_to_mm(0.5, 10.0, 30.0) == 20.0
    assert height_to_mm(0.25, 10.0, 30.0) == 15.0


@pytest.mark.parametrize("height", [-0.01, 1.01, float("nan"), float("inf"), True, "0.5", None, 10**400])
def test_height_to_mm_rejects(height):
    with pytest.raises(ValueError):
        height_to_mm(height, 10.0, 30.0)


def test_mm_to_us_endpoints_are_exact():
    assert mm_to_us(12.0, 12.0, 32.0, 1200.0, 1800.0) == 1200.0
    assert mm_to_us(32.0, 12.0, 32.0, 1200.0, 1800.0) == 1800.0


def test_mm_to_us_interior():
    # f = (17 - 12) / 20 = 0.25
    assert mm_to_us(17.0, 12.0, 32.0, 1200.0, 1800.0) == pytest.approx(1350.0)


def test_mm_to_us_reversed_pulse_pair():
    # The extended pulse is numerically smaller: 0.75 * 1800 + 0.25 * 1200
    assert mm_to_us(17.0, 12.0, 32.0, 1800.0, 1200.0) == pytest.approx(1650.0)
    assert mm_to_us(12.0, 12.0, 32.0, 1800.0, 1200.0) == 1800.0
    assert mm_to_us(32.0, 12.0, 32.0, 1800.0, 1200.0) == 1200.0


@pytest.mark.parametrize("mm", [11.9, 32.1, float("nan")])
def test_mm_to_us_outside_the_channel(mm):
    with pytest.raises(ValueError):
        mm_to_us(mm, 12.0, 32.0, 1200.0, 1800.0)


# --- shared range and channel map --------------------------------------------


def test_shared_range_is_the_overlap():
    cal = parse_calibration(full())
    assert cal.complete
    assert cal.shared_range_mm == (12.0, 29.0)


def test_targets_follow_the_channel_map():
    cal = parse_calibration(full())
    # Height 0 is 12.0 mm: exactly position 1's retracted end (channel 6).
    # Position 0 (channel 7): f = (12 - 10) / 20 = 0.1 on a reversed pair: 0.9 * 2000 + 0.1 * 1000.
    lows = cal.targets_us([0.0] * 8)
    assert lows[6] == 1000.0
    assert lows[7] == pytest.approx(1900.0)
    # Height 1 is 29.0 mm: exactly position 2's extended end (channel 5).
    # Position 3 (channel 4): f = (29 - 11) / 20 = 0.9: 0.1 * 1000 + 0.9 * 2000.
    highs = cal.targets_us([1.0] * 8)
    assert highs[5] == 2000.0
    assert highs[4] == pytest.approx(1900.0)
    assert len(lows) == len(highs) == 8


def test_targets_mid_height_on_every_channel():
    cal = parse_calibration(full())
    # Height 0.5 is 20.5 mm. Position 4 (channel 3): f = 10.5 / 20 = 0.525 -> 1525.
    # Position 0 (channel 7): f = 0.525 on 2000 -> 1000 -> 1475.
    mids = cal.targets_us([0.5] * 8)
    assert mids[3] == pytest.approx(1525.0)
    assert mids[7] == pytest.approx(1475.0)


@pytest.mark.parametrize("heights", [[0.5] * 7, [0.5] * 9, [0.5] * 7 + [1.5], [0.5] * 7 + [float("nan")]])
def test_targets_reject_bad_heights(heights):
    with pytest.raises(ValueError):
        parse_calibration(full()).targets_us(heights)


def test_targets_need_all_eight_positions():
    data = full()
    del data["positions"][3]
    data["shared_range_mm"] = None
    cal = parse_calibration(data)
    assert not cal.complete
    assert cal.shared_range_mm is None
    with pytest.raises(CalibrationError):
        cal.targets_us([0.5] * 8)


def test_no_overlap_is_rejected():
    data = full()
    data["positions"][1]["retracted_mm"] = 29.5
    data["positions"][1]["extended_mm"] = 40.0
    with pytest.raises(CalibrationError, match="overlap"):
        parse_calibration(data)


# --- loader validation -------------------------------------------------------


def test_partial_file_loads():
    data = {"version": 1, "positions": [entry(0)], "shared_range_mm": None}
    cal = parse_calibration(data)
    assert [e.position for e in cal.positions] == [0]


def test_empty_file_loads():
    cal = parse_calibration({"version": 1, "positions": [], "shared_range_mm": None})
    assert cal.positions == ()


def test_quarter_microsecond_pulses_are_accepted():
    data = full()
    data["positions"][1].update(retracted_us=1000.25, extended_us=1999.75, mid_us=1500.5, mid_mm=21.0)
    entry1 = parse_calibration(data).positions[1]
    assert (entry1.retracted_us, entry1.extended_us, entry1.mid_us) == (1000.25, 1999.75, 1500.5)


def test_mid_point_is_optional_and_kept():
    data = full()
    data["positions"][2].update(mid_us=1500.0, mid_mm=19.8)
    cal = parse_calibration(data)
    assert cal.positions[2].mid_us == 1500.0
    assert cal.positions[2].mid_mm == 19.8


def mutated(change):
    data = full()
    change(data)
    return data


def set_entry(p, **fields):
    return lambda d: d["positions"][p].update(fields)


def del_entry_key(p, key):
    return lambda d: d["positions"][p].pop(key)


@pytest.mark.parametrize(
    "data",
    [
        [],
        None,
        mutated(lambda d: d.update(extra=1)),
        mutated(lambda d: d.pop("version")),
        mutated(lambda d: d.update(version=2)),
        mutated(lambda d: d.update(version=True)),
        mutated(lambda d: d.update(positions={})),
        mutated(lambda d: d["positions"].append(5)),
        mutated(set_entry(0, extra=1)),
        mutated(del_entry_key(0, "extended_mm")),
        mutated(set_entry(0, position=8)),
        mutated(set_entry(0, position=-1)),
        mutated(set_entry(0, position=True)),
        mutated(set_entry(0, position=0.0)),
        mutated(set_entry(0, channel=8)),
        mutated(set_entry(0, channel="7")),
        mutated(set_entry(1, position=0)),  # duplicate position
        mutated(set_entry(1, channel=7)),  # duplicate channel
        mutated(set_entry(0, retracted_mm=30.0)),  # extended must be above retracted
        mutated(set_entry(0, retracted_mm=31.0)),
        mutated(set_entry(0, extended_us=2000.0)),  # equal pulses
        mutated(set_entry(0, retracted_us=0.0)),
        mutated(set_entry(0, retracted_us=-1500.0)),
        mutated(set_entry(0, retracted_us=4096.0)),
        # Pulses must be whole quarter-microseconds, so the file holds exactly what is sent.
        mutated(set_entry(0, retracted_us=1500.04)),
        mutated(set_entry(0, extended_us=1000.1)),
        mutated(set_entry(0, retracted_us=0.1)),
        mutated(set_entry(0, mid_us=1500.1, mid_mm=20.0)),
        mutated(set_entry(0, retracted_mm=float("nan"))),
        mutated(set_entry(0, retracted_mm=float("inf"))),
        mutated(set_entry(0, retracted_mm=10**400)),
        mutated(set_entry(0, retracted_mm=False)),
        mutated(set_entry(0, retracted_mm="10")),
        mutated(set_entry(0, mid_us=1500.0)),  # mid pair incomplete
        mutated(set_entry(0, mid_mm=20.0)),
        mutated(set_entry(0, mid_us=2100.0, mid_mm=20.0)),  # mid pulse outside the pair
        mutated(set_entry(0, mid_us=1000.0, mid_mm=20.0)),  # on an endpoint
        mutated(set_entry(0, mid_us=1500.0, mid_mm=30.0)),  # mid mm outside
        mutated(set_entry(0, mid_us=1500.0, mid_mm=None)),
        mutated(lambda d: d.update(shared_range_mm=[12.0, 29.5])),  # disagrees with the data
        mutated(lambda d: d.update(shared_range_mm=None)),  # missing when complete
        mutated(lambda d: d.update(shared_range_mm=[12.0])),
        mutated(lambda d: d.update(shared_range_mm=(12.0, 29.0))),
        mutated(lambda d: d.pop("shared_range_mm")),
        {"version": 1, "positions": [entry(0)], "shared_range_mm": [10.0, 30.0]},  # incomplete: must be null
    ],
)
def test_rejects_invalid_files(data):
    with pytest.raises(CalibrationError):
        parse_calibration(data)


def test_calibration_error_is_a_value_error():
    assert issubclass(CalibrationError, ValueError)


def test_constructing_an_invalid_position_raises():
    with pytest.raises(CalibrationError):
        PositionCalibration(
            position=0, channel=0, retracted_us=1500.0, extended_us=1500.0, retracted_mm=10.0, extended_mm=30.0
        )


def test_with_position_replaces_and_checks_channels():
    cal = parse_calibration({"version": 1, "positions": [entry(0), entry(1)], "shared_range_mm": None})
    moved = PositionCalibration(**{**entry(0), "retracted_mm": 9.0})
    updated = cal.with_position(moved)
    assert [e.retracted_mm for e in updated.positions] == [9.0, 12.0]
    clash = PositionCalibration(**{**entry(2), "channel": 6})  # channel 6 belongs to position 1
    with pytest.raises(CalibrationError, match="channel"):
        cal.with_position(clash)


# --- files ---------------------------------------------------------------------


def test_load_reads_utf8_json(tmp_path):
    path = tmp_path / "calibration.json"
    path.write_text(json.dumps(FULL), encoding="utf-8")
    assert load_calibration(path).shared_range_mm == (12.0, 29.0)


@pytest.mark.parametrize("text", ["{", "", "[" * 100_000, '{"version": 1, "version": NaN', "\ufeff{}"])
def test_load_rejects_unparseable_files(tmp_path, text):
    path = tmp_path / "calibration.json"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(CalibrationError):
        load_calibration(path)


@pytest.mark.parametrize(
    "text",
    [
        '{"version": 1, "version": 1, "positions": [], "shared_range_mm": null}',
        '{"version": 1, "positions": [{"position": 0, "channel": 0, "channel": 1, "retracted_us": 1000,'
        ' "extended_us": 2000, "retracted_mm": 10, "extended_mm": 30}], "shared_range_mm": null}',
    ],
)
def test_load_rejects_duplicate_keys(tmp_path, text):
    # json.loads would silently keep the last value; a calibration file must not be ambiguous.
    path = tmp_path / "calibration.json"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(CalibrationError, match="duplicate"):
        load_calibration(path)


def test_load_rejects_non_utf8(tmp_path):
    path = tmp_path / "calibration.json"
    path.write_bytes(b'{"version": 1, "positions": [], "shared_range_mm": null, "\xff": 0}')
    with pytest.raises(CalibrationError):
        load_calibration(path)


def test_load_missing_file_raises_file_not_found(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_calibration(tmp_path / "missing.json")


def test_save_round_trips_and_writes_the_shared_range(tmp_path):
    data = full()
    data["positions"][2].update(mid_us=1500.0, mid_mm=19.8)
    cal = parse_calibration(data)
    path = tmp_path / "calibration" / "calibration.json"
    save_calibration(path, cal)
    raw = path.read_bytes()
    assert raw.endswith(b"}\n")
    assert b"\r\n" not in raw
    assert json.loads(raw.decode("utf-8")) == data
    assert load_calibration(path) == cal
    assert list(tmp_path.joinpath("calibration").iterdir()) == [path]  # no temp file left behind


def test_to_json_obj_of_partial_has_null_range():
    cal = parse_calibration({"version": 1, "positions": [entry(3)], "shared_range_mm": None})
    assert to_json_obj(cal) == {"version": 1, "positions": [entry(3)], "shared_range_mm": None}


def test_empty_calibration():
    assert Calibration().positions == ()
