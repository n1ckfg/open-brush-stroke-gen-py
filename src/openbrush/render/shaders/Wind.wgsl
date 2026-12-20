// Port of Assets/Resources/X/Brushes/Wind/Wind.shader
// Desktop/main pass: additive Blend One One (BlendOp Add, Min approximated by
// the host additive One One blend), Cull Off, Lighting Off, NOTOOLKIT color
// space, SHADER_SCRIPTING_ON clip/dissolve, Hdr.cginc encodeHdr base branch
// (HDR_EMULATED/HDR_SIMPLE not compiled). ODS, AUDIO_REACTIVE and mobile
// variants are not ported. The vertex stage applies _MainTex_ST; the fragment
// scrolls that transformed UV to the right with GetTime().y * _Speed.
// _AlphaMask is declared in the shader but unused.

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
    o.color = tb_vert_to_native(in.color);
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

    // Simple scrolling.
    let time = get_time_override().y * material.p__Speed.x;
    var scroll_uv = in.uv;
    scroll_uv.x = scroll_uv.x + time * 0.5;

    let tex = textureSample(t_MainTex, s_linear, scroll_uv);
    // HLSL truncates the float4 * float3 product to RGB before encodeHdr(float3).
    let hdr = encode_hdr(tex.rgb * in.color.rgb * in.color.a);
    return hdr * material.p__Opacity.x;
}
