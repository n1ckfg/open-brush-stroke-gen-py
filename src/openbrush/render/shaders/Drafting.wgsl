// Port of Assets/Resources/X/Brushes/Drafting/Drafting.shader
// Desktop/main branch, NOTOOLKIT, non-audio, HDR_EMULATED/HDR_SIMPLE not
// ported (base encodeHdr pass-through). Unity category Blend One One /
// BlendOp Add,Min, AlphaTest Greater .01, Cull Off. The descriptor
// m_BlendMode=1 maps to the host alpha blend; the source result alpha is
// _Opacity (1.0 for this material), so on the black smoke background the
// rendered contribution matches (and opacity stays blending-relevant).
// SHADER_SCRIPTING_ON clip/dissolve is ported from the included Brush.cginc
// pragma. The undeclared uniform _DraftingVisibility01 is not part of the
// extracted shader Properties / 53-property Material binding; it is fixed to
// its material-authored value 1.0 (Drafting.mat _Visibility01: 1).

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
    // o.color = v.color * _DraftingVisibility01 (deterministic default 1.0).
    o.color = in.color * 1.0;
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

    let tex = textureSample(t_MainTex, s_linear, in.uv);
    var c = in.color * tex;
    let hdr = encode_hdr(c.rgb * c.a * material.p__Opacity.x);
    let out_color = hdr * material.p__Opacity.x;
    // AlphaTest Greater .01 (the encoded alpha is 1.0, scaled by _Opacity).
    if (out_color.a <= 0.01) {
        discard;
    }
    return out_color;
}
