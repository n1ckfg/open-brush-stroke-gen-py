// Port of Assets/Resources/X/Brushes/RisingBubbles/RisingBubbles.shader
// Desktop/main pass: additive Blend One One, Cull Off, Lighting Off,
// NOTOOLKIT (TbVertToSrgb/SrgbToNative identity), SHADER_SCRIPTING_ON
// clip/dissolve, GeniusParticles particle quads with spread from uv1 origin,
// camera-facing billboard via Particles.cginc helpers, canvas-space scroll/
// jitter displacement, over-lifetime dimming and fake-highlight texture alpha.
// GetTime() uses the TimeOverride SHADER_SCRIPTING_ON helper while
// Particles.cginc SpreadProgress/GetParticleHalfSize use _Time.y (frame.time),
// matching _common.wgsl. The source passes a float3 disp to mul(xf_CS, disp);
// this port uses w=0 (direction/displacement, no translation) consistent with
// the other particle shaders' float4(disp,0). AUDIO_REACTIVE/HDR_* /ODS not
// ported. _TintColor is declared in Properties but unused by the shader body.

struct VOut {
    @builtin(position) pos: vec4f,
    @location(0) uv: vec2f,
    @location(1) color: vec4f,
    @location(2) id: f32,
};

@vertex
fn vs_main(in: VIn, @builtin(vertex_index) vid: u32) -> VOut {
    var o: VOut;

    var vert_color = tb_vert_to_srgb(in.color);

    // Used as a random-ish seed for various calculations.
    let seed = vert_color.a;
    let now = get_time_override().y;
    let t01 = hlsl_fmod(now * material.p__ScrollRate.x + seed * 10.0, 1.0);
    let birth_time = in.uv0.w;
    let rotation = in.uv0.z;
    let half_size = get_particle_half_size(in.pos, in.normal, birth_time);
    let spread = spread_progress(birth_time, material.p__SpreadRate.x);
    let center_os = spread_particle(in.normal, in.uv1.xyz, spread);

    // ComputeDisplacement(center.xyz, seed, t01), kDecimetersToWorldUnits=1.
    let t2 = now / 3.0;
    var disp = vec4f(material.p__ScrollDistance.xyz, 0.0) * t01;
    disp.x = disp.x + sin(
        t01 * material.p__ScrollJitterFrequency.x +
        seed * 10.0 + t2 + center_os.z
    ) * material.p__ScrollJitterIntensity.x;
    disp.y = disp.y + (hlsl_fmod(seed * 100.0, 1.0) - 0.5) *
        material.p__ScrollDistance.y * t01;
    disp.z = disp.z + cos(
        t01 * material.p__ScrollJitterFrequency.x +
        seed * 7.0 + t2 + center_os.x
    ) * material.p__ScrollJitterIntensity.x;

    disp = disp * spread;

    // Dim over lifetime.
    let lifetime_dim = (1.0 - t01) * 5.0;
    vert_color.r = vert_color.r * lifetime_dim;
    vert_color.g = vert_color.g * lifetime_dim;
    vert_color.b = vert_color.b * lifetime_dim;

    // Displacement is in scene space (xf_CS is the canvas transform).
    var center_ws = model_point(center_os);
    center_ws = center_ws + (frame.model * vec4f(disp.xyz, 0.0)).xyz;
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

    // RGB channels are affected by colour; texture alpha is the unaffected
    // fake "highlight" bubble term broadcast to RGB.
    let basecolor = in.color.rgb * tex.rgb;
    let highlightcolor = vec3f(tex.a);
    var color = vec4f(basecolor + highlightcolor, 1.0);
    color.a = color.a * material.p__Opacity.x;

    // Source applies _Opacity to alpha and then multiplies the whole colour by
    // _Opacity again (alpha becomes _Opacity^2); kept faithfully.
    color = color * material.p__Opacity.x;
    return srgb_to_native(color);
}
