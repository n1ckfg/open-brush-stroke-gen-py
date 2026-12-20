// Port of Assets/Resources/Brushes/Basic/Embers/Embers.shader
// Desktop/main GeniusParticles particle pass: Blend One One / BlendOp Add,Min
// (descriptor m_BlendMode=2 additive), Cull Off Lighting Off ZWrite Off,
// NOTOOLKIT TbVertToSrgb identity, SHADER_SCRIPTING_ON clip/dissolve, Hdr
// encodeHdr pass-through. ParticleVertexWithSpread_t helpers align quads and
// spread from uv1.xyz origin using uv0.z rotation / uv0.w birth time. AUDIO
// FFT, SELECTION_ON and HDR_EMULATED/HDR_SIMPLE are not ported.

struct VOut {
    @builtin(position) pos: vec4f,
    @location(0) color: vec4f,
    @location(1) uv: vec2f,
    @location(2) id: f32,
};

fn embers_compute_displacement(
    pos: vec3f,
    seed: f32,
    t01: f32,
    now: vec4f,
) -> vec3f {
    let t2 = now.y;
    var disp_vec = vec4f(material.p__ScrollDistance.xyz, 0.0) * t01;
    disp_vec.x = disp_vec.x + sin(
        t01 * material.p__ScrollJitterFrequency.x + seed * 100.0 + t2 + pos.z
    ) * material.p__ScrollJitterIntensity.x;
    disp_vec.y = disp_vec.y + (hlsl_fmod(seed * 100.0, 1.0) - 0.5) *
        material.p__ScrollDistance.y * t01;
    disp_vec.z = disp_vec.z + cos(
        t01 * material.p__ScrollJitterFrequency.x + seed * 100.0 + t2 + pos.x
    ) * material.p__ScrollJitterIntensity.x;
    return disp_vec.xyz * 1.0;  // kDecimetersToWorldUnits == 1.0
}

@vertex
fn vs_main(in: VIn, @builtin(vertex_index) vid: u32) -> VOut {
    var o: VOut;
    let now = get_time_override();
    var vert_color = tb_vert_to_srgb(in.color);

    // Used as a random-ish seed for various calculations.
    let seed = vert_color.a;
    let t01 = hlsl_fmod(now.y * material.p__ScrollRate.x + seed * 10.0, 1.0);
    let birth_time = in.uv0.w;
    let rotation = in.uv0.z;
    let half_size = get_particle_half_size(in.pos, in.normal, birth_time);
    let spread_progress_v = spread_progress(
        birth_time, material.p__SpreadRate.x);
    let center_os = spread_particle(
        in.normal, in.uv1.xyz, spread_progress_v);
    var disp = embers_compute_displacement(
        center_os, seed, t01, now);
    disp = spread_progress_v * disp;

    // Ramp color from bright to dark over particle lifetime.
    let incolor = vert_color.rgb;
    let t_minus_1 = 1.0 - t01;
    let sparkle = pow(abs(sin(now.y * 3.0 + seed * 10.0)), 30.0);
    vert_color = vec4f(
        vert_color.rgb + vec3f(pow(t_minus_1, 10.0)) * incolor * 200.0,
        vert_color.a,
    );
    vert_color = vec4f(
        vert_color.rgb + incolor * sparkle * 50.0,
        vert_color.a,
    );
    // Dim over lifetime.
    vert_color = vec4f(
        vert_color.rgb * incolor * vec3f(pow(1.0 - t01, 2.0)) * 5.0,
        vert_color.a,
    );

    // Displacement is in scene space (xf_CS is the canvas transform).
    var center_ws = model_point(center_os);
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

    let tex_col = textureSample(t_MainTex, s_linear, in.uv);
    let color = 2.0 * in.color * material.p__TintColor * tex_col;
    var out = encode_hdr(color.rgb * color.a);
    out = srgb_to_native(out);
    return out * material.p__Dissolve.x;
}
