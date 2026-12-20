// Port of Assets/Resources/Brushes/Basic/VelvetInk/VelvetInk.shader
// (Desktop/main branch, NOTOOLKIT, non-audio: unlit, Cull Off, Lighting Off,
// fog omitted, SHADER_SCRIPTING_ON vertex-index clip and dissolve dither.)
//
// Unity category uses Blend SrcAlpha One and ColorMask RGB. The host maps the
// descriptor's m_BlendMode=2 to additive (One One), so the fragment premultiplies
// RGB by alpha to preserve the SrcAlpha One contribution. FRAG_MOBILESELECT is
// a NOTOOLKIT no-op.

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
    o.uv = in.uv0.xy;
    // TbVertToNative == TbVertToSrgb == identity under NOTOOLKIT desktop.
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

    var c = in.color * sample_main(in.uv);
    c.a *= material.p__Opacity.x;
    // Category AlphaTest Greater .01: discard alpha <= 0.01.
    if (c.a <= 0.01) {
        discard;
    }
    // Blend SrcAlpha One emulated under the host's additive One One blend.
    return vec4f(c.rgb * c.a, c.a);
}
