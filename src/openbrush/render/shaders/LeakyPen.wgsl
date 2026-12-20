// Port of Assets/Resources/X/Brushes/LeakyPen/LeakyPen.shader
// Desktop/main Surface StandardSpecular branch (Cull Back, Queue AlphaTest,
// RenderType TransparentCutout, alphatest:_Cutoff, SHADER_SCRIPTING_ON vertex
// index clip + dissolve dither). NOTOOLKIT TbVertToNative is identity.
// ODS_RENDER / ODS_RENDER_CM are no-ops. Surface alpha is o.Alpha (the
// descriptor m_BlendMode=1 alpha-blends it); the source's float3 -> scalar
// assignment truncates to the .x channel, matching HLSL implicit truncation.

struct VOut {
    @builtin(position) pos: vec4f,
    @location(0) uv_main: vec2f,
    @location(1) uv_secondary: vec2f,
    @location(2) color: vec4f,
    @location(3) id: f32,
    @location(4) world_pos: vec3f,
    @location(5) world_normal: vec3f,
};

@vertex
fn vs_main(in: VIn, @builtin(vertex_index) vid: u32) -> VOut {
    var o: VOut;
    let wp = model_point(in.pos);
    o.pos = frame.view_proj * vec4f(wp, 1.0);
    o.world_pos = wp;
    o.world_normal = model_normal(in.normal);
    // Surface Input auto-generates uv_MainTex / uv_SecondaryTex via each
    // texture's ST transform.
    o.uv_main = transform_uv(in.uv0.xy, material.p__MainTex);
    o.uv_secondary = transform_uv(in.uv0.xy, material.p__SecondaryTex);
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

    // float3 secondary_tex = tex2D(_MainTex, IN.uv_SecondaryTex).rgb;
    // The source samples _MainTex (not _SecondaryTex) at the SecondaryTex UV.
    let secondary_tex = textureSample(
        t_MainTex, s_linear, in.uv_secondary).rgb;
    // float primary_tex = tex2D(_MainTex, IN.uv_MainTex).w;
    let primary_tex = textureSample(
        t_MainTex, s_linear, in.uv_main).w;
    // float3 tex = secondary_tex * primary_tex;
    // o.Alpha = tex * IN.color.a;  (float3 -> half truncates to .x)
    let alpha = secondary_tex.r * primary_tex * in.color.a;

    // alphatest:_Cutoff
    if (alpha < material.p__Cutoff.x) {
        discard;
    }

    // o.Specular = 0; o.Albedo = IN.color.rgb; Smoothness defaults to 0.
    let lit = standard_specular_light(
        in.color.rgb,
        in.world_normal,
        in.world_pos,
        vec3f(0.0),
        0.0,
    );
    return vec4f(lit, alpha);
}
