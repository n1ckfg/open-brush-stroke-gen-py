// Port of Assets/Resources/Brushes/Basic/HyperGrid/HyperGrid.shader
// (Desktop/main branch, NOTOOLKIT, non-audio. HDR_EMULATED/HDR_SIMPLE,
// ODS, selection and AUDIO_REACTIVE branches are not ported: _BeatOutput.x is
// a deterministic 0 and the audio-driven worldPos.y displacement is omitted.)

struct VOut {
    @builtin(position) pos: vec4f,
    @location(0) uv: vec2f,
    @location(1) color: vec4f,
    @location(2) id: f32,
};

@vertex
fn vs_main(in: VIn, @builtin(vertex_index) vid: u32) -> VOut {
    var o: VOut;
    let vert_color = tb_vert_to_srgb(in.color);

    // Object->world, subtract out canvas xf_CS into immutable local space.
    let world_pos = model_point(in.pos);
    let local_pos = (frame.inv_model * vec4f(world_pos, 1.0)).xyz;

    let time_y = get_time_override().y;
    let lifetime = time_y - in.uv1.w;
    let size = length(in.uv1.xyz);
    let release = saturate(lifetime);

    // Quantize vertices in canvas-local space, then restore world space.
    let q = (1.0 / size) * 0.5 + 5.0 * saturate(1.0 - release * 10.0);
    let quant_pos = ceil(local_pos * q) / q;
    let quant_world = (frame.model * vec4f(quant_pos, 1.0)).xyz;
    o.pos = frame.view_proj * vec4f(quant_world, 1.0);

    // o.color = 2 * v.color + v.color.yzxw * _BeatOutput.x (beat defaults 0).
    o.color = 2.0 * vert_color + vert_color.yzxw * 0.0;
    o.uv = in.uv0.xy;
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

    var c = in.color * material.p__TintColor * sample_main(in.uv);
    var hdr = encode_hdr(c.rgb * c.a);
    hdr = srgb_to_native(hdr);
    return hdr * material.p__Opacity.x;
}
