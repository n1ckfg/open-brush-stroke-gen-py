// Port of Assets/Resources/X/Brushes/Digital/Digital.shader
// Desktop/main pass: additive Blend One One, Cull Off, Lighting Off,
// NOTOOLKIT color space, SHADER_SCRIPTING_ON clip/dissolve (from Brush.cginc),
// Noise.cginc random() neighbour-connection grid, screen-space fwidth
// antialiasing and bloomColor emission * _Opacity.
// AUDIO_REACTIVE/HDR_EMULATED/HDR_SIMPLE/ODS/selection variants are not ported.
// The HLSL smoothstep calls have reversed top/right edges, so hlsl_smoothstep
// preserves their swapped-edge behaviour. Derivatives are evaluated before
// the non-uniform discard block to satisfy WGSL uniform-control-flow rules.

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
    let st = in.uv;
    let st_per_px = fwidth(st);

    if (clip_by_vertex_index(in.id)) {
        discard;
    }
    if (dissolve_dither(in.pos.xy)) {
        discard;
    }

    let BRUSHES_DIGITAL_ROWS: f32 = 5.0;
    let stroke_width: f32 = 0.1;
    let antialias_feather_px: f32 = 4.0;

    // Row/column grid coordinates (rc.x is columns, rc.y is rows).
    let rc = floor(st);

    // Tile coordinates mapped to [-1, 1] (computed in source, lum uses r).
    var tile_st = vec2f(fracf(st.x), fracf(st.y)) - vec2f(0.5);
    tile_st = tile_st * 2.0;

    var lum: f32 = 0.0;
    let aa_feather = st_per_px * antialias_feather_px;

    // For each neighbouring tile...
    for (var ii: i32 = -1; ii <= 1; ii = ii + 1) {
        if (rc.x + f32(ii) < 0.0) {
            continue;
        }
        for (var jj: i32 = -1; jj <= 1; jj = jj + 1) {
            if (abs(ii) == abs(jj)) {
                continue;
            }
            if (rc.y + f32(jj) < 0.0) {
                continue;
            }
            if (rc.y + f32(jj) >= BRUSHES_DIGITAL_ROWS) {
                continue;
            }

            // Me and my neighbour decide if we should connect our tiles.
            let ij_f = vec2f(f32(ii), f32(jj));
            let nbr = rc + ij_f;
            if (noise_random(rc) + noise_random(nbr) < 1.0) {
                continue;
            }

            // Rectangle of width stroke_width through the tile centre toward
            // the neighbour.
            let ij_perp = vec2f(-f32(jj), f32(ii));
            let bound1 = stroke_width * -ij_perp + stroke_width * -ij_f;
            let bound2 = ij_f + stroke_width * ij_perp;
            let min_bound = min(bound1, bound2);
            let max_bound = max(bound1, bound2);

            let current_lum =
                hlsl_smoothstep(min_bound.x - aa_feather.x, min_bound.x, st.x) *
                hlsl_smoothstep(max_bound.x + aa_feather.x, max_bound.x, st.x) *
                hlsl_smoothstep(min_bound.y - aa_feather.y, min_bound.y, st.y) *
                hlsl_smoothstep(max_bound.y + aa_feather.y, max_bound.y, st.y);
            lum = max(lum, current_lum);
        }
    }

    // color.a = 1; color.rgb = lum * bloomColor(i.color, lum * _EmissionGain)
    let bloom = bloom_color(in.color, lum * material.p__EmissionGain.x);
    let rgb = lum * bloom.rgb;
    return vec4f(rgb, 1.0) * material.p__Opacity.x;
}
