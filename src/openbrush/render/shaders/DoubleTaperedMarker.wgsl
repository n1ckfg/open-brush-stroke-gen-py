// Port of Assets/Resources/Brushes/Basic/DoubleTaperedMarker/DoubleTaperedMarker.shader
// (Desktop/main branch: unlit, Cull Off, inline taper from TEXCOORD0.x and
// TEXCOORD1.xyz, SHADER_SCRIPTING_ON clip/dissolve, fog omitted.)

struct VOut {
    @builtin(position) pos: vec4f,
    @location(0) color: vec4f,
    @location(1) id: f32,
};

@vertex
fn vs_main(in: VIn, @builtin(vertex_index) vid: u32) -> VOut {
    var o: VOut;
    let envelope = sin(in.uv0.x * 3.14159);
    let width_multiplier = 1.0 - envelope;
    let local_pos = in.pos + (-in.uv1.xyz) * width_multiplier;
    o.pos = frame.view_proj * frame.model * vec4f(local_pos, 1.0);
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

    // float4 color = float4(i.color.rgb, 1);
    return vec4f(in.color.rgb, 1.0);
}
