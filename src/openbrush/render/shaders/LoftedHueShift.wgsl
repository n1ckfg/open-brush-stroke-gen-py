// Port of Assets/Resources/X/Brushes/LoftedHueShift/LoftedHueShift.shader
// (Desktop/main branch: surface surf StandardSpecular, Cull Back,
// SHADER_SCRIPTING_ON clip/dissolve screen-space dither, ColorSpace.cginc
// hue06_to_base_rgb, StandardSpecular lighting rig from _common.wgsl.)
//
// No AUDIO_REACTIVE block is present in the Unity source. HLSL truncation
// quirks are preserved: `shift += IN.color` uses the red channel, the
// `hue06_to_base_rgb(IN.color * shift)` scalar argument takes the red channel
// of the float4 product, and the scalar `float huevignette` initializer from
// float2 uv takes the U component only. _Color is declared but never used by
// surf(); _Specular comes from _SpecColor.rgb.

struct VOut {
    @builtin(position) pos: vec4f,
    @location(0) uv: vec2f,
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
    o.uv = in.uv0.xy;
    o.color = in.color;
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

    // Surface-generated uv_MainTex applies TRANSFORM_TEX once.
    let uv_main = transform_uv(in.uv, material.p__MainTex);
    let tex = textureSample(t_MainTex, s_linear, uv_main) * in.color;

    // Hijack colorspace to make a hue shift.
    let shift = 5.0 + in.color.r;
    let hueshift = hue06_to_base_rgb(in.color.r * shift);
    let color_shift = vec4f(hueshift, 1.0);
    let huevignette = pow(abs(uv_main.x - 0.5) * 2.0, 2.0);

    let albedo = mix(tex.rgb, color_shift.rgb, saturate(huevignette));
    let lit = standard_specular_light(
        albedo,
        in.world_normal,
        in.world_pos,
        material.p__SpecColor.rgb,
        material.p__Shininess.x,
    );
    return vec4f(lit, 1.0);
}
