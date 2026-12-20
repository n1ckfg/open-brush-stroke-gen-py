// Port of Assets/Resources/Brushes/Basic/WaveformPulse/NeonPulse.shader
// Desktop/main branch: surface surf StandardSpecular vertex:vert, Blend One One.
// TbVertToSrgb is identity under NOTOOLKIT desktop, so the zero-initialized
// o.color assignment quirk in the Unity vert() does not alter the color.
// SHADER_SCRIPTING_ON clip/dissolve (screen-space dither). AUDIO_REACTIVE not
// compiled: deterministic non-audio timeline branch using GetTime().x.

struct VOut {
    @builtin(position) pos: vec4f,
    @location(0) color: vec4f,
    @location(1) tex: vec2f,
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
    o.color = tb_vert_to_srgb(in.color);
    o.tex = in.uv0.xy;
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

    let smoothness = 0.8;
    var specular = vec3f(0.05);

    var tex = in.tex;
    tex.x -= get_time_override().x * 15.0;
    tex.x = fmodf(abs(tex.x), 1.0);
    let neon = saturate(pow(10.0 * saturate(0.2 - tex.x), 5.0));

    var bloom = bloom_color(in.color, material.p__EmissionGain.x);
    let n = normalize(in.world_normal);
    let view_dir = normalize(camera_pos_ws() - in.world_pos);
    let rim = 1.0 - saturate(dot(view_dir, n));
    bloom = bloom * pow(saturate(1.0 - rim), 5.0);

    // SrgbToNative is identity under NOTOOLKIT desktop; SurfaceOutput emission
    // is float3 so the bloom alpha channel is dropped by the assignment.
    let emission = srgb_to_native(vec4f(bloom.rgb * neon, 1.0)).rgb;
    let dissolve = material.p__Dissolve.x;

    let albedo = vec3f(0.0) * dissolve;
    specular = specular * dissolve;
    let lit = standard_specular_light(
        albedo, n, in.world_pos, specular, smoothness);
    return vec4f(lit + emission * dissolve, dissolve);
}
