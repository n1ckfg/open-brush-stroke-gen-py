// Port of Assets/Resources/X/Brushes/Fire 2/Fire2.shader
// (Desktop/main branch, NOTOOLKIT, non-audio: additive Blend One One /
// BlendOp Add,Min approximated by the renderer's additive One One blend,
// SHADER_SCRIPTING_ON clip/dissolve, Hdr.cginc base encodeHdr pass-through.)
//
// AUDIO_REACTIVE is not compiled: flame_fade_mix remains its initialized 0.0,
// so flame_fade = _FlameFadeMin. HDR_EMULATED/HDR_SIMPLE/ODS variants omitted.
// _DisplaceTex is sampled at the ST-transformed main UV without its own
// texture ST, matching the Unity tex2D(_DisplaceTex, i.texcoord) call.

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
    // v.color = TbVertToSrgb(v.color) is identity under NOTOOLKIT desktop.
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

    var displacement = textureSample(t_DisplaceTex, s_linear, in.uv).xy;
    displacement = displacement * 2.0 - vec2f(1.0);
    displacement = displacement * material.p__DisplacementIntensity.x;

    let mask = textureSample(t_MainTex, s_linear, in.uv).y;

    var uv = in.uv;
    uv = uv + displacement;

    let t = get_time_override().x;
    let scroll1 = material.p__Scroll1.x;
    let scroll2 = material.p__Scroll2.x;
    let flame1 = textureSample(
        t_MainTex,
        s_linear,
        uv * 0.7 + vec2f(-t * scroll1, 0.0),
    ).x;
    let flame2 = textureSample(
        t_MainTex,
        s_linear,
        vec2f(uv.x, 1.0 - uv.y)
            + vec2f(-t * scroll2, -t * scroll2 / 4.0),
    ).x;

    var flames = saturate(flame2 + flame1) / 2.0;
    flames = smoothstep(0.0, 0.8, mask * flames);
    flames = flames * mask;

    let flame_fade = mix(
        material.p__FlameFadeMin.x, material.p__FlameFadeMax.x, 0.0);
    let fade_base = max(1.0 - in.uv.x, 0.0);
    let fade = pow(fade_base, flame_fade) * (flame_fade * 2.0);
    let tex = vec4f(flames * fade, flames * fade, flames * fade, 1.0);

    let color = in.color * tex;
    var hdr = encode_hdr(color.rgb * color.a);
    hdr = srgb_to_native(hdr);
    return hdr * material.p__Dissolve.x;
}
