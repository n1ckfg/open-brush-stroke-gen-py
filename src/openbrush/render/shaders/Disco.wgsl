// Port of Assets/Resources/Brushes/Basic/Disco/Disco.shader
// (Desktop/main branch: surface surf StandardSpecular noshadow, Cull Back,
// non-audio branch, SHADER_SCRIPTING_ON clip/dissolve, PrepForOds no-op.)
//
// Vertex animation is the exact non-audio waveform displacement along the
// vertex normal using GetTime().z and radius TEXCOORD0.z. In the surface
// stage, the Unity source derives a geometric world face normal from screen
// derivatives, then computes the tangent-space normal
//   -cross(cross((0,0,1), worldNormal), worldNormal)
// and lets the surface shader's TBN transform it to world space. This port
// keeps that derivation and transforms the result with the mesh TBN (with a
// safe fallback if the hack normal is degenerate). The emission hot spot uses
// the derivative-derived world face normal directly, as in the source.

struct VOut {
    @builtin(position) pos: vec4f,
    @location(0) uv_main: vec2f,
    @location(1) color: vec4f,
    @location(2) id: f32,
    @location(3) world_pos: vec3f,
    @location(4) tbn0: vec3f,
    @location(5) tbn1: vec3f,
    @location(6) tbn2: vec3f,
};

@vertex
fn vs_main(in: VIn, @builtin(vertex_index) vid: u32) -> VOut {
    var o: VOut;
    let t = get_time_override().z;
    let u_tile_rate = 10.0;
    let wave_intensity = 0.6;
    let radius = in.uv0.z;
    // Ensure t wraps (1.0 -> 0.0) to avoid cracks at the seam.
    let theta = fmodf(in.uv0.y, 1.0);
    let s = sin(t + in.uv0.x * u_tile_rate + theta * 10.0);
    let wave = 1.0 - (s + 1.0);
    let displacement = wave * wave * wave_intensity * radius;
    let local_pos = in.pos + in.normal * displacement;
    let wp = model_point(local_pos);
    o.pos = frame.view_proj * vec4f(wp, 1.0);
    o.world_pos = wp;
    o.uv_main = in.uv0.xy;
    let tbn = tangent_basis_ws(wp, in.normal, in.tangent);
    o.tbn0 = tbn[0];
    o.tbn1 = tbn[1];
    o.tbn2 = tbn[2];
    o.color = tb_vert_to_native(in.color);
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

    let tex = sample_main(in.uv_main);
    let albedo = tex.rgb * material.p__Color.rgb * in.color.rgb;

    // Unity: worldNormal = normalize(cross(ddy(worldPos), ddx(worldPos)));
    let raw_n = cross(dpdy(in.world_pos), dpdx(in.world_pos));
    let nl = length(raw_n);
    let world_normal = select(vec3f(0.0, 0.0, 1.0), raw_n / nl, nl > 1e-8);

    // Unity tangent-space normal hack:
    //   o.Normal = normalize(-cross(cross(float3(0,0,1), worldNormal), worldNormal));
    // then transformed to world space by the surface shader TBN.
    let hack_raw = -cross(cross(vec3f(0.0, 0.0, 1.0), world_normal), world_normal);
    let hl = length(hack_raw);
    let tnormal = select(vec3f(0.0, 0.0, 1.0), hack_raw / hl, hl > 1e-8);
    let tbn = mat3x3f(in.tbn0, in.tbn1, in.tbn2);
    let shade_normal = apply_normal_map(tbn, tnormal);

    let specular = material.p__SpecColor.rgb * in.color.rgb;
    let lit = standard_specular_light(
        albedo,
        shade_normal,
        in.world_pos,
        specular,
        material.p__Shininess.x,
    );

    // Add a fake "disco ball" hot spot.
    let fake_light = pow(abs(dot(world_normal, vec3f(0.0, 1.0, 0.0))), 100.0);
    let emission = in.color.rgb * fake_light * 200.0;
    return vec4f(lit + emission, 1.0);
}
