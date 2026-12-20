// Port of Assets/Resources/Brushes/Basic/CelVinyl/CelVinyl.shader
// Desktop/main pass: unlit Cull Off, AlphaTest cutout, NOTOOLKIT color space
// (TbVertToNative is identity), SHADER_SCRIPTING_ON vertex-index clip and
// dissolve dither. The source samples tex2D(_MainTex, i.texcoord) with the raw
// UV0 (no TRANSFORM_TEX) and declares _Color in Properties without using it in
// the shader body. ODS, mobile selection and Unity fog macros are not ported.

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
    o.uv = in.uv0.xy;
    o.color = tb_vert_to_native(in.color);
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

    var tex = textureSample(t_MainTex, s_linear, in.uv) * in.color;

    // Discard transparent pixels.
    if (tex.a < material.p__Cutoff.x) {
        discard;
    }
    tex.a = 1.0;
    return tex;
}
