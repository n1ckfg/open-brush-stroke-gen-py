// Port of Assets/Resources/Brushes/Basic/Electricity/Electricity.shader
// Desktop/non-D3D11 main branch (SHARP_AND_BLOOMY == 0, widthScale=1.6, soft
// procedural lerp(2,1,edginess), vertex color unbloomed; Blend One One /
// BlendOp Add,Min -> additive_min, AlphaTest Greater .01, Cull Off,
// NOTOOLKIT TbVertToSrgb/SrgbToNative identity, SHADER_SCRIPTING_ON
// clip/dissolve, Hdr encodeHdr pass-through).
// All three Unity SubShader passes are exposed in SHADER_PASSES:
//   Pass 1: vs_main  (mod = 1.0)
//   Pass 2: vs_pass2 (mod = 1.333)
//   Pass 3: vs_pass3 (mod = 1.77)

struct VOut {
    @builtin(position) pos: vec4f,
    @location(0) color: vec4f,
    @location(1) texcoord: vec2f,
    @location(2) id: f32,
};

fn electricity_displacement(
    pos: vec3f,
    mod_: f32,
    now: vec4f,
) -> vec3f {
    let time0 = now.w;
    let d0 = 30.0;
    let freq0 = 0.1 + mod_;
    let p0 = pos * freq0 + vec3f(time0);
    let disp = vec3f(
        curl_x(p0, d0), curl_y(p0, d0), curl_z(p0, d0));

    let time1 = now.w * 1.777;
    let d1 = 100.0;
    let freq1 = 0.2 + mod_;
    let p1 = pos * freq1 + vec3f(time1);
    let disp2 = vec3f(
        curl_x(p1, d1), curl_y(p1, d1), curl_z(p1, d1));
    return disp * 3.0 + disp2 * 7.0;
}

fn electricity_vert(in: VIn, vid: u32, mod_: f32) -> VOut {
    var o: VOut;
    let now = get_time_override();

    let envelope = sin(in.uv0.x * 3.14159);
    let envelope_pow = 1.0 - pow(1.0 - envelope, 10.0);

    let offset = in.uv1.xyz;
    let widthiness = max(length(offset) / 0.02, 1e-6);
    let midpoint = in.pos - offset;
    var disp = electricity_displacement(midpoint / widthiness, mod_, now);
    disp = disp * widthiness;

    // Non-D3D11 branch: widthScale = 1.6, o.color = v.color.
    let width_scale = 1.6;
    var vertex = midpoint + offset * envelope_pow * width_scale;
    vertex = vertex + disp * material.p__DisplacementIntensity.x * envelope_pow;

    let wp = model_point(vertex);
    o.pos = frame.view_proj * vec4f(wp, 1.0);
    o.color = tb_vert_to_srgb(in.color);
    o.texcoord = in.uv0.xy;
    o.id = f32(vid);
    return o;
}

@vertex
fn vs_main(in: VIn, @builtin(vertex_index) vid: u32) -> VOut {
    return electricity_vert(in, vid, 1.0);
}

@vertex
fn vs_pass2(in: VIn, @builtin(vertex_index) vid: u32) -> VOut {
    return electricity_vert(in, vid, 1.333);
}

@vertex
fn vs_pass3(in: VIn, @builtin(vertex_index) vid: u32) -> VOut {
    return electricity_vert(in, vid, 1.77);
}

@fragment
fn fs_main(in: VOut) -> @location(0) vec4f {
    if (clip_by_vertex_index(in.id)) {
        discard;
    }
    if (dissolve_dither(in.pos.xy)) {
        discard;
    }

    // Soft interior procedural line (SHARP_AND_BLOOMY == 0).
    let edginess = abs(in.texcoord.y - 0.5) * 2.0;
    let procedural = mix(2.0, 1.0, edginess);

    // Ignore incoming i.color.a.
    let unencoded = in.color.rgb * (procedural * procedural);
    var color = encode_hdr(unencoded);
    color = srgb_to_native(color * material.p__Dissolve.x);
    // AlphaTest Greater .01
    if (color.a <= 0.01) {
        discard;
    }
    return color;
}
