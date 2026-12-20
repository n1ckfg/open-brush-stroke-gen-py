// Port of Assets/Resources/X/Brushes/MylarTube/MylarTube.shader
// Desktop/main branch: surface surf StandardSpecular vertex:vert addshadow,
// Cull Back, opaque (descriptor m_BlendMode=0), NOTOOLKIT,
// SHADER_SCRIPTING_ON clip/dissolve. AUDIO_REACTIVE, ODS_RENDER/
// ODS_RENDER_CM and mobile variants omitted. Noise.cginc include is unused.
//
// Vertex squeeze: radius = uv0.z, squeeze = sin(uv0.x * 3.14159),
// displacement = radius * normal * squeeze; vertex -= displacement *
// _SqueezeAmount and normal = normalize(normal + displacement * 2.5).
// surf() never assigns o.Normal, so direct o.Normal.y reads contribute 0 to
// the diffraction UV and lighting uses the squeezed mesh world normal.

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
    // PrepForOds no-op.
    let radius = in.uv0.z;
    let squeeze = sin(in.uv0.x * 3.14159);
    let squeeze_disp = radius * in.normal * squeeze;
    let squeezed_pos = in.pos - squeeze_disp * material.p__SqueezeAmount.x;
    let squeezed_normal = normalize(in.normal + squeeze_disp * 2.5);

    let wp = model_point(squeezed_pos);
    o.pos = frame.view_proj * vec4f(wp, 1.0);
    o.world_pos = wp;
    o.world_normal = model_normal(squeezed_normal);
    // Input.color autolinks from vertex color; TbVertToSrgb is identity.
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

    let smoothness = material.p__Shininess.x;
    let albedo = material.p__Color.rgb * in.color.rgb;
    let specular = material.p__SpecColor.rgb * in.color.rgb;

    let n = normalize(in.world_normal);
    let view_dir = normalize(camera_pos_ws() - in.world_pos);
    var rim = 1.0 - abs(dot(view_dir, n));
    rim *= 1.0 - pow(rim, 5.0);

    // o.Normal.y == 0 (unset surface normal default is tangent (0,0,1)).
    let diffraction = textureSample(
        t_MainTex,
        s_linear,
        vec2f(rim + get_time_override().x, rim),
    ).rgb;
    let emission = rim * (0.25 * diffraction * rim + 0.75 * diffraction * in.color.rgb);

    let lit = standard_specular_light(
        albedo,
        n,
        in.world_pos,
        specular,
        smoothness,
    );
    return vec4f(lit + emission, 1.0);
}
