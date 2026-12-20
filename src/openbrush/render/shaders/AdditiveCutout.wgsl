// Port of Assets/Resources/Brushes/Basic/Highlighter/AdditiveCutout.shader
// Desktop/main branch: Blend SrcAlpha One, AlphaTest Greater .01,
// ColorMask RGB, Cull Off Lighting Off, SHADER_SCRIPTING_ON clip/dissolve,
// NOTOOLKIT. ODS_RENDER/ODS_RENDER_CM, SELECTION_ON and mobile variants
// omitted. The host uses additive One One for this descriptor, so the final
// RGB is premultiplied by the output alpha to reproduce SrcAlpha One; the
// AlphaTest Greater .01 discard is applied to the post-_Opacity alpha.

struct VOut {
    @builtin(position) pos: vec4f,
    @location(0) color: vec4f,
    @location(1) uv: vec2f,
    @location(2) id: f32,
};

@vertex
fn vs_main(in: VIn, @builtin(vertex_index) vid: u32) -> VOut {
    var o: VOut;
    // PrepForOds no-op.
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

    let c = textureSample(t_MainTex, s_linear, in.uv);

    // i.color.a = (i.color.a * c.a < _Cutoff) ? 0 : 1;
    var color = in.color;
    color.a = select(1.0, 0.0, color.a * c.a < material.p__Cutoff.x);

    var col = color * vec4f(c.rgb, 1.0);
    col.a *= material.p__Opacity.x;

    // AlphaTest Greater .01
    if (col.a <= 0.01) {
        discard;
    }
    // Blend SrcAlpha One emulated under the host's additive One One blend.
    return vec4f(col.rgb * col.a, col.a);
}
