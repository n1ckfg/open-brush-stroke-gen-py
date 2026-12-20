// Port of Assets/Resources/Brushes/Shared/Shaders/DiffuseSingleSided.shader
// (Desktop/main branch: surface surf Lambert alphatest:_Cutoff, Cull Back.
// The renderer uses cull_mode="none" globally; lighting uses the vertex normal.)

struct VOut {
    @builtin(position) pos: vec4f,
    @location(0) uv: vec2f,
    @location(1) color: vec4f,
    @location(2) id: f32,
    @location(3) world_pos: vec3f,
    @location(4) world_normal: vec3f,
};

@vertex
fn vs_main(in: VIn, @builtin(vertex_index) vid: u32) -> VOut {
    var o: VOut;
    let wp = model_point(in.pos);
    o.pos = frame.view_proj * vec4f(wp, 1.0);
    o.world_pos = wp;
    o.world_normal = model_normal(in.normal);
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

    let c = sample_main(in.uv) * material.p__Color;
    let albedo = c.rgb * in.color.rgb;
    let alpha = c.a * in.color.a;
    // Unity surface alphatest:_Cutoff discards below cutoff and writes opaque.
    if (alpha < material.p__Cutoff.x) {
        discard;
    }

    let lit = lambert_light(albedo, in.world_normal);
    return vec4f(lit, 1.0);
}
