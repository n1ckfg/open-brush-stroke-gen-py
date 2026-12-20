// Port of Assets/Resources/Brushes/Basic/ChromaticWave/ChromaticWave.shader
// Desktop/main pass: Blend One One, three procedural RGB wave lines with
// bloomed vertex color, encodeHdr (base pass-through), SHADER_SCRIPTING_ON
// clip/dissolve. AUDIO_REACTIVE not compiled: deterministic non-audio
// waveforms from unbloomedColor and GetTime().w. _BeatOutputAccum.b has no
// runtime source without audio; treated as 0 (as in the non-reactive timeline).
// SELECTION_ON not compiled (FRAG_MOBILESELECT no-op).

struct VOut {
    @builtin(position) pos: vec4f,
    @location(0) color: vec4f,
    @location(1) unbloomed_color: vec4f,
    @location(2) uv: vec2f,
    @location(3) id: f32,
};

@vertex
fn vs_main(in: VIn, @builtin(vertex_index) vid: u32) -> VOut {
    var o: VOut;
    let vert_color = tb_vert_to_srgb(in.color);
    o.pos = frame.view_proj * frame.model * vec4f(in.pos, 1.0);
    o.uv = in.uv0.xy;
    o.color = bloom_color(vert_color, material.p__EmissionGain.x);
    o.unbloomed_color = vert_color;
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

    var uv = in.uv;
    // i.texcoord.y += i.texcoord.x * 3 + _BeatOutputAccum.b * 3
    uv.y = uv.y + uv.x * 3.0;

    let t = get_time_override().w;
    let ur = in.unbloomed_color.r;
    let ug = in.unbloomed_color.g;
    let ub = in.unbloomed_color.b;
    let waveform_r = 0.15 * sin(-20.0 * ur * t + uv.x * 100.0 * ur);
    let waveform_g = 0.15 * sin(-30.0 * ug * t + uv.x * 100.0 * ug);
    let waveform_b = 0.15 * sin(-40.0 * ub * t + uv.x * 100.0 * ub);

    uv.y = fmodf(uv.y + uv.x, 1.0);
    let procedural_line_r = saturate(
        1.0 - 40.0 * abs(uv.y - 0.5 + waveform_r));
    let procedural_line_g = saturate(
        1.0 - 40.0 * abs(uv.y - 0.5 + waveform_g));
    let procedural_line_b = saturate(
        1.0 - 40.0 * abs(uv.y - 0.5 + waveform_b));

    var color = vec4f(
        procedural_line_r, procedural_line_g, procedural_line_b, 1.0);
    color = in.color * color;
    color = encode_hdr(color.rgb * color.a);
    color = srgb_to_native(color);
    return color * material.p__Dissolve.x;
}
