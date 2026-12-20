// Port of Assets/Resources/Brushes/Blocks/BlocksPaper/BlocksPaper.shader
// (Shader "Blocks/Basic". Desktop/main StandardSpecular surface shader,
// Cull Back, no texture/normal-map inputs. ODS/SELECTION/HIGHLIGHT variants
// are not ported. There is no _ClipStart/_ClipEnd/_Dissolve in this shader.)

struct VOut {
    @builtin(position) pos: vec4f,
    @location(0) color: vec4f,
    @location(1) world_pos: vec3f,
    @location(2) world_normal: vec3f,
};

@vertex
fn vs_main(in: VIn, @builtin(vertex_index) vid: u32) -> VOut {
    var o: VOut;
    let wp = model_point(in.pos);
    o.pos = frame.view_proj * vec4f(wp, 1.0);
    o.world_pos = wp;
    o.world_normal = model_normal(in.normal);
    o.color = tb_vert_to_native(in.color);
    return o;
}

@fragment
fn fs_main(in: VOut) -> @location(0) vec4f {
    // surf: Albedo = _Color.rgb * IN.color.rgb; Smoothness = _Shininess;
    // Specular = _SpecColor. StandardSpecular lighting in _common.wgsl.
    let albedo = material.p__Color.rgb * in.color.rgb;
    let lit = standard_specular_light(
        albedo,
        in.world_normal,
        in.world_pos,
        material.p__SpecColor.rgb,
        material.p__Shininess.x,
    );
    return vec4f(lit, 1.0);
}
