// Port of Assets/Resources/Brushes/Shared/Shaders/Special/IntersectionDownsample.shader
// Fixed 4x4 "first valid" downsample pass. Source does not declare
// _ClipStart, _ClipEnd, or _Dissolve, so clip/dissolve are omitted.

struct VOut {
    @builtin(position) pos: vec4f,
    @location(0) uv: vec2f,
};

@vertex
fn vs_main(in: VIn) -> VOut {
    var o: VOut;
    o.pos = frame.view_proj * frame.model * vec4f(in.pos, 1.0);
    o.uv = in.uv0.xy;
    return o;
}

@fragment
fn fs_main(in: VOut) -> @location(0) vec4f {
    let tex_dims = vec2f(textureDimensions(t_MainTex));
    let duv = vec2f(1.0) / max(tex_dims, vec2f(1.0));
    let inv_res = vec2f(1.0) / max(frame.resolution, vec2f(1.0));
    let uv = in.uv - inv_res * 0.5 + duv * 0.5;

    for (var i: i32 = 0; i < 4; i = i + 1) {
        for (var j: i32 = 0; j < 4; j = j + 1) {
            let sample_uv = uv + duv * vec2f(f32(i), f32(j));
            let c = textureSampleLevel(t_MainTex, s_linear, sample_uv, 0.0);
            if (any(c != vec4f(0.0))) {
                return c;
            }
        }
    }
    return vec4f(0.0);
}
