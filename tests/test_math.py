"""Tests for math3d: vectors, quaternions, transforms, matrices, colors."""

from __future__ import annotations

import math

import pytest

from openbrush.math3d import (
    Color,
    Color32,
    HSLColor,
    Mat4,
    Quat,
    TrTransform,
    Vec2,
    Vec3,
    Vec4,
    decompose_matrix4x4,
)


def test_vec3_basic_ops():
    a = Vec3(1, 2, 3)
    b = Vec3(-1, 0.5, 2)
    assert a + b == Vec3(0, 2.5, 5)
    assert a - b == Vec3(2, 1.5, 1)
    assert a * 2 == Vec3(2, 4, 6)
    assert 2 * a == Vec3(2, 4, 6)
    assert Vec3.dot(a, b) == 6.0
    assert Vec3.cross(a, b) == Vec3(2.5, -5.0, 2.5)
    assert Vec3(3, 4, 0).magnitude == 5.0
    assert Vec3(3, 4, 0).normalized == Vec3(0.6, 0.8, 0.0)
    assert Vec3.zero.normalized == Vec3.zero
    assert Vec3.lerp(Vec3(0, 0, 0), Vec3(10, 0, 0), 0.25) == Vec3(2.5, 0, 0)
    assert Vec3.lerp(Vec3(0, 0, 0), Vec3(10, 0, 0), 2.0) == Vec3(10, 0, 0)
    assert isinstance(Vec3.forward, Vec3)


def test_vec3_slerp():
    a = Vec3(1, 0, 0)
    b = Vec3(0, 1, 0)
    mid = Vec3.slerp(a, b, 0.5)
    assert mid.x == pytest.approx(math.sqrt(0.5))
    assert mid.y == pytest.approx(math.sqrt(0.5))
    assert mid.magnitude == pytest.approx(1.0)


def test_vec2_vec4():
    v2 = Vec2(3, 4)
    assert v2.magnitude == 5.0
    assert v2.sqr_magnitude == 25.0
    v4 = Vec4(1, 2, 3, 4)
    assert v4 + Vec4(1, 1, 1, 1) == Vec4(2, 3, 4, 5)
    assert v4 * 2 == Vec4(2, 4, 6, 8)


def test_quat_rotation_semantics():
    q = Quat.angle_axis(90, Vec3.forward)
    v = q * Vec3.right
    assert v.x == pytest.approx(0.0, abs=1e-12)
    assert v.y == pytest.approx(1.0, abs=1e-12)
    assert v.z == pytest.approx(0.0, abs=1e-12)

    qx = Quat.angle_axis(90, Vec3.right)
    assert qx * Vec3.up == pytest.approx(Vec3(0, 0, 1), abs=1e-12)

    qy = Quat.angle_axis(90, Vec3.up)
    assert qy * Vec3.forward == pytest.approx(Vec3(1, 0, 0), abs=1e-12)

    # Composition order: (a * b) * v == a * (b * v)
    a = Quat.angle_axis(30, Vec3.up)
    b = Quat.angle_axis(70, Vec3.right)
    lhs = (a * b) * Vec3.forward
    rhs = a * (b * Vec3.forward)
    assert lhs == pytest.approx(rhs, abs=1e-12)


def test_quat_inverse_identity_and_look_rotation():
    q = Quat.angle_axis(37, Vec3(1, 2, 3))
    assert q * q.inverse() == pytest.approx(Quat.identity, abs=1e-12)
    assert q * Quat.identity == pytest.approx(q, abs=1e-12)
    assert Quat.identity * Vec3(1, 2, 3) == Vec3(1, 2, 3)

    look = Quat.look_rotation(Vec3.forward, Vec3.up)
    assert look * Vec3.forward == pytest.approx(Vec3.forward, abs=1e-12)
    assert look * Vec3.up == pytest.approx(Vec3.up, abs=1e-12)
    assert look * Vec3.right == pytest.approx(Vec3.right, abs=1e-12)

    # LookRotation(forward, target_up) aligns forward with first arg and
    # keeps local up as close as possible to second arg.
    q2 = Quat.look_rotation(Vec3(1, 0, 0), Vec3.up)
    assert q2 * Vec3.forward == pytest.approx(Vec3(1, 0, 0), abs=1e-12)
    assert q2 * Vec3.up == pytest.approx(Vec3(0, 1, 0), abs=1e-12)


def test_quat_from_rotation_matrix_roundtrip():
    q = Quat.angle_axis(37, Vec3(1, 2, 3))
    # Reconstruct matrix columns from rotated basis vectors and convert back.
    basis = [q * Vec3.right, q * Vec3.up, q * Vec3.forward]
    m = [basis[c][r] for r in range(3) for c in range(3)]
    q2 = Quat.from_rotation_matrix(*m)
    assert abs(Quat.dot(q, q2)) == pytest.approx(1.0, abs=1e-10)


