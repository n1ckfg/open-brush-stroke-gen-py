// Port of Assets/Resources/Brushes/Basic/WaveformFFT/WaveformFFT.shader
// Desktop/main pass: additive Blend One One, Cull Off, Lighting Off,
// NOTOOLKIT color space, SHADER_SCRIPTING_ON clip/dissolve, TimeOverride
// GetTime().w, Hdr.cginc encodeHdr base branch. Unlike Waveform.shader the
// vertex stage does not call TbVertToSrgb (identity under NOTOOLKIT anyway) and
// the envelope is constant 1. AUDIO_REACTIVE (_FFTTex) and
// HDR_EMULATED/HDR_SIMPLE/ODS variants are not ported: the deterministic
// non-audio branch synthesizes the three-channel sine waveform from the
// unbloomed vertex colour.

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
    o.pos = frame.view_proj * frame.model * vec4f(in.pos, 1.0);
    o.uv = transform_uv(in.uv0.xy, material.p__MainTex);
    o.color = bloom_color(in.color, material.p__EmissionGain.x);
    o.unbloomed = in.color;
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

    // Envelope is constant 1 in the source (sin term commented out).
    let envelope = 1.0;

    let time_w = get_time_override().w;
    let ux = in.uv.x * 100.0;
    var waveform = 0.15 * sin(
        -30.0 * in.unbloomed.r * time_w + ux * in.unbloomed.r);
    waveform = waveform + 0.15 * sin(
        -40.0 * in.unbloomed.g * time_w + ux * in.unbloomed.g);
    waveform = waveform + 0.15 * sin(
        -50.0 * in.unbloomed.b * time_w + ux * in.unbloomed.b);

    // procedural_line = abs(i.texcoord.y - .5) > waveform ? 0 : waveform
    let procedural_line = select(
        waveform, 0.0, abs(in.uv.y - 0.5) > waveform);

    let k = envelope * procedural_line;
    let mask = vec4f(k, k, k, 1.0);
    var color = in.color * mask;
    let hdr = encode_hdr(color.rgb * color.a);
    return hdr * material.p__Dissolve.x;
}
