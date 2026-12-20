// Port of Assets/Resources/Brushes/Basic/Petal/Petal.shader
// Desktop/main Surface StandardSpecular branch (Cull Off, opaque, NOTOOLKIT
// TbVertToNative identity, SHADER_SCRIPTING_ON vertex-index clip + dissolve
// dither). AUDIO_REACTIVE has no compiled branch (keyword unused in body),
// SELECTION_ON / SURF_FRAG_MOBILESELECT are no-ops, ODS_RENDER is no-op.
// _MainTex is declared and its ST transforms uv_MainTex but the texture is not
// sampled; only uv_MainTex.x drives the centre-outward gradient and AO.

struct VOut {
    @builtin(position) pos: vec4f,
    @location(0) uv_main: vec2f,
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
    o.uv_main = transform_uv(in.uv0.xy, material.p__MainTex);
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

    // Fade from center outward (dark to light):
    //   darker_color = IN.color * 0.6
    //   finalColor = lerp(IN.color, darker_color, 1 - IN.uv_MainTex.x)
    let darker_color = in.color * 0.6;
    let final_color = mix(in.color, darker_color, 1.0 - in.uv_main.x);

    // fAO = IN.vface == -1 ? .5 * IN.uv_MainTex.x : 1
    let f_ao = select(0.5 * in.uv_main.x, 1.0, is_front);

    // o.Albedo = finalColor * fAO;  (float4 -> half3 truncates to rgb)
    let albedo = final_color.rgb * f_ao;
    let specular = material.p__SpecColor.rgb * f_ao;
    let lit = standard_specular_light(
        albedo,
        in.world_normal,
        in.world_pos,
        specular,
        material.p__Shininess.x,
    );
    return vec4f(lit, 1.0);
}
