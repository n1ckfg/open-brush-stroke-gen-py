// Port of Assets/Resources/X/Brushes/BubbleWand/BubbleWand.shader
// Desktop/main Surface StandardSpecular branch (Blend One One, Cull Off,
// ZWrite Off, NOTOOLKIT, SHADER_SCRIPTING_ON vertex-index clip + dissolve
// dither). Noise.cginc curlX/Y/Z uses the shared snoise helpers in
// _common.wgsl. kDecimetersToWorldUnits == 1.0. AUDIO_REACTIVE and ODS are
// not ported (keyword unused/ODS is a no-op). The catalog descriptor has
// m_BlendMode=0 so the host issues the opaque pipeline; the shader body itself
// matches the Unity blend math. Source vertex order is preserved, including
// the `o.color = TbVertToSrgb(o.color)` / Input initialize quirk (identity
// under NOTOOLKIT, auto-populated Input.color = vertex color).

struct VOut {
    @builtin(position) pos: vec4f,
    @location(0) color: vec4f,
    @location(1) tex: vec2f,
    @location(2) id: f32,
    @location(3) world_pos: vec3f,
    @location(4) world_normal: vec3f,
};

fn bubblewand_displace(pos_in: vec3f, time_offset: f32, now: vec4f) -> vec3f {
    var pos = pos_in;
    let t = now.y * material.p__ScrollRate.x + time_offset;
    pos.x = pos.x + sin(
        t + now.y + pos.z * material.p__ScrollJitterFrequency.x
    ) * material.p__ScrollJitterIntensity.x;
    pos.z = pos.z + cos(
        t + now.y + pos.x * material.p__ScrollJitterFrequency.x
    ) * material.p__ScrollJitterIntensity.x;
    pos.y = pos.y + cos(
        t * 1.2 + now.y + pos.x * material.p__ScrollJitterFrequency.x
    ) * material.p__ScrollJitterIntensity.x;

    let time = now.x;
    let d = 30.0;
    let freq = 0.1;
    let p = pos * freq + vec3f(time);
    let disp = vec3f(curl_x(p, d), curl_y(p, d), curl_z(p, d));
    return material.p__ScrollJitterIntensity.x * disp;
}

@vertex
fn vs_main(in: VIn, @builtin(vertex_index) vid: u32) -> VOut {
    var o: VOut;
    let now = get_time_override();

    // Radius is texcoord.z.
    let radius = in.uv0.z;
    let wave = sin(in.uv0.x * 3.14159);
    let wave_displacement = radius * in.normal * wave;

    var vertex_pos = in.pos + wave_displacement;
    let displacement = bubblewand_displace(vertex_pos, 0.0, now);
    vertex_pos = vertex_pos + displacement;

    let perturbed_normal = normalize(
        in.normal + displacement * 2.5 + wave_displacement * 2.5);

    let wp = model_point(vertex_pos);
    o.pos = frame.view_proj * vec4f(wp, 1.0);
    o.world_pos = wp;
    o.world_normal = model_normal(perturbed_normal);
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

    // Hardcoded shiny specular values.
    var smoothness = 0.9;
    var specular = 0.6 * srgb_to_native(in.color).rgb;
    let albedo = vec3f(0.0);

    // WorldNormalVector(IN, o.Normal) with default o.Normal = (0,0,1).
    let n = normalize(in.world_normal);
    let view_dir = normalize(camera_pos_ws() - in.world_pos);
    var rim = 1.0 - abs(dot(view_dir, n));
    rim = rim * (1.0 - pow(rim, 5.0));

    // Thin slit diffraction texture ramp lookup; o.Normal.y == 0.
    let now = get_time_override();
    let diffraction = textureSample(
        t_MainTex, s_linear, vec2f(rim + now.x, rim)).rgb;
    var emission = rim * (
        0.25 * diffraction * rim + 0.75 * diffraction * in.color.rgb);
    emission = emission * material.p__Opacity.x;
    specular = specular * material.p__Opacity.x;
    smoothness = smoothness * material.p__Opacity.x;

    let lit = standard_specular_light(
        albedo, n, in.world_pos, specular, smoothness);
    return vec4f(lit + emission, 1.0);
}
