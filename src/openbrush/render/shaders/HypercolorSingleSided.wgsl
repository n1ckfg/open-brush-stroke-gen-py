// Port of Assets/Resources/Brushes/Basic/Hypercolor/HypercolorSingleSided.shader
// Desktop/main branch: surface surf StandardSpecular alphatest:_Cutoff,
// Cull Back (enforced via SHADER_CULL_MODES), non-audio branch with
// GetTime().z sequential procedural colour scroll, bump map, StandardSpecular
// lighting rig from _common.wgsl. Source does not declare _ClipStart,
// _ClipEnd, or _Dissolve, so clip/dissolve are intentionally omitted.
// AUDIO_REACTIVE and ODS variants are not ported; _Color is declared unused.

struct VOut {
    @builtin(position) pos: vec4f,
    @location(0) uv_main: vec2f,
    @location(1) uv_bump: vec2f,
    @location(2) color: vec4f,
    @location(3) world_pos: vec3f,
    @location(4) tbn0: vec3f,
    @location(5) tbn1: vec3f,
    @location(6) tbn2: vec3f,
};

@vertex
fn vs_main(in: VIn) -> VOut {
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
    o.color = tb_vert_to_srgb(in.color);
    return o;
}

@fragment
fn fs_main(in: VOut) -> @location(0) vec4f {
    let uv_main = transform_uv(in.uv_main, material.p__MainTex);
    let sampled = textureSample(t_MainTex, s_linear, uv_main);
    let scroll = get_time_override().z;

    // Sequential HLSL tex.rgb assignments: green/blue read overwritten tex.r.
    let tex_r = (sin(sampled.r * 2.0 + scroll * 0.5 - uv_main.x) + 1.0) * 2.0;
    var tex_rgb = vec3f(1.0, 0.0, 0.0) * tex_r;
    tex_rgb += vec3f(0.0, 1.0, 0.0)
        * (sin(tex_r * 3.3 + scroll * 1.0 - uv_main.x) + 1.0) * 2.0;
    tex_rgb += vec3f(0.0, 0.0, 1.0)
        * (sin(tex_r * 4.66 + scroll * 0.25 - uv_main.x) + 1.0) * 2.0;
    let tex = vec4f(tex_rgb, sampled.a);

    let alpha = tex.a * in.color.a;
    if (alpha < material.p__Cutoff.x) {
        discard;
    }

    let albedo = srgb_to_native(tex * in.color).rgb;
    let specular = srgb_to_native(material.p__SpecColor * tex).rgb;
    let tnormal = unpack_normal(sample_bump(in.uv_bump));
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
