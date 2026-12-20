// Port of Assets/Resources/Brushes/Shared/Shaders/Special/AdditiveScrolling.shader
// Desktop/main branch: Blend SrcAlpha One, AlphaTest Greater .01, ColorMask RGB,
// Cull Off Lighting Off ZWrite Off. Source does not declare _ClipStart,
// _ClipEnd, or _Dissolve, so clip_by_vertex_index and dissolve_dither are
// intentionally omitted. SrcAlpha One is emulated by premultiplying RGB by
// alpha under the host additive One One pipeline.

struct VOut {
    @builtin(position) pos: vec4f,
    @location(0) color: vec4f,
    @location(1) uv: vec2f,
};

@vertex
fn vs_main(in: VIn) -> VOut {
    var o: VOut;
    let now = get_time_override();
    let orig_wp = model_point(in.pos);
    var wp = orig_wp;

    let t = hlsl_fmod(now.y * material.p__ScrollRate.x + in.color.a, 1.0);
    wp = wp + (t - 0.5) * material.p__ScrollDistance.xyz;
    let freq = material.p__ScrollJitterFrequency.x;
    let intensity = material.p__ScrollJitterIntensity.x;
    wp.x = wp.x + sin(t * freq + now.y) * intensity;
    wp.z = wp.z + cos(t * freq * 0.5 + now.y) * intensity;

    let fade = pow(max(1.0 - abs(2.0 * (t - 0.5)), 0.0), 3.0);
    let world_view = normalize(camera_pos_ws() - orig_wp);
    let world_normal = model_normal(in.normal);
    let falloff = abs(dot(world_normal, world_view));
    let alpha = fade * pow(max(falloff, 0.0), material.p__FalloffPower.x);

    o.pos = frame.view_proj * vec4f(wp, 1.0);
    o.color = vec4f(in.color.rgb, alpha);
    o.uv = transform_uv(in.uv0.xy, material.p__MainTex);
    return o;
}

@fragment
fn fs_main(in: VOut) -> @location(0) vec4f {
    let c = 2.0 * in.color * material.p__TintColor
        * textureSample(t_MainTex, s_linear, in.uv);
    // AlphaTest Greater .01
    if (c.a <= 0.01) {
        discard;
    }
    // Premultiply RGB by alpha for Unity Blend SrcAlpha One on host One One.
    return vec4f(c.rgb * c.a, c.a);
}
