// Port of Assets/Resources/Brushes/Basic/Fire/Fire.shader
// Desktop/main branch: Blend One One / BlendOp Add,Min (approximated by the
// host additive One One blend), Lighting Off, SHADER_SCRIPTING_ON
// clip/dissolve, NOTOOLKIT, base Hdr.cginc encodeHdr pass-through.
// AUDIO_REACTIVE (_WaveFormTex procedural lines), HDR_EMULATED/HDR_SIMPLE,
// ODS_RENDER/ODS_RENDER_CM, SELECTION_ON and mobile variants are omitted:
// the deterministic non-audio branch samples _MainTex twice with _Scroll1
// displacement and _Scroll2 scroll. GetTime() uses the TimeOverride helper.

struct VOut {
    @builtin(position) pos: vec4f,
    @location(0) color: vec4f,
    @location(1) uv: vec2f,
    @location(2) id: f32,
};

@vertex
fn vs_main(in: VIn, @builtin(vertex_index) vid: u32) -> VOut {
    var o: VOut;
    // PrepForOds no-op; v.color = TbVertToSrgb(v.color) (identity).
    let vert_color = tb_vert_to_srgb(in.color);
    o.uv = transform_uv(in.uv0.xy, material.p__MainTex);
    o.color = bloom_color(vert_color, material.p__EmissionGain.x);
    o.pos = frame.view_proj * frame.model * vec4f(in.pos, 1.0);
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

    let t = get_time_override().x;
    let scroll1 = material.p__Scroll1.x;
    let scroll2 = material.p__Scroll2.x;
    let displace_amt = material.p__DisplacementIntensity.x;

    let disp_tex = textureSample(
        t_MainTex,
        s_linear,
        in.uv + vec2f(-t * scroll1, 0.0),
    );
    // half2 displacement = tex.a (scalar broadcast to both lanes).
    let displacement = vec2f(disp_tex.a);

    var tex = textureSample(
        t_MainTex,
        s_linear,
        in.uv + vec2f(-t * scroll2, 0.0) - displacement * displace_amt,
    );
    // tex.xyz *= step(0.01, tex.xyz)
    tex = vec4f(
        tex.rgb * step(vec3f(0.01), tex.rgb),
        tex.a,
    );

    var color = in.color * tex;
    var out_color = encode_hdr(color.rgb * color.a);
    out_color = srgb_to_native(out_color);
    return out_color * material.p__Dissolve.x;
}
