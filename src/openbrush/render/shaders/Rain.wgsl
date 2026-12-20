// Port of Assets/Resources/X/Brushes/Rain/Rain.shader
// (Desktop/main branch, NOTOOLKIT, non-audio. HDR_EMULATED/HDR_SIMPLE and ODS
// branches are not ported. The shader overwrites _Bulge = 2.25 in vert, so the
// material property is intentionally ignored, matching Unity.)

struct VOut {
    @builtin(position) pos: vec4f,
    @location(0) uv: vec2f,
    @location(1) color: vec4f,
    @location(2) world_pos: vec3f,
    @location(3) id: f32,
};

@vertex
fn vs_main(in: VIn, @builtin(vertex_index) vid: u32) -> VOut {
    var o: VOut;
    let vert_color = tb_vert_to_srgb(in.color);

    // Inflate the tube outward using uv0.z (tube radius).
    let radius = in.uv0.z;
    let displaced = in.pos + in.normal * (2.25 * radius);

    let wp = model_point(displaced);
    o.world_pos = wp;
    o.pos = frame.view_proj * vec4f(wp, 1.0);
    o.uv = transform_uv(in.uv0.xy, material.p__MainTex);
    o.color = tb_vert_to_native(vert_color);
    o.id = f32(vid);
    return o;
}

fn rand_1_05(uv: vec2f) -> f32 {
    let noise = vec2f(
        fracf(sin(dot(uv, vec2f(12.9898, 78.233) * 2.0)) * 4550.0)
    );
    return abs(noise.x) * 0.7;
}

@fragment
fn fs_main(in: VOut) -> @location(0) vec4f {
    if (clip_by_vertex_index(in.id)) {
        discard;
    }
    if (dissolve_dither(in.pos.xy)) {
        discard;
    }

    let time_y = get_time_override().y;
    let u_scale = material.p__Speed.x;
    let t = fmodf(time_y * 4.0 * u_scale, u_scale);

    // Rescale U coordinate in 0:u_scale, then shift by the scrolling time.
    var u = in.uv.x * u_scale - t;

    // Per-face strip ID from the V coordinate.
    let row_id = f32(i32(in.uv.y * material.p__NumSides.x));
    let rnd = rand_1_05(vec2f(row_id, row_id));

    // Stagger each strip and wrap U back into 0:u_scale.
    u += rnd * time_y * 2.75 * u_scale;
    u = fmodf(u, u_scale);

    let v = in.uv.y * material.p__NumSides.x;

    // i.texcoord was already TRANSFORM_TEX'd in vert; sample directly.
    var tex = textureSample(t_MainTex, s_linear, vec2f(u, v));
    tex = select(tex, vec4f(0.0), u < 0.0);
    tex = select(tex, vec4f(0.0), u > 1.0);

    // Fade at the edges of the stroke.
    let fade = pow(abs(in.uv.x * 0.25), 9.0);
    let color = in.color * tex;
    let final_color = mix(color, vec4f(0.0), saturate(fade));

    var out_c = encode_hdr(final_color.rgb * final_color.a);
    out_c = srgb_to_native(out_c);
    return out_c * material.p__Opacity.x;
}
