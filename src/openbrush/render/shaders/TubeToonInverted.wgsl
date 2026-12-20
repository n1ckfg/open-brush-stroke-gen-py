// Port of Assets/Resources/Brushes/Basic/TubeToonInverted/TubeToonInverted.shader
// Desktop/main branch: Unity uses two passes:
//   Pass 1 (Cull Back, vert + fragBlack): uninflated front faces, black.
//   Pass 2 (Cull Front, vertEdge + fragColor): all vertices inflated by
//     length(xf_I_CS * (0.05,0,0)) along the object-space normal, back faces
//     only, output vertex color with alpha forced to 1 and normal.y*0.2 added.
// Renderer contract note: the offscreen renderer issues a single pipeline per
// body with cull_mode="none" and one vs_main/fs_main pair, so the separate
// Cull Back black fill pass cannot be drawn as its own pass. This port fully
// implements the coloured edge pass (vertEdge + fragColor) and emulates its
// Cull Front via front_facing discard in the fragment stage; the black front
// fill from pass 1 is omitted (documented limitation, analogous to the
// existing Toon port omitting its outline pass). SHADER_SCRIPTING_ON
// clip/dissolve is applied as in both Unity passes.

struct VOut {
    @builtin(position) pos: vec4f,
    @location(0) color: vec4f,
    @location(1) id: f32,
};

@vertex
fn vs_main(in: VIn, @builtin(vertex_index) vid: u32) -> VOut {
    var o: VOut;

    // As the scale goes up the outline gets smaller (inverse canvas scale).
    let edge_scale = length(
        (frame.inv_model * vec4f(0.05, 0.0, 0.0, 0.0)).xyz);

    // vertInflate(v, scale): inflate along object-space normal.
    let pos_os = in.pos + in.normal * edge_scale;
    let wp = model_point(pos_os);
    o.pos = frame.view_proj * vec4f(wp, 1.0);

    // vertInflate color math: raw v.color, alpha forced to 1,
    // o.color.xyz += v.normal.y * .2.
    o.color = vec4f(
        in.color.rgb + vec3f(in.normal.y * 0.2),
        1.0,
    );
    o.id = f32(vid);
    return o;
}

@fragment
fn fs_main(
    in: VOut,
    @builtin(front_facing) is_front: bool,
) -> @location(0) vec4f {
    if (clip_by_vertex_index(in.id)) {
        discard;
    }
    if (dissolve_dither(in.pos.xy)) {
        discard;
    }

    // Cull Front emulation for the second pass.
    if (is_front) {
        discard;
    }

    // fragColor returns i.color (fog omitted).
    return in.color;
}
