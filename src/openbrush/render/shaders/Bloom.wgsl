// Port of Assets/Resources/Brushes/Shared/Shaders/Bloom.shader
// (Desktop/main branch: PC LOD 201 Add blend, Hdr.cginc base encode.)

struct VOut {
    @builtin(position) pos: vec4f,
    @location(0) uv: vec2f,
    @location(1) color: vec4f,
    @location(2) id: f32,
};

@vertex
fn vs_main(in: VIn, @builtin(vertex_index) vid: u32) -> VOut {
    var o: VOut;
    let vert_color = tb_vert_to_srgb(in.color);
    o.pos = frame.view_proj * frame.model * vec4f(in.pos, 1.0);
    o.uv = in.uv0.xy;
    o.color = bloom_color(vert_color, material.p__EmissionGain.x);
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

    var color = in.color * sample_main(in.uv);
    color = vec4f(color.rgb * color.a, 1.0);
    color = srgb_to_native(color);
    color = encode_hdr(color.rgb);
    return color * material.p__Dissolve.x;
}
