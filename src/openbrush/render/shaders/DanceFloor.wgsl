// Port of Assets/Resources/Brushes/Basic/DanceFloor/DanceFloor.shader
// (Desktop/main branch, NOTOOLKIT, non-audio: opaque category / ZWrite On,
// SHADER_SCRIPTING_ON clip/dissolve, Hdr.cginc base encodeHdr pass-through.)
//
// MidpointPlusLifetimeSpray quads store the per-vertex offset in uv1.xyz and
// the knot creation time in uv1.w. Non-audio vertex stage computes
// lifetime = GetTime().y - uv1.w, multiplies vertex rgb by
// pow(fmod(lifetime, 1), 3), quantizes world positions to a 1/5 grid and
// offsets along the normal, then emits 2 * color + yzxw * _BeatOutput.x
// (_BeatOutput.x has no host audio source so the deterministic default is 0).
// AUDIO_REACTIVE lifetime/waveform samples, SELECTION_ON,
// HDR_EMULATED/HDR_SIMPLE and ODS are not ported.

struct VOut {
    @builtin(position) pos: vec4f,
    @location(0) uv: vec2f,
    @location(1) color: vec4f,
    @location(2) id: f32,
};

@vertex
fn vs_main(in: VIn, @builtin(vertex_index) vid: u32) -> VOut {
    var o: VOut;

    var world_pos = model_point(in.pos);
    let lifetime = get_time_override().y - in.uv1.w;

    // HLSL fmod(x, 1) truncates toward zero (C-like remainder), unlike WGSL's
    // floor-based mod; x - trunc(x) preserves negative-lifetime behaviour.
    let phase = lifetime - trunc(lifetime);
    let phase3 = phase * phase * phase;

    var color = in.color;
    color = vec4f(color.rgb * phase3, color.a);

    // Quantize vertices in world space.
    let q = 5.0;
    let quant_pos = ceil(world_pos * q) / q;
    world_pos = quant_pos;
    world_pos = world_pos + in.normal * phase3 * 0.1;

    o.pos = frame.view_proj * vec4f(world_pos, 1.0);
    // o.color = 2 * v.color + v.color.yzxw * _BeatOutput.x (audio default 0).
    o.color = 2.0 * color + color.yzxw * 0.0;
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

    let c = in.color * material.p__TintColor
        * textureSample(t_MainTex, s_linear, in.uv);
    let hdr = encode_hdr(c.rgb * c.a);
    return hdr;
}
