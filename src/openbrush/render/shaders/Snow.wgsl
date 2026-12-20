// Port of Assets/Resources/Brushes/Basic/Snow/Snow.shader
// Desktop/main pass: particle quads with spread from uv1 origin, scroll/
// jitter displacement in canvas space (xf_CS), camera-facing billboard via
// Particles.cginc helpers, pulsing alpha, _MainTex * _TintColor * vertex color.
// SHADER_SCRIPTING_ON clip/dissolve. AUDIO_REACTIVE not compiled: deterministic
// non-audio branch (o.color = v.color, no waveform modulation).
// GetTime() uses the TimeOverride SHADER_SCRIPTING_ON helper for scroll/jitter;
// Particles.cginc _ParticleUnpackTime/SpreadProgress use _Time.y (frame.time),
// matching the shared helpers in _common.wgsl.

struct VOut {
    @builtin(position) pos: vec4f,
    @location(0) uv: vec2f,
    @location(1) color: vec4f,
    @location(2) id: f32,
};

@vertex
fn vs_main(in: VIn, @builtin(vertex_index) vid: u32) -> VOut {
    var o: VOut;

    let vert_color = tb_vert_to_srgb(in.color);
    let birth_time = in.uv0.w;
    let rotation = in.uv0.z;
    let half_size = get_particle_half_size(in.pos, in.normal, birth_time);
    let spread = spread_progress(birth_time, material.p__SpreadRate.x);
    let center_os = spread_particle(in.normal, in.uv1.xyz, spread);
    var center_ws = model_point(center_os);

    // Custom vertex animation (GetTime().y == TimeOverride SHADER_SCRIPTING_ON).
    let now = get_time_override().y;
    let t = fmodf(now * material.p__ScrollRate.x + vert_color.a, 1.0);
    var disp = (t - 0.5) * material.p__ScrollDistance.xyz;
    disp.x = disp.x + sin(
        t * material.p__ScrollJitterFrequency.x + now
    ) * material.p__ScrollJitterIntensity.x;
    disp.z = disp.z + cos(
        t * material.p__ScrollJitterFrequency.x * 0.5 + now
    ) * material.p__ScrollJitterIntensity.x;
    disp = spread * disp;  // kDecimetersToWorldUnits == 1.0
    center_ws = center_ws + (frame.model * vec4f(disp, 0.0)).xyz;

    let corner_ws = orient_particle_ws(
        center_ws, half_size, i32(vid), rotation);
    o.pos = frame.view_proj * vec4f(corner_ws, 1.0);

    var color = vert_color;
    color.a = pow(1.0 - abs(2.0 * (t - 0.5)), 3.0);
    o.color = color;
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
    var color = srgb_to_native(
        2.0 * in.color * material.p__TintColor * tex_col);
    color.a = color.a * material.p__Opacity.x;
    return color;
}
