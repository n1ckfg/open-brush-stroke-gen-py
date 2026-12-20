// Port of Assets/Resources/Brushes/Basic/WigglyGraphite/WigglyGraphiteSingleSided.shader
// Desktop/main Surface StandardSpecular branch (Cull Back enforced via
// SHADER_CULL_MODES, Queue AlphaTest, NOTOOLKIT TbVertToSrgb identity).
// Source does not declare _ClipStart, _ClipEnd, or _Dissolve, so clip and
// dissolve are intentionally omitted. Preserves the source quirk where
// secondary_tex samples _MainTex (not _SecondaryTex) at uv_SecondaryTex, and
// HLSL float3-to-float truncation assigns `.x` to o.Alpha.
// AUDIO_REACTIVE and ODS variants are not ported.

struct VOut {
    @builtin(position) pos: vec4f,
    @location(0) uv_main: vec2f,
    @location(1) uv_secondary: vec2f,
    @location(2) color: vec4f,
    @location(3) world_pos: vec3f,
    @location(4) world_normal: vec3f,
};

@vertex
fn vs_main(in: VIn) -> VOut {
    var o: VOut;
    let wp = model_point(in.pos);
    o.pos = frame.view_proj * vec4f(wp, 1.0);
    o.world_pos = wp;
    o.world_normal = model_normal(in.normal);
    o.uv_main = transform_uv(in.uv0.xy, material.p__MainTex);
    o.uv_secondary = transform_uv(in.uv0.xy, material.p__SecondaryTex);
    o.color = tb_vert_to_srgb(in.color);
    return o;
}

@fragment
fn fs_main(in: VOut) -> @location(0) vec4f {
    var scroll_uv = in.uv_main;
    let anim = ceil(hlsl_fmod(get_time_override().y * 12.0, 6.0));
    scroll_uv.x = scroll_uv.x + anim;
    scroll_uv.x = scroll_uv.x * 1.1;

    // Faithful source quirk: samples _MainTex at uv_SecondaryTex.
    let secondary_tex = textureSample(t_MainTex, s_linear, in.uv_secondary).rgb;
    let primary_tex = textureSample(t_MainTex, s_linear, scroll_uv).w;
    let tex = secondary_tex * primary_tex;
    // HLSL float3 -> float truncation uses .x component.
    let alpha = tex.x * in.color.a;
    if (alpha < material.p__Cutoff.x) {
        discard;
    }

    let lit = standard_specular_light(
        in.color.rgb,
        in.world_normal,
        in.world_pos,
        vec3f(0.0),
        0.0,
    );
    return vec4f(lit, 1.0);
}
