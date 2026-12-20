// Port of Assets/Resources/Brushes/Shared/Shaders/StandardWireframe.shader
// (Desktop/main branch: surface surf StandardSpecular alphatest:_Cutoff,
// Cull Back, barycentric wireframe edge highlight from vertex index/order.)

struct VOut {
    @builtin(position) pos: vec4f,
    @location(0) uv_main: vec2f,
    @location(1) uv_bump: vec2f,
    @location(2) color: vec4f,
    @location(3) bary: vec3f,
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
    o.uv_bump = in.uv1.xy;

    let vert_order = u32(round(material.p__VertOrder.x));
    var corner: u32;
    if (vert_order == 0u) {
        corner = vid % 3u;
    } else {
        corner = (((vid / 2u) + 1u) / 2u) % 3u;
    }
    o.bary = vec3f(
        select(0.0, 1.0, corner == 0u),
        select(0.0, 1.0, corner == 1u),
        select(0.0, 1.0, corner == 2u),
    );

    let tbn = tangent_basis_ws(wp, in.normal, in.tangent);
    o.tbn0 = tbn[0];
    o.tbn1 = tbn[1];
    o.tbn2 = tbn[2];
    o.color = tb_vert_to_native(in.color);
    return o;
}

@fragment
fn fs_main(in: VOut) -> @location(0) vec4f {
    let tex = sample_main(in.uv_main);
    var albedo = tex.rgb * material.p__Color.rgb * in.color.rgb;
    var alpha = tex.a * in.color.a;

    if (any(in.bary < vec3f(0.02))) {
        albedo = vec3f(1.0);
        alpha = 1.0;
    }
    if (alpha < material.p__Cutoff.x) {
        discard;
    }

    let tnormal = unpack_normal(sample_bump(in.uv_bump));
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
