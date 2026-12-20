// Port of Assets/Resources/Brushes/Basic/Toon/Toon.shader
// (Desktop/main branch: two passes in Unity — Cull Back color pass using
// vertInflate(v, 0) and Cull Front black outline pass using vertInflate(v, 1).
// Non-audio branch: bulge = 0. SHADER_SCRIPTING_ON clip/dissolve, fog omitted.)
//
// Both passes are exposed for the multi-pass renderer (see SHADER_PASSES):
//   Pass 1 (cull="back"):  vs_main    / fs_main    (colour pass, inflate=0)
//   Pass 2 (cull="front"): vs_outline / fs_outline (black outline, inflate=1)

struct VOut {
    @builtin(position) pos: vec4f,
    @location(0) uv: vec2f,
    @location(1) color: vec4f,
    @location(2) id: f32,
};

fn toon_compute_pos(
    local_pos: vec3f,
    normal: vec3f,
    radius: f32,
    inflate_in: f32,
) -> vec4f {
    let outline_enabled = inflate_in;
    let inflate = inflate_in * radius * 0.4;
    let bulge = 0.0;

    let base_clip = frame.view_proj * frame.model
        * vec4f(local_pos + normal * bulge, 1.0);
    let outline_clip = frame.view_proj * frame.model
        * vec4f(local_pos + normal * inflate, 1.0);

    let base_ndc = base_clip.xyz / base_clip.w;
    let outline_ndc = outline_clip.xyz / outline_clip.w;
    let disp = outline_ndc - base_ndc;

    let mag_len = length(disp.xy);
    var scaled = vec3f(disp.xy, disp.z);
    if (mag_len > 1e-8) {
        let mag = min(material.p__OutlineMax.x, mag_len) / mag_len;
        scaled = vec3f(disp.xy * mag, disp.z);
    }

    var pos = base_clip;
    pos = vec4f(
        pos.xyz + scaled * pos.w * outline_enabled,
        pos.w,
    );
    pos.z = pos.z - disp.z * pos.w * outline_enabled;
    return pos;
}

@vertex
fn vs_main(in: VIn, @builtin(vertex_index) vid: u32) -> VOut {
    var o: VOut;
    let color_native = tb_vert_to_native(in.color);
    let world_normal = model_normal(in.normal);
    let radius = in.uv0.z;
    o.pos = toon_compute_pos(in.pos, in.normal, radius, 0.0);
    o.uv = transform_uv(in.uv0.xy, material.p__MainTex);
    o.color = vec4f(
        max(color_native.rgb + vec3f(world_normal.y * 0.2), vec3f(0.0)),
        1.0,
    );
    o.id = f32(vid);
    return o;
}

@vertex
fn vs_outline(in: VIn, @builtin(vertex_index) vid: u32) -> VOut {
    var o: VOut;
    let radius = in.uv0.z;
    o.pos = toon_compute_pos(in.pos, in.normal, radius, 1.0);
    o.uv = transform_uv(in.uv0.xy, material.p__MainTex);
    o.color = vec4f(0.0, 0.0, 0.0, 1.0);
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
    return in.color;
}

@fragment
fn fs_outline(in: VOut) -> @location(0) vec4f {
    if (clip_by_vertex_index(in.id)) {
        discard;
    }
    if (dissolve_dither(in.pos.xy)) {
        discard;
    }
    return vec4f(0.0, 0.0, 0.0, 1.0);
}
