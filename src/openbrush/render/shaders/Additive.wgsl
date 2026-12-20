// Port of Assets/Resources/Brushes/Shared/Shaders/Additive.shader
// (Desktop/main branch: Blend One One, Hdr.cginc base encode.)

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
    // Additive.shader uses v.color directly (no TbVertToNative).
    o.color = in.color;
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
    var hdr = encode_hdr(c.rgb * c.a);
    return hdr * material.p__Opacity.x;
}
