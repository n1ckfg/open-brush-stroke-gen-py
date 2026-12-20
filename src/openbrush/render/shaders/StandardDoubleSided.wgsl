// Port of Assets/Resources/Brushes/Shared/Shaders/StandardDoubleSided.shader
// (Desktop/main branch: surface surf StandardSpecular alphatest:_Cutoff,
// Cull Off, bump-mapped normal with vface z flip, StandardSpecular lighting.)

struct VOut {
    @builtin(position) pos: vec4f,
    @location(0) uv_main: vec2f,
    @location(1) uv_bump: vec2f,
    @location(2) color: vec4f,
    @location(3) id: f32,
    @location(4) world_pos: vec3f,
    @location(5) tbn0: vec3f,
    @location(6) tbn1: vec3f,
    @location(7) tbn2: vec3f,
};

@vertex
fn vs_main(in: VIn, @builtin(vertex_index) vid: u32) -> VOut {
    var o: VOut;
    let wp = model_point(in.pos);
    o.pos = frame.view_proj * vec4f(wp, 1.0);
    o.world_pos = wp;
    o.uv_main = in.uv0.xy;
    o.uv_bump = in.uv0.xy;
    let tbn = tangent_basis_ws(wp, in.normal, in.tangent);
    o.tbn0 = tbn[0];
    o.tbn1 = tbn[1];
    o.tbn2 = tbn[2];
    o.color = tb_vert_to_native(in.color);
    o.id = f32(vid);
    return o;
}

@fragment
fn fs_main(
    in: VOut,
    @builtin(front_facing) is_front: bool,
) -> @location(0) vec4f {
    if (clip_by_vertex_index(in.id)) {
        discard;
    }
    if (dissolve_dither(in.pos.xy)) {
        discard;
    }

    let tex = sample_main(in.uv_main);
    let albedo = tex.rgb * material.p__Color.rgb * in.color.rgb;
    let alpha = tex.a * in.color.a;
    if (alpha < material.p__Cutoff.x) {
        discard;
    }

    var tnormal = unpack_normal(sample_bump(in.uv_bump));
    let vface = select(-1.0, 1.0, is_front);
    tnormal.z *= vface;
    let tbn = mat3x3f(in.tbn0, in.tbn1, in.tbn2);
    let world_normal = apply_normal_map(tbn, tnormal);
    let lit = standard_specular_light(
        albedo,
        world_normal,
        in.world_pos,
        material.p__SpecColor.rgb,
        material.p__Shininess.x,
    );
    return vec4f(lit, 1.0);
}