def test_trtransform_composition_and_inverse():
    t = TrTransform.T(Vec3(1, 2, 3))
    r = TrTransform.R(Quat.angle_axis(90, Vec3.up))
    s = TrTransform.S(2.0)
    xf = t * r * s

    p = Vec3(1, 0, 0)
    # MultiplyPoint uses T * R * S.
    got = xf.MultiplyPoint(p)
    assert got == pytest.approx(Vec3(1, 2, 1), abs=1e-12)
    # TRS helper matches composition.
    xf2 = TrTransform.TRS(Vec3(1, 2, 3), Quat.angle_axis(90, Vec3.up), 2.0)
    assert xf2.MultiplyPoint(p) == pytest.approx(got, abs=1e-12)
    assert xf2.MultiplyVector(Vec3(1, 0, 0)) == pytest.approx(Vec3(0, 0, -2), abs=1e-12)

    inv = xf.inverse
    assert inv.MultiplyPoint(got) == pytest.approx(p, abs=1e-12)
    assert (xf * inv).translation == pytest.approx(Vec3.zero, abs=1e-12)
    assert (inv * xf).translation == pytest.approx(Vec3.zero, abs=1e-12)
    assert (xf * inv).rotation == pytest.approx(Quat.identity, abs=1e-12)
    assert (xf * inv).scale == pytest.approx(1.0, abs=1e-12)

    # Composition translation: a.rotation * (a.scale * b.translation) + a.translation.
    a = TrTransform.TRS(Vec3(10, 0, 0), Quat.angle_axis(90, Vec3.up), 3.0)
    b = TrTransform.TRS(Vec3(0, 0, 1), Quat.angle_axis(45, Vec3.up), 2.0)
    ab = a * b
    assert ab.scale == pytest.approx(6.0)
    assert ab.translation == pytest.approx(Vec3(13, 0, 0), abs=1e-12)
    v = Vec3(1, 0, 0)
    assert a.MultiplyPoint(b.MultiplyPoint(v)) == pytest.approx(ab.MultiplyPoint(v), abs=1e-12)


def test_trtransform_approximately_and_identity():
    assert TrTransform.identity.multiply_point(Vec3(4, 5, 6)) == Vec3(4, 5, 6)
    a = TrTransform.T(Vec3(1, 2, 3))
    b = TrTransform.T(Vec3(1, 2, 3))
    assert TrTransform.approximately(a, b)
    assert not TrTransform.approximately(a, TrTransform.T(Vec3(1, 2, 3.5)))


def test_mat4_and_decompose():
    q = Quat.angle_axis(90, Vec3.up)
    xf = TrTransform.TRS(Vec3(1, 2, 3), q, 2.0)
    m = xf.to_matrix4x4()
    assert isinstance(m, Mat4)
    assert m.multiply_point(Vec3(1, 0, 0)) == pytest.approx(
        xf.MultiplyPoint(Vec3(1, 0, 0)), abs=1e-12
    )
    t, r, s = decompose_matrix4x4(m)
    assert t == pytest.approx(Vec3(1, 2, 3), abs=1e-12)
    assert abs(s) == pytest.approx(2.0, abs=1e-12)
    assert abs(Quat.dot(r, q)) == pytest.approx(1.0, abs=1e-10)

    # Negative uniform scale is detected by triple product.
    mn = TrTransform.TRS(Vec3(0, 0, 0), Quat.identity, -2.0).to_matrix4x4()
    t2, r2, s2 = decompose_matrix4x4(mn)
    assert t2 == pytest.approx(Vec3.zero)
    assert s2 == pytest.approx(-2.0, abs=1e-12)
    assert abs(Quat.dot(r2, Quat.identity)) == pytest.approx(1.0, abs=1e-10)


def test_color32_float_conversion_truncates():
    c = Color(0.5, 1.0, 0.0, 0.25)
    c32 = c.to_color32()
    assert isinstance(c32, Color32)
    assert (c32.r, c32.g, c32.b, c32.a) == (127, 255, 0, 63)
    assert c32.to_color().r == pytest.approx(127 / 255.0)
    assert Color32.from_color(Color(1, 0, 0, 1)) == Color32(255, 0, 0, 255)
    assert Color32(300, -5, 10, 20) == Color32(255, 0, 10, 20)
    assert Color32.white.r == 255 and Color32.white.a == 255


def test_hsl_color_roundtrip_and_hue_shift():
    for c in [Color32(0, 0, 255, 255), Color32(255, 0, 0, 128), Color32(40, 200, 100, 255)]:
        hsl = HSLColor.from_color32(c)
        assert HSLColor.from_color(c.to_color()).h == pytest.approx(hsl.h, abs=1e-9)
        back = hsl.to_color32()
        assert (back.r, back.g, back.b) == pytest.approx((c.r, c.g, c.b), abs=1)
        assert back.a == c.a

    # Blue shifted by +120 degrees becomes red.
    hsl = HSLColor.from_color32(Color32.blue)
    hsl.hue_degrees += 120.0
    assert hsl.to_color32() == Color32(255, 0, 0, 255)

    # Negative hue wraps into [0, 6).
    h = HSLColor(-1.0, 1.0, 0.5, 1.0)
    assert 0.0 <= h.h < 6.0
    assert h.hue01 == pytest.approx(5.0 / 6.0)

    # Grayscale saturation 0 stays gray.
    g = HSLColor.from_color(Color(0.5, 0.5, 0.5, 1.0))
    assert g.s == 0.0
    assert g.to_color().r == pytest.approx(0.5)

    # HSV -> HSL and back for representative values.
    for hh, ss, vv in [(0.0, 1.0, 1.0), (1.5, 0.6, 0.8), (4.2, 0.25, 0.4), (5.5, 0.0, 1.0)]:
        hsl2 = HSLColor.from_hsv(hh, ss, vv, 0.75)
        oh, os, ov = hsl2.to_hsv()
        assert oh == pytest.approx(hh, abs=1e-9)
        assert os == pytest.approx(ss, abs=1e-9)
        assert ov == pytest.approx(vv, abs=1e-9)
        assert hsl2.a == 0.75
