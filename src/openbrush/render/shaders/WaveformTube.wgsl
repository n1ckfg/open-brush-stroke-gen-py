// Port of Assets/Resources/Brushes/Basic/WaveformTube/WaveformTube.shader
// (Desktop/main branch: category Blend One One, Bloom, SHADER_SCRIPTING_ON
// clip/dissolve, Hdr.cginc base encode_hdr.)
//
// LIMITATION: Unity's _WaveFormTex and _BeatOutputAccum are audio-reactive
// globals not present in the shared WGSL texture/frame contract. This port
// uses sane deterministic defaults: _BeatOutputAccum.x = 0 and waveform
// sample = 0.5 (so wav = 0.5 - 0.5 = 0). The UV scroll/waveform distortion
// math is otherwise ported verbatim, and _MainTex is sampled with its ST.

struct VOut {
    @builtin(position) pos: vec4f,
    @location(0) uv: vec2f,
    @location(1) color: vec4f,
    @location(2) id: f32,
};

@vertex
fn vs_main(in: VIn, @builtin(vertex_index) vid: u32) -> VOut {
    var o: VOut;
    o.pos = frame.view_proj * frame.model * vec4f(in.pos, 1.0);
    o.uv = transform_uv(in.uv0.xy, material.p__MainTex);
    o.color = bloom_color(in.color, material.p__EmissionGain.x);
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

    var tc = in.uv;
    let beat_accum = 0.0;
    tc.x -= beat_accum;
    tc.y += tc.x;
    tc.x *= 0.25;

    // _WaveFormTex.r default 0.5 -> wav = 0.
    let wav = 0.5 - 0.5;
    tc.y += wav;

    let c = in.color * textureSample(t_MainTex, s_linear, tc);
    let hdr = encode_hdr(c.rgb * c.a);
    return hdr * material.p__Dissolve.x;
}
