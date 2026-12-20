// Port of Assets/Resources/Brushes/Basic/Plasma/Plasma.shader
// Desktop/main pass: Blend One One (BlendOp Add, Min approximated by the
// renderer's additive One One blend), SHADER_SCRIPTING_ON clip/dissolve.
// NOT compiled variants: AUDIO_REACTIVE (deterministic non-audio timeline via
// GetTime), SELECTION_ON, HDR_EMULATED/HDR_SIMPLE (base Hdr.cginc pass-through
// encodeHdr). _MainTex_ST is applied in the vertex stage as TRANSFORM_TEX while
// the three procedural line lookups use the raw texture coordinates, matching
// the Unity tex2D(_MainTex, half2(us, vs)) calls.

struct VOut {
    @builtin(position) pos: vec4f,
    @location(0) uv: vec2f,
    @location(1) color: vec4f,
    @location(2) id: f32,
};

@vertex
fn vs_main(in: VIn, @builtin(vertex_index) vid: u32) -> VOut {
    var o: VOut;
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

    var color = in.color;
    color.a = saturate(color.a);

    // Tuning constants for 3 lines.
    let A = vec3f(0.55, 0.3, 0.7);
    let aRate = vec3f(1.2, 1.0, 1.33);
    let M = vec3f(1.0, 2.2, 1.5);
    let bRate = vec3f(1.5, 3.0, 2.25) + M * aRate;
    let LINE_POS: f32 = 0.5;
    let LINE_WIDTH: f32 = 0.012;

    let now = get_time_override().y;

    let us = A * in.uv.x - aRate * now;

    var tmp = M * A * in.uv.x - bRate * now;
    tmp = abs(vec3f(fracf(tmp.x), fracf(tmp.y), fracf(tmp.z)) - vec3f(0.5));
    var vs = in.uv.y + 0.4 * color.a * vec3f(1.0, -1.0, 1.0) * tmp;
    let sat_k = sin((PI / 2.0) * color.a);
    vs = saturate_v3(mix((vs - vec3f(0.5)) * 4.0, vs, vec3f(sat_k)));

    var tex = textureSample(t_MainTex, s_linear, vec2f(us.x, vs.x));
    tex = tex + textureSample(t_MainTex, s_linear, vec2f(us.y, vs.y));
    tex = tex + textureSample(t_MainTex, s_linear, vec2f(us.z, vs.z));

    // Render 3 procedural lines. pow(x, 2) in HLSL with a literal exponent is
    // an integer square; write q*q so negative bases do not produce NaNs.
    let q = (vs - vec3f(LINE_POS)) / LINE_WIDTH;
    let procline = vec3f(1.0) - saturate_v3(q * q);
    let procline_sum = dot(procline, vec3f(1.0));
    tex = tex + vec4f(procline_sum);

    // Adjust brightness; modulate by color.
    let bright = 0.8 * (1.0 + 30.0 * pow(1.0 - color.a, 5.0));
    tex = tex * bright;
    color.a = 1.0;

    let c = color * tex;
    let hdr = encode_hdr(c.rgb * c.a);
    return hdr * material.p__Opacity.x;
}
