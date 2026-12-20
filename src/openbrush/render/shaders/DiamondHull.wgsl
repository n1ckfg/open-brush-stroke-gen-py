// Port of Assets/Resources/Brushes/Basic/DiamondHull/DiamondHull.shader
// Desktop/main branch: surface surf StandardSpecular vertex:vert nofog,
// Blend One One, Cull Off ZWrite Off, NOTOOLKIT, SHADER_SCRIPTING_ON
// clip/dissolve. AUDIO_REACTIVE / SELECTION_ON / mobile variants omitted.
// Morpho thin-film diffraction (rs/rp/ts/tp/thinFilmReflectance/
// GetDiffraction) is fully ported. Noise.cginc include is unused by surf.
//
// Surface compiler defaults o.Normal to tangent-space (0,0,1) since surf()
// never assigns it; the source's direct o.Normal reads therefore contribute
// x=y=0 to the texture UV and I=(0,0,1) to GetDiffraction. Lighting uses the
// mesh world normal (same convention as other un-normal-mapped surface ports).

fn dh_rs(n1: f32, n2: f32, cos_i: f32, cos_t: f32) -> f32 {
    return (n1 * cos_i - n2 * cos_t) / (n1 * cos_i + n2 * cos_t);
}

fn dh_rp(n1: f32, n2: f32, cos_i: f32, cos_t: f32) -> f32 {
    return (n2 * cos_i - n1 * cos_t) / (n1 * cos_t + n2 * cos_i);
}

fn dh_ts(n1: f32, n2: f32, cos_i: f32, cos_t: f32) -> f32 {
    return 2.0 * n1 * cos_i / (n1 * cos_i + n2 * cos_t);
}

fn dh_tp(n1: f32, n2: f32, cos_i: f32, cos_t: f32) -> f32 {
    return 2.0 * n1 * cos_i / (n1 * cos_t + n2 * cos_i);
}

fn thin_film_reflectance(
    cos0: f32,
    lambda: f32,
    thickness: f32,
    n0: f32,
    n1: f32,
    n2: f32,
) -> f32 {
    let PI_L: f32 = 3.1415926536;
    let d10 = select(PI_L, 0.0, n1 > n0);
    let d12 = select(PI_L, 0.0, n1 > n2);
    let delta = d10 + d12;

    let sin1 = pow(n0 / n1, 2.0) * (1.0 - pow(cos0, 2.0));
    if (sin1 > 1.0) {
        return 1.0;
    }
    let cos1 = sqrt(max(1.0 - sin1, 0.0));

    let sin2 = pow(n0 / n2, 2.0) * (1.0 - pow(cos0, 2.0));
    if (sin2 > 1.0) {
        return 1.0;
    }
    let cos2 = sqrt(max(1.0 - sin2, 0.0));

    let alpha_s = dh_rs(n1, n0, cos1, cos0) * dh_rs(n1, n2, cos1, cos2);
    let alpha_p = dh_rp(n1, n0, cos1, cos0) * dh_rp(n1, n2, cos1, cos2);
    let beta_s = dh_ts(n0, n1, cos0, cos1) * dh_ts(n1, n2, cos1, cos2);
    let beta_p = dh_tp(n0, n1, cos0, cos1) * dh_tp(n1, n2, cos1, cos2);

    let phi = (2.0 * PI_L / lambda) * (2.0 * n1 * thickness * cos1) + delta;

    let ts = pow(beta_s, 2.0)
        / (pow(alpha_s, 2.0) - 2.0 * alpha_s * cos(phi) + 1.0);
    let tp = pow(beta_p, 2.0)
        / (pow(alpha_p, 2.0) - 2.0 * alpha_p * cos(phi) + 1.0);

    let beam_ratio = (n2 * cos2) / (n0 * cos0);
    let t = beam_ratio * (ts + tp) / 2.0;
    return 1.0 - t;
}

fn get_diffraction(thick_tex: vec3f, I: vec3f, N: vec3f) -> vec3f {
    let thickness_min: f32 = 250.0;
    let thickness_max: f32 = 400.0;
    let nmedium: f32 = 1.0;
    let nfilm: f32 = 1.3;
    let ninternal: f32 = 1.0;

    let cos0 = abs(dot(I, N));
    let t = (thick_tex.x + thick_tex.y + thick_tex.z) / 3.0;
    let thick = thickness_min * (1.0 - t) + thickness_max * t;

    let red = thin_film_reflectance(cos0, 650.0, thick, nmedium, nfilm, ninternal);
    let green = thin_film_reflectance(cos0, 510.0, thick, nmedium, nfilm, ninternal);
    let blue = thin_film_reflectance(cos0, 475.0, thick, nmedium, nfilm, ninternal);
    return vec3f(red, green, blue);
}

struct VOut {
    @builtin(position) pos: vec4f,
    @location(0) color: vec4f,
    @location(1) id: f32,
    @location(2) world_pos: vec3f,
    @location(3) world_normal: vec3f,
};

@vertex
fn vs_main(in: VIn, @builtin(vertex_index) vid: u32) -> VOut {
    var o: VOut;
    // PrepForOds no-op. Input color is passed through as sRGB (the odd
    // o.color = TbVertToSrgb(o.color) line is a no-op under NOTOOLKIT before
    // UNITY_INITIALIZE_OUTPUT zeroes the Input struct; Input.color autolinks
    // from the appdata vertex color).
    let wp = model_point(in.pos);
    o.pos = frame.view_proj * vec4f(wp, 1.0);
    o.world_pos = wp;
    o.world_normal = model_normal(in.normal);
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

    let smoothness = 0.8;
    var albedo = in.color.rgb * 0.2;

    let view_dir = normalize(camera_pos_ws() - in.world_pos);
    let world_normal = normalize(in.world_normal);

    var rim = 1.0 - abs(dot(view_dir, world_normal));
    rim *= 1.0 - pow(rim, 5.0);

    let I = camera_pos_ws() - in.world_pos;
    rim = mix(
        rim,
        150.0,
        1.0 - saturate(abs(dot(normalize(I), world_normal)) / 0.1),
    );

    // o.Normal defaults to tangent-space (0,0,1) -> x=y=0 in the UV lookup.
    let noise_x = rim + get_time_override().x * 0.3;
    let thick_tex = textureSample(t_MainTex, s_linear, vec2f(noise_x, rim)).xyz;
    let diffraction = get_diffraction(thick_tex, vec3f(0.0, 0.0, 1.0), view_dir);

    var emission = rim * in.color.rgb * diffraction * 0.5
        + rim * diffraction * 0.25;
    var specular = srgb_to_native(in.color).rgb * clamp(diffraction, vec3f(0.0), vec3f(1.0));

    let opacity = material.p__Opacity.x;
    emission *= opacity;
    albedo *= opacity;
    specular *= opacity;

    let lit = standard_specular_light(
        albedo,
        world_normal,
        in.world_pos,
        specular,
        smoothness,
    );
    return vec4f(lit + emission, 1.0);
}
