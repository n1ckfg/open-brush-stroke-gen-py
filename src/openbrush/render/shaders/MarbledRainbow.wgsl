// Port of Assets/Resources/X/Brushes/MarbledRainbow/MarbledRainbow.shader
// Desktop/main branch: surface surf StandardSpecular vertex:vert
// alphatest:_Cutoff addshadow, Cull Back, NOTOOLKIT (SrgbToNative identity),
// SHADER_SCRIPTING_ON vertex-index clip + dissolve dither. AUDIO_REACTIVE,
// ODS_RENDER/ODS_RENDER_CM and mobile variants are not ported. _Color is
// declared by the shader but unused in surf().
//
// Surface compiler autolinks transformed uv_MainTex/uv_BumpMap/uv_SpecTex and
// Input.color from the vertex stream; our common sample_* helpers apply the
// corresponding _<Tex>_ST transforms to raw uv0.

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
    // PrepForOds no-op; v.color = TbVertToSrgb(v.color) (identity).
    let wp = model_point(in.pos);
    o.pos = frame.view_proj * vec4f(wp, 1.0);
    o.world_pos = wp;
    o.uv = in.uv0.xy;
    o.color = tb_vert_to_srgb(in.color);
    o.id = f32(vid);
    let tbn = tangent_basis_ws(wp, in.normal, in.tangent);
    o.tbn0 = tbn[0];
    o.tbn1 = tbn[1];
    o.tbn2 = tbn[2];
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

    let spectex = sample_spec_tex(in.uv);
    let tex = sample_main(in.uv);

    // o.Alpha = tex.a * IN.color.a; alphatest:_Cutoff
    let alpha = tex.a * in.color.a;
    if (alpha < material.p__Cutoff.x) {
        discard;
    }

    // SrgbToNative is identity under NOTOOLKIT desktop.
    let albedo = srgb_to_native(tex * in.color).rgb;
    let smoothness = material.p__Shininess.x;
    let specular = srgb_to_native(material.p__SpecColor * spectex).rgb;

    let tnormal = unpack_normal(sample_bump(in.uv));
    let tbn = mat3x3f(in.tbn0, in.tbn1, in.tbn2);
    let world_normal = apply_normal_map(tbn, tnormal);

    let lit = standard_specular_light(
        albedo,
        world_normal,
        in.world_pos,
        specular,
        smoothness,
    );
    return vec4f(lit, 1.0);
}
