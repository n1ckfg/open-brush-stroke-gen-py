// Port of Assets/Resources/X/Brushes/Lacewing/Lacewing.shader
// (Desktop/main branch: surface surf StandardSpecular alphatest:_Cutoff,
// Cull Back, non-audio branch, SHADER_SCRIPTING_ON clip/dissolve, bump map,
// animated _SpecTex colour via GetTime().z, StandardSpecular lighting rig.)

struct VOut {
    @builtin(position) pos: vec4f,
    @location(0) uv: vec2f,
    @location(1) color: vec4f,
    @location(2) id: f32,
    @location(3) world_pos: vec3f,
    @location(4) tbn0: vec3f,
    @location(5) tbn1: vec3f,
    @location(6) tbn2: vec3f,
};

@vertex
fn vs_main(in: VIn, @builtin(vertex_index) vid: u32) -> VOut {
    var o: VOut;
    let wp = model_point(in.pos);
    o.pos = frame.view_proj * vec4f(wp, 1.0);
    o.world_pos = wp;
    o.uv = in.uv0.xy;
    let tbn = tangent_basis_ws(wp, in.normal, in.tangent);
    o.tbn0 = tbn[0];
    o.tbn1 = tbn[1];
    o.tbn2 = tbn[2];
    o.color = tb_vert_to_srgb(in.color);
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

    let uv_spec = transform_uv(in.uv, material.p__SpecTex);
    let tex = sample_main(in.uv);
    let spectex = sample_spec_tex(in.uv);

    let scroll = get_time_override().z;
    let sr = spectex.r;
    var spec_rgb = vec3f(1.0, 0.0, 0.0)
        * (sin(sr * 2.0 + scroll * 0.5 - uv_spec.x) + 1.0);
    spec_rgb += vec3f(0.0, 1.0, 0.0)
        * (sin(sr * 3.3 + scroll * 1.0 - uv_spec.x) + 1.0);
    spec_rgb += vec3f(0.0, 0.0, 1.0)
        * (sin(sr * 4.66 + scroll * 0.25 - uv_spec.x) + 1.0);

    let albedo = srgb_to_native(tex * in.color).rgb;
    let specular_full = material.p__SpecColor * vec4f(spec_rgb, spectex.a);
    let specular = srgb_to_native(specular_full).rgb;
    let alpha = tex.a * in.color.a;
    if (alpha < material.p__Cutoff.x) {
        discard;
    }

    let tnormal = unpack_normal(sample_bump(in.uv));
    let tbn = mat3x3f(in.tbn0, in.tbn1, in.tbn2);
    let world_normal = apply_normal_map(tbn, tnormal);
    let lit = standard_specular_light(
        albedo,
        world_normal,
        in.world_pos,
        specular,
        material.p__Shininess.x,
    );
    return vec4f(lit, 1.0);
}
