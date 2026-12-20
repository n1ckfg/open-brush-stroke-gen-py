"""Tests for the StatelessRng port (Assets/Scripts/Util/StatelessRng.cs)."""

from __future__ import annotations

import math
import struct

import pytest

from openbrush.math3d import Quat, Vec2, Vec3
from openbrush.rng import StatelessRng, _f32


def test_lowbias32_known_vectors():
    # Pure 32-bit hash checks against the reference algorithm.
    assert StatelessRng.lowbias32(0) == 0
    assert StatelessRng.lowbias32(0xFFFFFFFF) == 0x6768824A
    assert StatelessRng.lowbias32(12345) == StatelessRng.lowbias32(12345)


def test_in01_reference_values():
    r = StatelessRng(0)
    expected = [
        0.0,
        0.40834909677505493,
        0.8166981935501099,
        0.32791006565093994,
        0.8495845198631287,
        0.36044055223464966,
    ]
    for salt, want in enumerate(expected):
        got = r.In01(salt)
        assert got == pytest.approx(want, rel=0, abs=1e-15)
        # Exactly representable as float32, as C# returns float.
        assert got == _f32(got)


def test_in01_seed_vectors_and_salt_wrap():
    r = StatelessRng(12345)
    want = [0.5671232342720032, 0.7032278180122375, 0.3805638551712036, 0.9844954609870911]
    assert [r.In01(i) for i in range(4)] == want

    # Salt is cast to uint before xoring with seed; negative salts wrap.
    rn = StatelessRng(-1)
    assert rn.seed == -1
    assert rn.In01(0) == StatelessRng(0xFFFFFFFF).In01(0)
    assert rn.In01(-1) == StatelessRng(0xFFFFFFFF ^ 0xFFFFFFFF).In01(0)


def test_in01_deterministic_and_stateless():
    a = StatelessRng(987654321)
    first = [a.In01(s) for s in range(64)]
    # Repeated/interleaved calls return identical values (no internal state).
    second = [a.In01(s) for s in reversed(range(64))][::-1]
    assert first == second
    assert len(set(first)) > 50
    assert all(0.0 <= v < 1.0 for v in first)


def test_uint32_to_float01_clamps_below_one():
    assert StatelessRng.UInt32ToFloat01(0) == 0.0
    assert StatelessRng.UInt32ToFloat01(0xFFFFFFFF) == StatelessRng.kLargestFloatLessThanOne
    assert StatelessRng.kLargestFloatLessThanOne == _f32(1.0 - 2.0 ** -24)


def test_range_and_int_range():
    r = StatelessRng(0)
    v = r.InRange(3, -2.5, 4.25)
    assert v == pytest.approx(-0.286607027053833, rel=0, abs=1e-6)
    assert all(-2.5 <= r.InRange(s, -2.5, 4.25) <= 4.25 for s in range(100))
    for s in range(100):
        iv = r.InIntRange(s, -10, 11)
        assert isinstance(iv, int)
        assert -10 <= iv <= 10
    assert r.InIntRange(3, -10, 11) == -4
    # Degenerate range stays on minimum.
    assert r.InRange(0, 3.0, 3.0) == 3.0


def test_circle_sphere_and_rotation():
    r = StatelessRng(0)
    c = r.OnUnitCircle(5)
    assert isinstance(c, Vec2)
    assert abs(c.sqr_magnitude - 1.0) < 1e-5

    ic = r.InUnitCircle(5)
    assert ic.magnitude <= 1.0001
    assert ic == pytest.approx(Vec2(0.6225512008015173, -0.5179286359003186), abs=1e-9)

    s = r.OnUnitSphere(5)
    assert isinstance(s, Vec3)
    assert abs(s.sqr_magnitude - 1.0) < 1e-5
    assert s == pytest.approx(
        Vec3(-0.53564453125, -0.7969802021980286, -0.2791188955307007), abs=1e-9
    )

    ins = r.InUnitSphere(5)
    assert ins.magnitude <= 1.0001
    assert ins == pytest.approx(
        Vec3(-0.4467691032914445, -0.6647433316384621, -0.23280681756787658), abs=1e-9
    )

    q = r.Rotation(7)
    assert isinstance(q, Quat)
    assert abs(q.magnitude - 1.0) < 1e-6
    # Determinism.
    assert q == StatelessRng(0).Rotation(7)


def test_float32_arithmetic_semantics():
    # InRange uses float32 subtraction/multiply/add, matching C# float math.
    r = StatelessRng(42)
    for salt in range(20):
        val = r.InRange(salt, 0.0, 1.0)
        assert val == _f32(val)
