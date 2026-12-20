// Port of Assets/Resources/X/Brushes/Slice/Slice.shader
// Desktop/main branch, NOTOOLKIT, SHADER_SCRIPTING_ON clip/dissolve block
// ported (the source includes ColorSpace.cginc for hue06_to_base_rgb and
// cy_to_rgb; _MainTex/_EmissionGain are declared but never used by frag).
// The vertex stage passes uv0.xyz through untransformed as the procedural
// (chroma, luma, hue) triplet. Unity category is Blend SrcAlpha
// OneMinusSrcAlpha / AlphaTest Greater .01; the descriptor m_BlendMode=2
// selects host additive (One One), so the fragment premultiplies RGB by the
// alpha factor (_Opacity) to preserve the SrcAlpha contribution (identical on
// the black smoke background at the source's default _Opacity=1).
// Geometry class SliceBrush is unimplemented in this port; smoke render uses
// the required Ink-circle mesh fallback with this material.

struct VOut {
    @builtin(position) pos: vec4f,
    @location(0) texcoord: vec3f,
    @location(1) id: f32,
};

@vertex
fn vs_main(in: VIn, @builtin(vertex_index) vid: u32) -> VOut {
    var o: VOut;
    o.pos = frame.view_proj * frame.model * vec4f(in.pos, 1.0);
    // o.texcoord = v.texcoord (float3; no TRANSFORM_TEX).
    o.texcoord = in.uv0.xyz;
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

    let hue = hlsl_fmod(in.texcoord.z * 5.0, 6.0);
    let base_rgb = hue06_to_base_rgb(hue);
    let rgb = cy_to_rgb(base_rgb, in.texcoord.x, in.texcoord.y);
    let alpha = saturate(material.p__Opacity.x);
    // AlphaTest Greater .01
    if (alpha <= 0.01) {
        discard;
    }
    // saturate(tex) on RGB; premultiply by alpha for the host additive blend.
    let rgb_sat = saturate_v3(rgb);
    return vec4f(rgb_sat * alpha, alpha);
}
