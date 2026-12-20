// Port of Assets/Resources/Brushes/Blocks/BlocksGlass/BlocksGlass.shader
// (Desktop/main branch: surface surf StandardSpecular, Cull Off, nofog,
// Blend One SrcAlpha with default surface alpha 1 -> additive-equivalent;
// descriptor m_BlendMode=2 runs host additive One One. ODS_RENDER_CM /
// SELECTION_ON / HIGHLIGHT_ON variants omitted. No clip/dissolve properties
// exist in this shader.)
//
// Faithful quirk kept: in surf() o.Normal is the tangent-space vector
// (0,0,vface) and the rim expression dots Unity's world-space viewDir with
// that tangent-space normal directly; StandardSpecular lighting transforms
// the same normal through the mesh TBN (here the TBN z axis is the mesh
// world normal, so the shaded normal is world_normal * vface).

struct VOut {
    @builtin(position) pos: vec4f,
    @location(0) world_pos: vec3f,
    @location(1) world_normal: vec3f,
};

@vertex
fn vs_main(in: VIn, @builtin(vertex_index) vid: u32) -> VOut {
    var o: VOut;
    let wp = model_point(in.pos);
    o.pos = frame.view_proj * vec4f(wp, 1.0);
    o.world_pos = wp;
    o.world_normal = model_normal(in.normal);
    return o;
}

@fragment
fn fs_main(
    in: VOut,
    @builtin(front_facing) is_front: bool,
) -> @location(0) vec4f {
    let vface = select(-1.0, 1.0, is_front);
    let tangent_normal = vec3f(0.0, 0.0, vface);

    // Dim backfaces: IN.vface == -1 ? .25 : 1.
    let backface_dimming = select(1.0, 0.25, vface == -1.0);

    let view_dir = normalize(camera_pos_ws() - in.world_pos);
    let rim = pow(
        1.0 - saturate(dot(view_dir, tangent_normal)),
        material.p__RimPower.x,
    );
    let emission_scalar = rim
        * material.p__RimIntensity.x * backface_dimming;
    let emission = vec3f(emission_scalar);

    let albedo = vec3f(0.0);
    let specular = material.p__Color.rgb * backface_dimming;
    let shaded_normal = normalize(in.world_normal) * vface;
    let lit = standard_specular_light(
        albedo,
        shaded_normal,
        in.world_pos,
        specular,
        material.p__Shininess.x,
    );
    return vec4f(lit + emission, 1.0);
}
