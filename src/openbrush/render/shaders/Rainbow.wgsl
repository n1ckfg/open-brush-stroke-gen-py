// Port of Assets/Resources/Brushes/Basic/Rainbow/Rainbow.shader
// Desktop/main branch (LOD 201 PC BlendOp Add,Min / Blend One One; mobile
// LOD 150 Max-blend variant not ported), NOTOOLKIT, non-audio, base Hdr.cginc
// encode pass-through (HDR_EMULATED/HDR_SIMPLE not ported), ODS/SELECTION_ON
// not ported. AUDIO_REACTIVE is not compiled: the non-audio GetRainbowColor
// branch uses GetTime().z via the TimeOverride helper. Vertex transforms
// uv0 through _MainTex_ST though the fragment never samples _MainTex (the
// rainbow is fully procedural). SHADER_SCRIPTING_ON clip/dissolve is ported.

struct VOut {
    @builtin(position) pos: vec4f,
    @location(0) color: vec4f,
    @location(1) uv: vec2f,
    @location(2) id: f32,
};

@vertex
fn vs_main(in: VIn, @builtin(vertex_index) vid: u32) -> VOut {
    var o: VOut;
    // PrepForOds is a no-op; v.color = TbVertToSrgb(v.color) (identity).
    let vert_color = tb_vert_to_srgb(in.color);
    o.pos = frame.view_proj * frame.model * vec4f(in.pos, 1.0);
    o.uv = transform_uv(in.uv0.xy, material.p__MainTex);
    o.color = vert_color;
    o.id = f32(vid);
    return o;
}

fn get_rainbow_color(texcoord_in: vec2f, time_z: f32) -> vec4f {
    let texcoord = clamp(texcoord_in, vec2f(0.0), vec2f(1.0));
    let uvs = texcoord;
    var row_id = floor(uvs.y * 5.0);
    let uvs_y = uvs.y * 5.0;
    let row_y = hlsl_fmod(uvs_y, 1.0);

    let time = fracf(time_z * 0.2) * 5.0;
    let row_offset = floor(time);
    row_id = row_id + row_offset;
    row_id = floor(hlsl_fmod(row_id, 5.0) + 0.1);

    var rgb = vec3f(0.0);
    if (row_id == 0.0) {
        rgb = vec3f(1.0, 0.0, 0.0);
    } else if (row_id == 1.0) {
        rgb = vec3f(0.7, 0.3, 0.0);
    } else if (row_id == 2.0) {
        rgb = vec3f(0.0, 1.0, 0.0);
    } else if (row_id == 3.0) {
        rgb = vec3f(0.0, 0.2, 1.0);
    } else if (row_id == 4.0) {
        rgb = vec3f(0.4, 0.0, 1.2);
    }

    // Make rainbow lines pulse.
    let pulse = pow((sin(row_id * 1.0 + time_z) + 1.0) / 2.0, 5.0);
    rgb = rgb * pulse;
    // Make rainbow lines thin.
    let thin = saturate(pow(row_y * (1.0 - row_y) * 5.0, 50.0));
    rgb = rgb * thin;
    return vec4f(rgb, 1.0);
}

@fragment
fn fs_main(in: VOut) -> @location(0) vec4f {
    if (clip_by_vertex_index(in.id)) {
        discard;
    }
    if (dissolve_dither(in.pos.xy)) {
        discard;
    }

    // i.color.a = 1 (ignore incoming vertex alpha).
    let color_in = vec4f(in.color.rgb, 1.0);
    let time_z = get_time_override().z;

    // Non-audio branch:
    //   float4 tex = GetRainbowColor(i.texcoord.xy);
    //   tex = i.color * tex * exp(_EmissionGain * 3.0);
    //   encodeHdr(tex.rgb * tex.a) -- note the alpha of the scaled vec4 also
    //   carries the emission gain in Unity, matching the source math.
    let tex = get_rainbow_color(in.uv, time_z);
    let gain = exp(material.p__EmissionGain.x * 3.0);
    let scaled = color_in * tex * gain;
    var color = encode_hdr(scaled.rgb * scaled.a);
    color = srgb_to_native(color);
    return color * material.p__Dissolve.x;
}
