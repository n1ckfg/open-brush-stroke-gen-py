// Port of Assets/Resources/X/Brushes/Fairy/Fairy.shader
// Desktop/main pass: additive Blend One One, Cull Off, Lighting Off,
// NOTOOLKIT color space, SHADER_SCRIPTING_ON clip/dissolve, TimeOverride
// GetTime().z fade timeline, Noise.cginc random()/random2() tile grid with two
// scaling passes, radial dot falloff with randomized power and fade-in/out,
// bloomColor emission * _Dissolve.
// AUDIO_REACTIVE/HDR_EMULATED/HDR_SIMPLE/ODS variants are not ported.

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
    o.uv = transform_uv(in.uv0.xy, material.p__MainTex);
    o.color = tb_vert_to_srgb(in.color);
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

    let scale1 = 3.0;
    let scale2 = 3.0;

    var st = in.uv;

    // Fix aspect ratio.
    st.x = st.x * 5.0;

    // Divide the space into tiles.
    var scaler = floor(st);
    scaler = vec2f(noise_random(scaler));
    scaler = scaler * scale1;
    scaler = max(scaler, vec2f(1.0));
    scaler = floor(scaler);
    st = st * scaler;

    // And again.
    scaler = floor(st);
    scaler = vec2f(noise_random(scaler + vec2f(234.4)));
    scaler = scaler * scale2;
    scaler = max(scaler, vec2f(1.0));
    scaler = floor(scaler);
    st = st * scaler;

    // Row, col (only used as random seed).
    let rc = floor(st);

    // Get the tile uv.
    st = vec2f(fracf(st.x), fracf(st.y)) - vec2f(0.5);
    st = st * 2.0;

    // Scale it a bit.
    let rscale = mix(0.2, 1.0, noise_random(rc));
    st = st / rscale;

    // Move it a little bit.
    let offset = noise_random2(rc + vec2f(5.0)) * 0.1;
    st = st + offset;

    let r = length(st);
    var lum = 1.0 - r;

    // Make sure the dot fully fades before the square edge.
    lum = lum - max(offset.x, offset.y);
    lum = saturate(lum);

    // Vary the radial brightness falloff.
    var powpow = noise_random(rc);
    powpow = powpow * 2.0 - 1.0;
    powpow = max(0.3, powpow);
    if (powpow < 0.0) {
        powpow = 1.0 / abs(powpow);
    }
    lum = lum * 2.0;
    lum = pow(lum, powpow);

    // Fade the dots in and out with variety.
    let fadespeed = mix(0.25, 1.25, noise_random(rc));
    let fadephase = noise_random(rc) * 2.0 * 3.14;
    let time = sin(get_time_override().z * fadespeed + fadephase) / 2.0 + 0.5;
    lum = lum * mix(0.0, 1.0, time);

    let bloom = bloom_color(in.color, lum * material.p__EmissionGain.x);
    let rgb = lum * bloom.rgb;
    return vec4f(rgb, 1.0) * material.p__Dissolve.x;
}
