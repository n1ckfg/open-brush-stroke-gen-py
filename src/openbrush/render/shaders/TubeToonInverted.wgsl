// Port of Assets/Resources/Brushes/Basic/TubeToonInverted/TubeToonInverted.shader
// Desktop/main branch: Unity uses two passes (both exposed in SHADER_PASSES):
//   Pass 1 (cull="back"):  vs_fill / fs_fill (uninflated black front fill)
//   Pass 2 (cull="front"): vs_main / fs_main (inflated coloured edge pass)
// SHADER_SCRIPTING_ON clip/dissolve is applied in both passes.

struct VOut {
    @builtin(position) pos: vec4f,
    @location(0) color: vec4f,
    @location(1) id: f32,
};

@vertex
fn vs_fill(in: VIn, @builtin(vertex_index) vid: u32) -> VOut {
    var o: VOut;
    let wp = model_point(in.pos);
    o.pos = frame.view_proj * vec4f(wp, 1.0);
    o.color = vec4f(0.0, 0.0, 0.0, 1.0);
    o.id = f32(vid);
    return o;
}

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
fn fs_fill(in: VOut) -> @location(0) vec4f {
    if (clip_by_vertex_index(in.id)) {
        discard;
    }
    if (dissolve_dither(in.pos.xy)) {
        discard;
    }
    return vec4f(0.0, 0.0, 0.0, 1.0);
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

    // Back-face guard (matches Cull Front pass even when run single-pass).
    if (is_front) {
        discard;
    }

    return in.color;
}
