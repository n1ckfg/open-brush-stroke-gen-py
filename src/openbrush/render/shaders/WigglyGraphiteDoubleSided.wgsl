// Port of Assets/Resources/Brushes/Basic/WigglyGraphite/WigglyGraphiteDoubleSided.shader
// Desktop/main Surface StandardSpecular branch (Cull Off, Queue AlphaTest,
// RenderType TransparentCutout, NOTOOLKIT TbVertToSrgb identity,
// SHADER_SCRIPTING_ON vertex-index clip + dissolve dither). Non-audio flipbook
// branch: anim = ceil(fmod(GetTime().y * 12, 6)). Manually discards
// o.Alpha < _Cutoff then forces alpha 1. `o.Normal.z *= IN.vface` flips the
// default tangent-space normal for back faces. _SecondaryTex is declared but
// never sampled; AUDIO_REACTIVE / SELECTION_ON / ODS are not ported.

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
    // Surface Input uv_MainTex applies _MainTex ST.
    o.uv_main = transform_uv(in.uv0.xy, material.p__MainTex);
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

    var scroll_uv = in.uv_main;
    // Animate flipbook motion.
    let anim = ceil(hlsl_fmod(get_time_override().y * 12.0, 6.0));
    scroll_uv.x = scroll_uv.x + anim;
    scroll_uv.x = scroll_uv.x * 1.1;

    let tex_alpha = textureSample(t_MainTex, s_linear, scroll_uv).w;
    let alpha = tex_alpha * in.color.a;
    if (alpha < material.p__Cutoff.x) {
        discard;
    }

    // o.Specular = 0; o.Smoothness = 0; o.Albedo = IN.color.rgb;
    // o.Alpha = 1; o.Normal.z = vface (default tangent normal (0,0,1)).
    let vface = select(-1.0, 1.0, is_front);
    let shaded_normal = in.world_normal * vface;
    let lit = standard_specular_light(
        in.color.rgb,
        shaded_normal,
        in.world_pos,
        vec3f(0.0),
        0.0,
    );
    return vec4f(lit, 1.0);
}
