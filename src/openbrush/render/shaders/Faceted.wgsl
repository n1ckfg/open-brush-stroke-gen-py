// Port of Assets/Resources/Brushes/Shared/Shaders/Special/Faceted.shader
// Desktop/main branch, Cull Back, opaque (descriptor m_BlendMode=0).
// PrepForOds is a no-op without ODS_RENDER; _MainTex/_MainTex_ST are declared
// in Unity but the fragment stage never samples them. SHADER_SCRIPTING_ON
// vertex-index clip + dissolve dither are ported. The fragment derives a
// geometric face normal from screen-space derivatives of worldPos and maps it
// through _ColorX/_ColorY/_ColorZ, preserving the incoming vertex alpha.

struct VOut {
    @builtin(position) pos: vec4f,
    @location(0) color: vec4f,
    @location(1) world_pos: vec3f,
    @location(2) id: f32,
};

@vertex
fn vs_main(in: VIn, @builtin(vertex_index) vid: u32) -> VOut {
    var o: VOut;
    let wp = model_point(in.pos);
    o.pos = frame.view_proj * vec4f(wp, 1.0);
    o.world_pos = wp;
    // Faceted.shader assigns v.color directly (no TbVertToNative call).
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

    // float3 n = normalize(cross(ddy(i.worldPos), ddx(i.worldPos)));
    let raw_n = cross(dpdy(in.world_pos), dpdx(in.world_pos));
    let nl = length(raw_n);
    let n = select(vec3f(0.0, 0.0, 1.0), raw_n / nl, nl > 1e-8);

    // lerp(0, _ColorX, n.x) + lerp(0, _ColorY, n.y) + lerp(0, _ColorZ, n.z)
    let rgb = material.p__ColorX.rgb * n.x
        + material.p__ColorY.rgb * n.y
        + material.p__ColorZ.rgb * n.z;
    return vec4f(rgb, in.color.a);
}
