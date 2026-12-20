// Port of Assets/Resources/Brushes/Basic/LightWire/LightWire.shader
// Desktop/main branch: surface surf StandardSpecular vertex:vert noshadow,
// Cull Back. Vertex-stage bulb inflation from uv0.z radius with envelope
// lights, fragment-stage light index/time blink and StandardSpecular lighting.
// SHADER_SCRIPTING_ON clip/dissolve. AUDIO_REACTIVE replaced by the
// deterministic non-audio GetTime().w timeline. NOTOOLKIT SrgbToNative* are
// identity, so the explicit SrgbToNative3 calls are identity here.
// _BumpMap and _Color are declared by the Unity material but never sampled or
// used by surf(); kept out of the body intentionally.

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

    // Radius is stored in texcoord.z (used to be tangent.w).
    let radius = in.uv0.z;
    let envelope = sin(fmodf(in.uv0.x * 2.0, 1.0) * 3.14159);
    let lights = select(0.0, 1.0, envelope < 0.15);
    let inflated = in.pos + in.normal * (lights * radius * 0.9);

    let wp = model_point(inflated);
    o.pos = frame.view_proj * vec4f(wp, 1.0);
    o.world_pos = wp;
    o.world_normal = model_normal(in.normal);
    o.uv_main = transform_uv(in.uv0.xy, material.p__MainTex);
    o.color = tb_vert_to_srgb(in.color);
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

    let envelope = sin(fmodf(in.uv_main.x * 2.0, 1.0) * 3.14159);
    let lights = select(0.0, 1.0, envelope < 0.1);
    let border = select(1.0, 0.0, abs(envelope - 0.1) < 0.01);
    var specular = vec3f(0.3 - lights * 0.15);
    let smoothness = 0.3 + lights * 0.3;

    // Non-audio timeline.
    let t = get_time_override().w;

    var color = in.color;
    if (lights > 0.5) {
        let colorindex_f = fmodf(in.uv_main.x * 2.0 + 0.5, 3.0);
        let colorindex = i32(colorindex_f);
        if (colorindex == 0) {
            color = vec4f(color.rgb * vec3f(0.2, 0.2, 1.0), color.a);
        } else if (colorindex == 1) {
            color = vec4f(color.rgb * vec3f(1.0, 0.2, 0.2), color.a);
        } else {
            color = vec4f(color.rgb * vec3f(0.2, 1.0, 0.2), color.a);
        }

        let lightindex = fmodf(in.uv_main.x * 2.0 + 0.5, 7.0);
        let timeindex = fmodf(t, 7.0);
        let delta = abs(lightindex - timeindex);
        let on = 1.0 - saturate(delta * 1.5);
        color = bloom_color(color * on, 0.7);
    }

    var albedo = (1.0 - lights) * color.rgb * vec3f(0.2);
    albedo = albedo * border;
    specular = specular * border;

    let emission = lights * color.rgb;

    // SrgbToNative3 is identity under NOTOOLKIT desktop.
    let n = normalize(in.world_normal);
    let lit = standard_specular_light(
        albedo, n, in.world_pos, specular, smoothness);
    return vec4f(lit + emission, 1.0);
}
