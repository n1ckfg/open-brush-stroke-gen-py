// Port of Assets/Resources/Brushes/Basic/Waveform/Waveform.shader
// Desktop/main pass: additive Blend One One, Cull Off, Lighting Off,
// NOTOOLKIT (TbVertToSrgb/SrgbToNative are identity), SHADER_SCRIPTING_ON
// clip/dissolve, TimeOverride GetTime().w, Hdr.cginc encodeHdr base branch.
// AUDIO_REACTIVE (_WaveFormTex) and HDR_EMULATED/HDR_SIMPLE, ODS and
// SELECTION_ON variants are not ported: the deterministic non-audio branch
// synthesizes a three-channel sine waveform from the unbloomed vertex colour.

struct VOut {
    @builtin(position) pos: vec4f,
    @location(0) uv: vec2f,
    @location(1) color: vec4f,
    @location(2) unbloomed: vec4f,
    @location(3) id: f32,
};

@vertex
fn vs_main(in: VIn, @builtin(vertex_index) vid: u32) -> VOut {
    var o: VOut;
    let vert_color = tb_vert_to_srgb(in.color);
    o.pos = frame.view_proj * frame.model * vec4f(in.pos, 1.0);
    o.uv = transform_uv(in.uv0.xy, material.p__MainTex);
    o.color = bloom_color(vert_color, material.p__EmissionGain.x);
    o.unbloomed = vert_color;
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

    // Envelope.
    let envelope = sin(in.uv.x * 3.14159);

    let time_w = get_time_override().w;
    let ux = in.uv.x * 100.0;
    var waveform = 0.15 * sin(
        -30.0 * in.unbloomed.r * time_w + ux * in.unbloomed.r);
    waveform = waveform + 0.15 * sin(
        -40.0 * in.unbloomed.g * time_w + ux * in.unbloomed.g);
    waveform = waveform + 0.15 * sin(
        -50.0 * in.unbloomed.b * time_w + ux * in.unbloomed.b);

    let pinch = (1.0 - envelope) * 40.0 + 20.0;
    let procedural_line = saturate(
        1.0 - pinch * abs(in.uv.y - 0.5 - waveform * envelope));

    let k = envelope * procedural_line;
    let mask = vec4f(k, k, k, 1.0);
    var color = in.color * mask;
    var hdr = encode_hdr(color.rgb * color.a);
    hdr = srgb_to_native(hdr);
    return hdr * material.p__Dissolve.x;
}
