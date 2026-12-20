// Port of Assets/Resources/Brushes/Basic/WaveformParticles/WaveformParticles.shader
// (Desktop/main branch, NOTOOLKIT, non-audio: additive Blend One One /
// BlendOp Add,Min approximated by the renderer's additive One One blend,
// SHADER_SCRIPTING_ON clip/dissolve, Hdr.cginc base encodeHdr pass-through.)
//
// MidpointPlusLifetimeSpray quads store the per-vertex offset in uv1.xyz and
// the knot creation time in uv1.w. The non-audio branch uses
// lifetime = GetTime().y - uv1.w, release = saturate(lifetime * .1), and
// curl noise (Noise.cginc curlX/Y/Z via the shared snoise helpers in
// _common.wgsl) to displace each quad's midpoint. AUDIO_REACTIVE life-time
// override, SELECTION_ON, HDR_EMULATED/HDR_SIMPLE and ODS are not ported.

struct VOut {
    @builtin(position) pos: vec4f,
    @location(0) uv: vec2f,
    @location(1) color: vec4f,
    @location(2) id: f32,
};

@vertex
fn vs_main(in: VIn, @builtin(vertex_index) vid: u32) -> VOut {
    var o: VOut;

    let per_vert_offset = in.uv1.xyz;
    let lifetime = get_time_override().y - in.uv1.w;
    let release = saturate(lifetime * 0.1);

    let local_midpoint = in.pos - per_vert_offset;
    var world_midpoint = model_point(local_midpoint);

    // Non-audio branch: time = lifetime.
    let time = lifetime;
    let d = 10.0 + in.color.g * 3.0;
    let freq = 1.5 + in.color.r;
    let noise_pos = world_midpoint * freq + vec3f(time);
    let disp = vec3f(
        curl_x(noise_pos, d),
        curl_y(noise_pos, d),
        curl_z(noise_pos, d),
    );

    world_midpoint = world_midpoint + release * disp * 10.0;
    let world_pos = world_midpoint + per_vert_offset;
    o.pos = frame.view_proj * vec4f(world_pos, 1.0);

    o.color = in.color;
    o.uv = transform_uv(in.uv0.xy, material.p__MainTex);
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

    let c = in.color * material.p__TintColor
        * textureSample(t_MainTex, s_linear, in.uv);
    var hdr = encode_hdr(c.rgb * c.a);
    return hdr * material.p__Opacity.x;
}
