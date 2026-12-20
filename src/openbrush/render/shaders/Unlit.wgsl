// Port of Assets/Resources/Brushes/Shared/Shaders/Unlit.shader
// (Desktop/main branch: AlphaTest cutout, vertex-index clip, dissolve dither.)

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

    var c = sample_main(in.uv) * in.color;
    if (c.a < material.p__Cutoff.x) {
        discard;
    }
    c.a = 1.0;
    return c;
}
