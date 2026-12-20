// Port of Assets/Resources/Brushes/Basic/Wireframe/Wireframe.shader
// (Desktop/main branch, NOTOOLKIT, non-audio. ODS and AUDIO_REACTIVE
// waveform variants are not ported.)

struct VOut {
    @builtin(position) pos: vec4f,
    @location(0) uv: vec2f,
    @location(1) color: vec4f,
    @location(2) id: f32,
};

@vertex
fn vs_main(in: VIn, @builtin(vertex_index) vid: u32) -> VOut {
    var o: VOut;
    o.pos = frame.view_proj * frame.model * vec4f(in.pos, 1.0);
    // Wireframe.shader assigns v.texcoord directly (no TRANSFORM_TEX).
    o.uv = in.uv0.xy;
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

    var w = 0.0;
    if (abs(in.uv.x - 0.5) > 0.45) {
        w += 1.0;
    }
    if (abs(in.uv.y - 0.5) > 0.45) {
        w += 1.0;
    }
    let color = in.color * w;
    return color * material.p__Opacity.x;
}
