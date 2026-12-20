// Port of Assets/Resources/Brushes/Basic/Bubbles/Bubbles.shader
// Desktop/main GeniusParticles particle pass: Blend One One (descriptor
// m_BlendMode=2 additive), AlphaTest Greater .01, ColorMask RGB, Cull Off
// Lighting Off ZWrite Off, NOTOOLKIT TbVertToSrgb/SrgbToNative identity,
// SHADER_SCRIPTING_ON clip/dissolve. ParticleVertexWithSpread_t helpers handle
// spread from uv1.xyz origin, then scroll/jitter + curl displacement in canvas
// space and object-space camera-facing billboarding. SELECTION_ON not ported.

struct VOut {
    @builtin(position) pos: vec4f,
    @location(0) color: vec4f,
    @location(1) uv: vec2f,
    @location(2) id: f32,
};

fn bubbles_compute_displacement(
    seed: vec3f,
    time_offset: f32,
    now: vec4f,
) -> vec3f {
    let t = now.y * material.p__ScrollRate.x + time_offset;
    var jitter = vec3f(
        sin(t + now.y + seed.z * material.p__ScrollJitterFrequency.x),
        cos(t * 1.2 + now.y + seed.x * material.p__ScrollJitterFrequency.x),
        cos(t + now.y + seed.x * material.p__ScrollJitterFrequency.x),
    );
    jitter = jitter * material.p__ScrollJitterIntensity.x;

    let v = (seed + jitter) * 0.1 + vec3f(now.x * 5.0);
    let d = 30.0;
    let curl = vec3f(curl_x(v, d), curl_y(v, d), curl_z(v, d)) * 10.0;
    return (jitter + curl) * 1.0;  // kDecimetersToWorldUnits == 1.0
}

@vertex
fn vs_main(in: VIn, @builtin(vertex_index) vid: u32) -> VOut {
    var o: VOut;
    let now = get_time_override();
    let vert_color = tb_vert_to_srgb(in.color);

    let birth_time = in.uv0.w;
    let rotation = in.uv0.z;
    let half_size = get_particle_half_size(in.pos, in.normal, birth_time);
    let spread_prog = spread_progress(
        birth_time, material.p__SpreadRate.x);
    var center_os = spread_particle(in.normal, in.uv1.xyz, spread_prog);

    let disp_ss = spread_prog * bubbles_compute_displacement(
        center_os, 1.0, now);
    let disp_ws = (frame.model * vec4f(disp_ss, 0.0)).xyz;
    let disp_os = (frame.inv_model * vec4f(disp_ws, 0.0)).xyz;
    center_os = center_os + disp_os;

    let corner = orient_particle(center_os, half_size, i32(vid), rotation);
    o.pos = frame.view_proj * frame.model * vec4f(corner, 1.0);

    // Brighten up the bubbles: o.color = v.color; o.color.a = 1.
    o.color = vec4f(vert_color.rgb, 1.0);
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

    // RGB channels are affected by colour; texture alpha is the unaffected
    // fake "highlight" bubble term broadcast across RGB.
    let basecolor = in.color.rgb * tex.rgb;
    let highlightcolor = vec3f(tex.a);
    var color = vec4f(basecolor + highlightcolor, 1.0);
    color = srgb_to_native(color);
    let out = color * material.p__Opacity.x;

    // AlphaTest Greater .01 (ColorMask RGB leaves alpha unwritten in Unity).
    if (out.a <= 0.01) {
        discard;
    }
    return out;
}
