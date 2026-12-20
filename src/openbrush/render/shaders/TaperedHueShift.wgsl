// Port of Assets/Resources/X/Brushes/TaperedHueShift/TaperedHueShift.shader
// (Desktop/main branch: AlphaTest cutout, Cull Off, Lighting Off, fog omitted,
// SHADER_SCRIPTING_ON clip/dissolve, ColorSpace.cginc hue06_to_base_rgb.)
//
// The shader reads TEXCOORD0 directly without TRANSFORM_TEX, so _MainTex is
// sampled with raw UV0. In the HLSL source `shift += i.color`,
// `hue06_to_base_rgb(i.color * shift)` and the `float huevignette = ...`
// initializer truncate vector expressions to their red component; that
// behaviour is kept, so the vignette mix uses the U coordinate only.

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

    var c = textureSample(t_MainTex, s_linear, in.uv) * in.color;

    // Hijack colorspace to make a hue shift.
    let shift = 5.0 + in.color.x;
    let hue06 = in.color.x * shift;
    let hueshift = hue06_to_base_rgb(hue06);
    let color_shift = vec4f(hueshift, 1.0);

    // Discard transparent pixels.
    if (c.a < material.p__Cutoff.x) {
        discard;
    }
    c.a = 1.0;

    let huevignette = saturate(pow(abs(in.uv.x - 0.5) * 2.0, 2.0));
    return mix(c, color_shift, huevignette);
}
