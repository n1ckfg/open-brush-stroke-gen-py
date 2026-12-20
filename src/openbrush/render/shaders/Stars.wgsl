// Port of Assets/Resources/Brushes/Basic/Stars/Stars.shader
// Desktop/main branch, NOTOOLKIT, non-audio (AUDIO_REACTIVE/HDR_EMULATED/
// HDR_SIMPLE/ODS/SELECTION_ON/mobile variants not ported). Particle quads use
// ParticleVertexWithSpread_t helpers (uv0 atlas/rotation/birth time, uv1
// origin), camera-facing via orient_particle in canvas/object space.
// GetTime() is the TimeOverride helper; SpreadProgress/particle half-size use
// _Time.y (frame.time) as in Particles.cginc. Descriptor m_BlendMode=2 maps to
// additive One One matching the Unity category Blend One One.

struct VOut {
    @builtin(position) pos: vec4f,
    @location(0) color: vec4f,
    @location(1) uv: vec2f,
    @location(2) id: f32,
};

@vertex
fn vs_main(in: VIn, @builtin(vertex_index) vid: u32) -> VOut {
    var o: VOut;
    const PI_LOCAL: f32 = 3.14159265359;

    // v.color = TbVertToSrgb(v.color) (identity on desktop NOTOOLKIT).
    let vert_color = tb_vert_to_srgb(in.color);

    let birth_time = in.uv0.w;
    let rotation = in.uv0.z;
    let half_size = get_particle_half_size(in.pos, in.normal, birth_time);
    let spread_prog = spread_progress(birth_time, material.p__SpreadRate.x);
    let center = spread_particle(in.normal, in.uv1.xyz, spread_prog);

    // Non-audio sparkle: brightness = 800 * pow(abs(sin(t*rate+phase)), 20)
    let phase = vert_color.a * (2.0 * PI_LOCAL);
    let t = get_time_override().y;
    let brightness = 800.0 * pow(
        abs(sin(t * material.p__SparkleRate.x + phase)), 20.0);
    o.color = vec4f(vert_color.rgb * brightness, 1.0);
    o.uv = transform_uv(in.uv0.xy, material.p__MainTex);

    let corner = orient_particle(center, half_size, i32(vid), rotation);
    o.pos = frame.view_proj * frame.model * vec4f(corner, 1.0);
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
    let color = in.color * tex_col;
    var hdr = encode_hdr(color.rgb * color.a);
    hdr = srgb_to_native(hdr);
    let out_color = hdr * material.p__Dissolve.x;
    // AlphaTest Greater .01
    if (out_color.a <= 0.01) {
        discard;
    }
    return out_color;
}
