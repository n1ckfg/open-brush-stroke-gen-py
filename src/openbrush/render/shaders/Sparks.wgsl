// Port of Assets/Resources/X/Brushes/Sparks/Sparks.shader
// (Desktop/main branch: additive particle/streak shader, Cull Off, Lighting Off,
// Hdr.cginc encode_hdr, Brush.cginc bloomColor not used, SHADER_SCRIPTING_ON
// clip/dissolve, TimeOverride GetTime().w, _MainTex_ST applied in vertex.)
//
// The vertex displacement uses TEXCOORD0.x ^ _DisplacementExponent along the
// vertex normal. The fragment distorts U, scrolls texture bands using
// GetTime().w * _Speed, randomizes each tube row by row ID, wraps U in
// 0.._Speed, zeroes texels outside u in [0,1], and applies the emission bloom
// falloff along the distorted U coordinate.

struct VOut {
    @builtin(position) pos: vec4f,
    @location(0) uv: vec2f,
    @location(1) color: vec4f,
    @location(2) id: f32,
};

fn rand_1_05(uv: vec2f) -> f32 {
    let n = fracf(sin(dot(uv, vec2f(12.9898, 78.233) * 2.0)) * 50.0);
    return abs(n + n) * 0.75;
}

@vertex
fn vs_main(in: VIn, @builtin(vertex_index) vid: u32) -> VOut {
    var o: VOut;
    let color_srgb = tb_vert_to_srgb(in.color);
    let u_pos = max(in.uv0.x, 0.0);
    let displacement = pow(u_pos, material.p__DisplacementExponent.x);
    let local_pos = in.pos
        + in.normal * displacement * material.p__DisplacementAmount.x;
    let wp = model_point(local_pos);
    o.pos = frame.view_proj * vec4f(wp, 1.0);
    o.uv = transform_uv(in.uv0.xy, material.p__MainTex);
    o.color = tb_vert_to_native(color_srgb);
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

    var tc = in.uv;
    // Slow down toward the end of the stroke by clumping UVs.
    tc.x = pow(max(tc.x, 0.0), material.p__StretchDistortionExponent.x);

    let u_scale = material.p__Speed.x;
    let t = fmodf(get_time_override().w * u_scale, u_scale);

    let uvs = tc;
    var u = uvs.x * u_scale - t;

    // Face/row ID from V; integer truncation matches the HLSL cast.
    let row_id = f32(i32(uvs.y * material.p__NumSides.x));
    let rand = rand_1_05(vec2f(row_id, row_id));
    u += rand * u_scale;
    u = fmodf(u, u_scale);

    let v = uvs.y * material.p__NumSides.x;
    var tex = textureSample(t_MainTex, s_linear, vec2f(u, v));
    if (u < 0.0 || u > 1.0) {
        tex = vec4f(0.0);
    }

    let bloom = exp(material.p__EmissionGain.x * 5.0) * (1.0 - tc.x);
    let color = in.color * tex * bloom;
    var hdr = encode_hdr(color.rgb * color.a);
    hdr = srgb_to_native(hdr);
    return hdr * material.p__Dissolve.x;
}
