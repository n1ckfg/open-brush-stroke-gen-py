// Port of Assets/Resources/X/Brushes/Space/Space.shader
// Desktop/main branch: Blend One One / BlendOp Add,Min (approximated by the
// host additive One One blend), Lighting Off, Cull Off, NOTOOLKIT,
// SHADER_SCRIPTING_ON clip/dissolve, base Hdr.cginc encodeHdr pass-through.
// AUDIO_REACTIVE, ODS_RENDER/ODS_RENDER_CM, HDR_EMULATED/HDR_SIMPLE and mobile
// variants omitted. Uses Noise.cginc fbm(float2) and the true 3D simplex
// fbm(float3) overload ported into _common.wgsl (fbm2/fbm3).

struct VOut {
    @builtin(position) pos: vec4f,
    @location(0) color: vec4f,
    @location(1) uv: vec2f,
    @location(2) id: f32,
};

@vertex
fn vs_main(in: VIn, @builtin(vertex_index) vid: u32) -> VOut {
    var o: VOut;
    // PrepForOds no-op; v.color = TbVertToSrgb(v.color) (identity).
    o.pos = frame.view_proj * frame.model * vec4f(in.pos, 1.0);
    o.uv = transform_uv(in.uv0.xy, material.p__MainTex);
    o.color = in.color;
    o.id = f32(vid);
    return o;
}

@fragment
fn fs_main(in: VOut) -> @location(0) vec4f {
    if (clip_by_vertex_index(in.id)) {
        discard;
    }
    if (dissolve_dither(in.pos.xy)) {
        discard;
    }

    let analog_spread = 0.1;
    let gain = 10.0;
    let gain2 = 0.0;
    let t = get_time_override();

    let i_hsv = rgb_to_hsv(in.color.rgb);
    let primary_hue = i_hsv.x;
    let analog1_hue = fracf(primary_hue - analog_spread);
    let analog2_hue = fracf(primary_hue + analog_spread);

    let r = abs(in.uv.y * 2.0 - 1.0);

    let primary_raw = 0.2 * fbm2(in.uv + vec2f(t.x)) * gain + gain2;
    let analog1_raw = 0.2 * fbm3(vec3f(
        in.uv.x + 12.52, in.uv.y + 12.52, t.x * 5.2)) * gain + gain2;
    let analog2_raw = 0.2 * fbm3(vec3f(
        in.uv.x + 6.253, in.uv.y + 6.253, t.x * 0.8)) * gain + gain2;

    let primary_a = clamped_remap(
        0.0, 0.5,
        primary_raw, 0.0,
        r + fbm2(vec2f(t.x + 50.0, in.uv.x)) * 2.0,
    );
    let analog1_a = clamped_remap(
        0.2, 1.0,
        0.0, analog1_raw * 1.2,
        r,
    );
    let analog2_a = clamped_remap(
        0.2, 1.0,
        0.0, analog2_raw * 1.2,
        r,
    );

    var color = vec4f(0.0);
    color.a = primary_a + analog1_a + analog2_a;

    var final_hue = primary_a * primary_hue
        + analog1_a * analog1_hue
        + analog2_a * analog2_hue;
    final_hue /= color.a;

    var lum = 1.0 - r;
    var rfbm = fbm2(vec2f(in.uv.x, t.x));
    rfbm += 1.2;
    rfbm *= 0.8;
    // step(r, rfbm) == (rfbm >= r ? 1 : 0)
    lum *= step(r, rfbm);
    // smoothstep(rfbm, rfbm - .2, r) has reversed edges; HLSL computes the
    // rational saturate formula directly.
    lum *= hlsl_smoothstep(rfbm, rfbm - 0.2, r);

    let rgb = hsv_to_rgb(vec3f(final_hue, i_hsv.y, i_hsv.z * lum));
    color = vec4f(rgb, color.a);
    color = saturate_v4(color);
    color = bloom_color(color, material.p__EmissionGain.x);
    color = srgb_to_native(color);
    color = encode_hdr(color.rgb);
    return color;
}
