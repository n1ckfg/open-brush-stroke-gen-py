// Port of Assets/Resources/Brushes/Basic/Hypercolor/HypercolorDoubleSided.shader
// (Desktop/main branch: surface surf StandardSpecular alphatest:_Cutoff,
// Cull Off, non-audio branch with GetTime().z procedural colour scroll,
// SHADER_SCRIPTING_ON clip/dissolve, bump map with VFACE z flip,
// StandardSpecular lighting rig from _common.wgsl.)
//
// AUDIO_REACTIVE waveform displacement / colour branch is not compiled:
// the deterministic non-audio branch uses scroll = GetTime().z and the raw
// vertex-colour channels. ODS/SELECTION variants are not ported. _Color is
// declared by the shader but never referenced by surf() and is therefore
// intentionally unused here.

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
    // v.color = TbVertToSrgb(v.color), which is identity under NOTOOLKIT.
    o.color = tb_vert_to_srgb(in.color);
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

    // Surface auto-generated uv_MainTex / uv_BumpMap apply each texture's ST.
    let uv_main = transform_uv(in.uv_main, material.p__MainTex);
    let sampled = textureSample(t_MainTex, s_linear, uv_main);
    let scroll = get_time_override().z;

    // Sequential HLSL tex.rgb assignments: the later green/blue terms read the
    // already-overwritten tex.r red channel, so keep the order exact.
    let tex_r = (sin(sampled.r * 2.0 + scroll * 0.5 - uv_main.x) + 1.0) * 2.0;
    var tex_rgb = vec3f(1.0, 0.0, 0.0) * tex_r;
    tex_rgb += vec3f(0.0, 1.0, 0.0)
        * (sin(tex_r * 3.3 + scroll * 1.0 - uv_main.x) + 1.0) * 2.0;
    tex_rgb += vec3f(0.0, 0.0, 1.0)
        * (sin(tex_r * 4.66 + scroll * 0.25 - uv_main.x) + 1.0) * 2.0;
    let tex = vec4f(tex_rgb, sampled.a);

    let albedo = srgb_to_native(tex * in.color).rgb;
    let specular = srgb_to_native(material.p__SpecColor * tex).rgb;

    let alpha = tex.a * in.color.a;
    if (alpha < material.p__Cutoff.x) {
        discard;
    }

    var tnormal = unpack_normal(sample_bump(in.uv_bump));
    let vface = select(-1.0, 1.0, is_front);
    tnormal = vec3f(tnormal.x, tnormal.y, tnormal.z * vface);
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
