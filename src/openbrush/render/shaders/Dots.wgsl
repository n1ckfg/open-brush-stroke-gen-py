// Port of Assets/Resources/Brushes/Basic/Dots/Dots.shader
// (Desktop/main branch, NOTOOLKIT, non-audio. HDR_EMULATED/HDR_SIMPLE, ODS,
// SELECTION_ON and AUDIO_REACTIVE branches are not ported: waveform/_FFTTex
// Unity audio textures have no host equivalent, so waveform stays 0.)

struct VOut {
    @builtin(position) pos: vec4f,
    @location(0) uv: vec2f,
    @location(1) color: vec4f,
    @location(2) waveform: f32,
    @location(3) id: f32,
};

@vertex
fn vs_main(in: VIn, @builtin(vertex_index) vid: u32) -> VOut {
    var o: VOut;
    let vert_color = tb_vert_to_srgb(in.color);

    // ParticleVertex_t: corner=POSITION, center=NORMAL, texcoord=uv0
    // (xy atlas uv, z rotation, w birth time).
    let birth_time = in.uv0.w;
    let rotation = in.uv0.z;
    let half_size = get_particle_half_size(in.pos, in.normal, birth_time);
    let center = in.normal;
    let corner = orient_particle(center, half_size, i32(vid), rotation);

    let waveform = 0.0;
    o.pos = frame.view_proj * frame.model * vec4f(corner, 1.0);
    o.color = vert_color * material.p__BaseGain.x;
    o.uv = in.uv0.xy;
    o.waveform = waveform * 15.0;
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

    let tex = sample_main(in.uv);
    var c = in.color * material.p__TintColor * tex;

    // Only the alpha channel receives the emission boost.
    let boosted_rgb = c.rgb + c.rgb * c.a * material.p__EmissionGain.x;
    c = srgb_to_native(vec4f(boosted_rgb, 1.0));
    let hdr = encode_hdr(c.rgb);
    return hdr * material.p__Dissolve.x;
}
