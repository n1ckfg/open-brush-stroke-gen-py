// Port of Assets/Resources/X/Brushes/KeijiroTube/KeijiroTube.shader
// Desktop/main branch: surface surf StandardSpecular vertex:vert
// alphatest:_Cutoff addshadow, Cull Back, non-audio, SHADER_SCRIPTING_ON
// clip/dissolve, PrepForOds no-op. Vertex pulse displacement along the normal
// uses uv0.x and GetTime().z (TimeOverride helper); radius is uv0.z.
// SurfaceOutputStandardSpecular leaves Alpha at its default 1.0, so the
// alphatest:_Cutoff check only rejects if _Cutoff > 1.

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
    // i.color = TbVertToNative(i.color) (identity on desktop NOTOOLKIT).
    let vert_color = tb_vert_to_native(in.color);

    let radius = in.uv0.z;
    let wave = sin(in.uv0.x - get_time_override().z);
    let pulse = smoothstep(0.45, 0.5, saturate(wave));
    let local_pos = in.pos - in.normal * (pulse * radius);

    let wp = model_point(local_pos);
    o.pos = frame.view_proj * vec4f(wp, 1.0);
    o.world_pos = wp;
    o.world_normal = model_normal(in.normal);
    o.color = vert_color;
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

    let albedo = material.p__Color.rgb * in.color.rgb;
    let specular = material.p__SpecColor.rgb * in.color.rgb;
    let alpha = 1.0;
    if (alpha < material.p__Cutoff.x) {
        discard;
    }

    let lit = standard_specular_light(
        albedo,
        in.world_normal,
        in.world_pos,
        specular,
        material.p__Shininess.x,
    );
    return vec4f(lit, 1.0);
}
