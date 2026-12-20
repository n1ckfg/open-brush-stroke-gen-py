// Port of Assets/Resources/Brushes/Basic/Comet/Comet.shader
// (Desktop/main branch, NOTOOLKIT, non-audio. HDR_EMULATED/HDR_SIMPLE, ODS,
// SELECTION_ON and AUDIO_REACTIVE branches are not ported; non-audio uses
// GetTime().y with staggered scrolling, matching the source.)

struct VOut {
    @builtin(position) pos: vec4f,
    @location(0) uv: vec2f,
    @location(1) color: vec4f,
    @location(2) id: f32,
};

@vertex
fn vs_main(in: VIn, @builtin(vertex_index) vid: u32) -> VOut {
    var o: VOut;
    // o.texcoord = TRANSFORM_TEX(v.texcoord, _MainTex)
    o.uv = transform_uv(in.uv0.xy, material.p__MainTex);
    o.color = tb_vert_to_native(in.color);
    o.pos = frame.view_proj * frame.model * vec4f(in.pos, 1.0);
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

    // Staggered scrolling for the "fire" effect (non-audio branch).
    let time = get_time_override().y * -material.p__Speed.x;
    let scroll1 = vec2f(in.uv.x + time, in.uv.y + time);
    let scroll2 = vec2f(in.uv.x + time * 1.5, in.uv.y);
    let scroll3 = vec2f(in.uv.x + time * 0.5, in.uv.y);

    // Each channel scrolls its own tileable pattern at a different rate.
    // i.uv was already TRANSFORM_TEX'd in vert; sample directly at raw UVs.
    let r = textureSample(t_MainTex, s_linear, scroll1).r;
    let g = textureSample(t_MainTex, s_linear, scroll2).g;
    let b = textureSample(t_MainTex, s_linear, scroll3).b;

    var gradient = (r + g + b) / 3.0;
    gradient *= (1.0 - in.uv.x);
    gradient = (pow(gradient, 2.0) + 0.125) * 3.0;

    let falloff = max((0.2 - in.uv.x) * 5.0, 0.0);
    let alpha_u = saturate(gradient + falloff);
    // Scalar promoted to vec2(s, s); _AlphaMask_ST is unused in Unity source.
    let tex = textureSample(t_AlphaMask, s_linear, vec2f(alpha_u, alpha_u)).r;

    var color = encode_hdr((tex * in.color).rgb);
    color = srgb_to_native(color);
    return color * material.p__Opacity.x;
}
