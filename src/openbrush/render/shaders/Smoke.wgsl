// Port of Assets/Resources/Brushes/Basic/Smoke/Smoke.shader
// Desktop/main branch, NOTOOLKIT, non-audio (GetTime() via TimeOverride),
// SHADER_SCRIPTING_ON clip/dissolve, ODS/SELECTION_ON/mobile variants not
// ported. Particle quads use the shared ParticleVertex_t helpers from
// _common.wgsl; the world-space center is animated by Noise.cginc curl noise
// (curl_x/curl_y/curl_z and 2D simplex snoise in _common.wgsl).
//
// Unity category is Blend SrcAlpha One with AlphaTest Greater .01 and
// ColorMask RGB. The host maps the descriptor's m_BlendMode=2 to additive
// (One One), so the fragment premultiplies RGB by alpha to preserve the
// SrcAlpha One contribution and performs the alpha test on the final alpha.

struct VOut {
    @builtin(position) pos: vec4f,
    @location(0) color: vec4f,
    @location(1) uv: vec2f,
    @location(2) id: f32,
};

@vertex
fn vs_main(in: VIn, @builtin(vertex_index) vid: u32) -> VOut {
    var o: VOut;

    // v.color = TbVertToSrgb(v.color) (identity on desktop NOTOOLKIT).
    let vert_color = tb_vert_to_srgb(in.color);

    // ParticleVertex_t: corner=POSITION, center=NORMAL, uv0=(xy atlas uv,
    // z rotation, w birth time).
    let birth_time = in.uv0.w;
    let rotation = in.uv0.z;
    let half_size = get_particle_half_size(in.pos, in.normal, birth_time);
    var center_ws = model_point(in.normal);

    // Note: t = GetTime().y * _ScrollRate + v.color.a * 10 is computed in the
    // Unity source but never used; only time = GetTime().x * 5 feeds the curl.
    let time = get_time_override().x * 5.0;
    let freq = 0.1;
    let d = 30.0;
    let p = center_ws * freq + vec3f(time);
    var disp = vec3f(
        curl_x(p, d),
        curl_y(p, d),
        curl_z(p, d),
    );
    disp = disp * 5.0;  // kDecimetersToWorldUnits == 1.0
    // center_WS.xyz += mul(xf_CS, float4(disp, 0));
    center_ws = center_ws + (frame.model * vec4f(disp, 0.0)).xyz;

    let corner_ws = orient_particle_ws(
        center_ws, half_size, i32(vid), rotation);
    o.pos = frame.view_proj * vec4f(corner_ws, 1.0);

    o.color = vert_color;
    o.uv = transform_uv(in.uv0.xy, material.p__MainTex);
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

    let tex = textureSample(t_MainTex, s_linear, in.uv);
    var c = tex * in.color * material.p__TintColor;
    c = srgb_to_native(c);
    c.a = c.a * material.p__Opacity.x;
    // AlphaTest Greater .01
    if (c.a <= 0.01) {
        discard;
    }
    // Blend SrcAlpha One emulated under the host's additive One One blend.
    return vec4f(c.rgb * c.a, c.a);
}
