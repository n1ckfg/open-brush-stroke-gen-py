// Port of Assets/Resources/Brushes/Basic/Streamers/Streamers.shader
// Desktop/main particle pass: Blend One One / BlendOp Add,Min (descriptor
// m_BlendMode=2 additive), AlphaTest Greater .01, ColorMask RGBA, Cull Off
// Lighting Off ZWrite Off, NOTOOLKIT TbVertToSrgb/SrgbToNative identity,
// SHADER_SCRIPTING_ON clip/dissolve, Hdr encodeHdr pass-through. Procedural
// row-hash flowing UVs with scrolling, emission gain and border cleanup.
// AUDIO_REACTIVE branch not compiled (deterministic non-audio GetTime().y
// scroll); FRAG_MOBILESELECT / SELECTION_ON omitted. _Scroll1/_Scroll2 are
// declared but unused by the shader body.

struct VOut {
    @builtin(position) pos: vec4f,
    @location(0) color: vec4f,
    @location(1) texcoord: vec2f,
    @location(2) world_pos: vec4f,
    @location(3) id: f32,
};

fn streamers_rand_1_05(uv: vec2f) -> f32 {
    let noise = fracf(
        sin(dot(uv, vec2f(12.9898, 78.233) * 2.0)) * 43758.5453);
    // Scalar promoted to both float2 lanes, then (x+y)*0.5.
    return abs(noise + noise) * 0.5;
}

@vertex
fn vs_main(in: VIn, @builtin(vertex_index) vid: u32) -> VOut {
    var o: VOut;
    let vert_color = tb_vert_to_srgb(in.color);

    o.world_pos = frame.model * vec4f(in.pos, 1.0);
    let wp = model_point(in.pos);
    o.pos = frame.view_proj * vec4f(wp, 1.0);
    o.texcoord = transform_uv(in.uv0.xy, material.p__MainTex);
    o.color = vert_color;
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

    // Create parametric flowing UVs.
    var uvs = in.texcoord;
    let row_id = floor(uvs.y * 5.0);
    let row_rand = streamers_rand_1_05(vec2f(row_id, row_id));
    uvs.x = uvs.x + row_rand * 200.0;

    let now = get_time_override();
    let sins = sin(
        uvs.x * vec2f(10.0, 23.0) + now.z * vec2f(5.0, 3.0));
    uvs.y = 5.0 * uvs.y + dot(vec2f(0.05, -0.05), sins);

    // Scrolling UVs (non-audio branch).
    uvs.x = uvs.x * (0.5 + row_rand * 0.3);
    uvs.x = uvs.x - now.y * (
        1.0 + hlsl_fmod(row_id * 1.61803398875, 1.0) - 0.5);

    var tex = textureSample(t_MainTex, s_linear, uvs);
    // Boost hot spot in texture.
    tex = tex + pow(tex, vec4f(2.0)) * 55.0;

    // Clean up border pixels filtering artifacts.
    let edge_v = hlsl_fmod(uvs.y, 1.0);
    tex = tex * edge_v;
    tex = tex * edge_v;
    tex = tex * (1.0 - edge_v);
    tex = tex * (1.0 - edge_v);

    var color = in.color * tex * exp(material.p__EmissionGain.x * 5.0);
    var out = encode_hdr(color.rgb * color.a);
    out = srgb_to_native(out);
    out = out * material.p__Dissolve.x;
    // AlphaTest Greater .01
    if (out.a <= 0.01) {
        discard;
    }
    return out;
}
