// Generic fallback shader used when a descriptor's Unity shader has not been
// ported yet. Samples _MainTex (or the white 1x1 fallback), multiplies _Color
// and vertex color, applies cutoff/clip/dissolve, and outputs a simple
// half-Lambert-modulated surface so every geometry brush renders visibly.

struct VOut {
    @builtin(position) pos: vec4f,
    @location(0) uv: vec2f,
    @location(1) color: vec4f,
    @location(2) id: f32,
    @location(3) world_normal: vec3f,
};

@vertex
fn vs_main(in: VIn, @builtin(vertex_index) vid: u32) -> VOut {
    var o: VOut;
    let wp = model_point(in.pos);
    o.pos = frame.view_proj * vec4f(wp, 1.0);
    o.uv = in.uv0.xy;
    o.color = in.color;
    o.id = f32(vid);
    let n = model_normal(in.normal);
    // Geometry brushes that do not store normals have zero normals; keep a
    // neutral normal so fallback unlit-looking brushes stay bright.
    let nl = length(in.normal);
    o.world_normal = select(vec3f(0.0, 0.0, 1.0), n, nl > 1e-5);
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

    let tex = sample_main(in.uv);
    // Some unported brush shaders intentionally keep their material _Color
    // black and drive color from vertex color / _TintColor / emission. For the
    // generic fallback, treat a black _Color as "unset" so those strokes stay
    // visible instead of rendering solid black.
    var tint = material.p__Color;
    if (dot(tint.rgb, tint.rgb) < 1e-6) {
        let t = material.p__TintColor;
        if (dot(t.rgb, t.rgb) > 1e-6) {
            tint = vec4f(t.rgb, tint.a);
        } else {
            tint = vec4f(1.0, 1.0, 1.0, tint.a);
        }
    }
    if (tint.a <= 1e-4) {
        tint = vec4f(tint.rgb, 1.0);
    }
    // Alpha drives the Unity-style cutoff; RGB stays decoupled from alpha so
    // textures/materials whose product with the stroke color is black still
    // remain visible in the generic fallback.
    let alpha = tex.a * tint.a * in.color.a;
    if (alpha < material.p__Cutoff.x) {
        discard;
    }
    var rgb = tex.rgb * tint.rgb * in.color.rgb;
    if (dot(rgb, rgb) < 1e-6) {
        if (dot(tint.rgb, tint.rgb) > 1e-6) {
            rgb = tint.rgb;
        } else {
            rgb = in.color.rgb;
        }
    }
    let tex_lum = max(max(tex.r, tex.g), tex.b);
    let brightness = 0.35 + 0.65 * tex_lum;
    let shade = 0.45 + 0.55 * half_lambert_term(in.world_normal);
    rgb = rgb * brightness * shade * material.p__Opacity.x;
    return vec4f(rgb, alpha);
}
