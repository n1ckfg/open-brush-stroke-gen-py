// Open Brush Python port — shared WGSL base (authoritative contract).
//
// The host prepends this file verbatim to every shader body in this directory.
// Later phases add ~60 shader bodies against the names, bindings and structs
// defined here; do not reorder fields or change bindings casually.
//
// ---------------------------------------------------------------------------
// Uniform layouts (stdlib-like uniform alignment; explicit offsets documented)
// ---------------------------------------------------------------------------
// Bind group 0 — Frame uniform (208 bytes, 16-byte aligned):
//   offset   0: view_proj  mat4x4f (64 bytes, column-major)
//   offset  64: model      mat4x4f (64 bytes, column-major; canvas xf_CS)
//   offset 128: inv_model  mat4x4f (64 bytes, column-major; inverse xf_CS)
//   offset 192: resolution vec2f   (8 bytes; target width/height in pixels)
//   offset 200: time       f32     (4 bytes; seconds, _Time.y)
//   offset 204: pad        f32     (4 bytes)
//
// Bind group 1 — Material uniform (848 bytes = 53 * vec4f):
//   Every property declared by any Unity shader Properties block in the repo
//   appears as vec4f `p_<PropertyName>`. Host packing:
//     Float/Int/Range -> (v, 0, 0, 0)
//     Color/Vector    -> (x, y, z, w)
//     2D texture ST   -> (scale.x, scale.y, offset.x, offset.y)
//     missing         -> Unity shader default (or 0)
//
// Bind group 2 — Fixed texture slate (shared filtering sampler):
//   binding 0: _MainTex             texture_2d<f32>
//   binding 1: _BumpMap             texture_2d<f32>
//   binding 2: _Noise               texture_2d<f32>
//   binding 3: _SecondaryTex        texture_2d<f32>
//   binding 4: _AlphaMask           texture_2d<f32>
//   binding 5: _SpecTex             texture_2d<f32>
//   binding 6: _DisplaceTex         texture_2d<f32>
//   binding 7: shared linear sampler
//   binding 8: _GlobalNoiseTexture  texture_2d<f32> (1x1 white fallback)
//
// Texture UV convention: PNGs are flipped vertically when uploaded into wgpu so
// that v=0 addresses the bottom row of the source PNG, matching Unity's
// bottom-left UV origin. Shader UV transforms therefore match Unity directly.
//
// Lighting rig (desktop single directional light + SH ambient stand-in):
//   LIGHT_DIR_WS  = normalize(vec3(0.4, 0.6, -0.7))  (direction *to* light)
//   LIGHT_COLOR_WS = (1, 1, 1)
//   AMBIENT_COLOR = (0.22, 0.22, 0.24) modulated by a hemisphere term.
//   Camera position/view basis are recovered analytically from frame.view_proj
//   (see camera_pos_ws / camera_basis_ws), so Frame stays at the fixed layout.
//
// Color space: desktop/main-branch NOTOOLKIT behavior (sRGB native target):
//   TbVertToNative == identity, SrgbToNative == identity, NativeToSrgb ==
//   identity. The linear-space helpers exist for later shaders that need them.
//
// ---------------------------------------------------------------------------
// Vertex input (host builds one interleaved f32 vertex buffer per stroke,
// 26 floats / 104 bytes per vertex; absent channels are zero-filled):
//   @location(0) pos     vec3f  offset  0
//   @location(1) normal  vec3f  offset 12
//   @location(2) tangent vec4f  offset 24
//   @location(3) color   vec4f  offset 40  (Color32 / 255, 0..1)
//   @location(4) uv0     vec4f  offset 56
//   @location(5) uv1     vec4f  offset 72
//   @location(6) uv2     vec4f  offset 88
// `@builtin(vertex_index)` is available to every vs_main (clip start/end,
// particle corner logic, barycentric wireframe edges).
// ---------------------------------------------------------------------------

struct Frame {
    view_proj: mat4x4f,
    model: mat4x4f,
    inv_model: mat4x4f,
    resolution: vec2f,
    time: f32,
    pad: f32,
};

@group(0) @binding(0) var<uniform> frame: Frame;

struct Material {
    p__AlphaMask: vec4f,
    p__BaseGain: vec4f,
    p__Bulge: vec4f,
    p__BumpMap: vec4f,
    p__ClipEnd: vec4f,
    p__ClipStart: vec4f,
    p__Color: vec4f,
    p__ColorX: vec4f,
    p__ColorY: vec4f,
    p__ColorZ: vec4f,
    p__Cutoff: vec4f,
    p__DisplaceTex: vec4f,
    p__DisplacementAmount: vec4f,
    p__DisplacementExponent: vec4f,
    p__DisplacementIntensity: vec4f,
    p__Dissolve: vec4f,
    p__EmissionGain: vec4f,
    p__EmissionScroll1: vec4f,
    p__EmissionScroll2: vec4f,
    p__FalloffPower: vec4f,
    p__FlameFadeMax: vec4f,
    p__FlameFadeMin: vec4f,
    p__Frequency: vec4f,
    p__Jitter: vec4f,
    p__MainTex: vec4f,
    p__Noise: vec4f,
    p__NumSides: vec4f,
    p__Opacity: vec4f,
    p__OutlineMax: vec4f,
    p__RimIntensity: vec4f,
    p__RimPower: vec4f,
    p__Scroll1: vec4f,
    p__Scroll2: vec4f,
    p__ScrollDistance: vec4f,
    p__ScrollJitterFrequency: vec4f,
    p__ScrollJitterIntensity: vec4f,
    p__ScrollRate: vec4f,
    p__SecondaryTex: vec4f,
    p__Shininess: vec4f,
    p__SparkleRate: vec4f,
    p__SpecColor: vec4f,
    p__SpecTex: vec4f,
    p__Speed: vec4f,
    p__SpreadRate: vec4f,
    p__SqueezeAmount: vec4f,
    p__StretchDistortionExponent: vec4f,
    p__TimeBlend: vec4f,
    p__TimeOverrideValue: vec4f,
    p__TimeSpeed: vec4f,
    p__TintColor: vec4f,
    p__VertOrder: vec4f,
    p__WaveformFreq: vec4f,
    p__WaveformIntensity: vec4f,
};

@group(1) @binding(0) var<uniform> material: Material;

@group(2) @binding(0) var t_MainTex: texture_2d<f32>;
@group(2) @binding(1) var t_BumpMap: texture_2d<f32>;
@group(2) @binding(2) var t_Noise: texture_2d<f32>;
@group(2) @binding(3) var t_SecondaryTex: texture_2d<f32>;
@group(2) @binding(4) var t_AlphaMask: texture_2d<f32>;
@group(2) @binding(5) var t_SpecTex: texture_2d<f32>;
@group(2) @binding(6) var t_DisplaceTex: texture_2d<f32>;
@group(2) @binding(7) var s_linear: sampler;
@group(2) @binding(8) var t_GlobalNoiseTexture: texture_2d<f32>;

struct VIn {
    @location(0) pos: vec3f,
    @location(1) normal: vec3f,
    @location(2) tangent: vec4f,
    @location(3) color: vec4f,
    @location(4) uv0: vec4f,
    @location(5) uv1: vec4f,
    @location(6) uv2: vec4f,
};

// ---------------------------------------------------------------------------
// Basic math helpers
// ---------------------------------------------------------------------------
const PI: f32 = 3.141592653589793;
const TWO_PI: f32 = 6.283185307179586;
const GENIUS_PARTICLE_PREVIEW_LIFETIME: f32 = 0.2;

fn saturate(x: f32) -> f32 {
    return clamp(x, 0.0, 1.0);
}

fn saturate_v3(v: vec3f) -> vec3f {
    return clamp(v, vec3f(0.0), vec3f(1.0));
}

fn saturate_v4(v: vec4f) -> vec4f {
    return clamp(v, vec4f(0.0), vec4f(1.0));
}

fn fmodf(x: f32, y: f32) -> f32 {
    return x - y * floor(x / y);
}

// HLSL fmod() truncates toward zero (C-like remainder), unlike fmodf above.
fn hlsl_fmod(x: f32, y: f32) -> f32 {
    return x - y * trunc(x / y);
}

fn fracf(x: f32) -> f32 {
    return x - floor(x);
}

// ---------------------------------------------------------------------------
// Color space (ColorSpace.cginc / Brush.cginc)
// ---------------------------------------------------------------------------
fn srgb_to_linear(color: vec4f) -> vec4f {
    let s = color.rgb;
    let rgb = s * (s * (s * 0.305306011 + 0.682171111) + 0.012522878);
    return vec4f(rgb, color.a);
}

fn srgb_to_linear_large(color: vec4f) -> vec4f {
    let linear_color = srgb_to_linear(color);
    return vec4f(
        select(linear_color.r, color.r, color.r >= 1.0),
        select(linear_color.g, color.g, color.g >= 1.0),
        select(linear_color.b, color.b, color.b >= 1.0),
        color.a,
    );
}

fn linear_to_srgb(color: vec4f) -> vec4f {
    let linear_color = color.rgb;
    let s1 = sqrt(linear_color);
    let s2 = sqrt(s1);
    let s3 = sqrt(s2);
    let rgb = 0.662002687 * s1 + 0.684122060 * s2 - 0.323583601 * s3
        - 0.0225411470 * linear_color;
    return vec4f(rgb, color.a);
}

fn tb_vert_to_srgb(color: vec4f) -> vec4f {
    return color;
}

fn tb_vert_to_linear(color: vec4f) -> vec4f {
    return srgb_to_linear(color);
}

fn srgb_to_native(color: vec4f) -> vec4f {
    return color;
}

fn native_to_srgb(color: vec4f) -> vec4f {
    return color;
}

fn tb_vert_to_native(color: vec4f) -> vec4f {
    return tb_vert_to_srgb(color);
}

// ---------------------------------------------------------------------------
// Brush.cginc
// ---------------------------------------------------------------------------
fn bloom_color(color: vec4f, gain: f32) -> vec4f {
    let cmin = length(color.rgb) * 0.05;
    var c = vec4f(
        max(color.rgb, vec3f(cmin, cmin, cmin)),
        color.a,
    );
    // HLSL pow(color, 2.2) applies to all four channels.
    c = vec4f(
        pow(max(c.rgb, vec3f(0.0)), vec3f(2.2)),
        pow(max(c.a, 0.0), 2.2),
    );
    let scale = 2.0 * exp(gain * 10.0);
    return vec4f(c.rgb * scale, c.a);
}

// Hdr.cginc base (no HDR_EMULATED / HDR_SIMPLE): pass through with alpha 1.
fn encode_hdr(color: vec3f) -> vec4f {
    return vec4f(color, 1.0);
}

fn decode_hdr(color: vec4f) -> vec4f {
    return clamp(color, vec4f(0.0), vec4f(30001.0, 30001.0, 30001.0, 1.0));
}

// TimeOverride.cginc: GetTime() pulls xf_CS? _Time lives in Frame.time;
// frame.pad carries nothing. Shader scripting time override is packed from
// _TimeOverrideValue / _TimeBlend / _TimeSpeed by later shaders via helper.
fn get_time_override() -> vec4f {
    let t = vec4f(frame.time, frame.time, frame.time, frame.time);
    let blended = mix(t * vec4f(material.p__TimeSpeed.x), material.p__TimeOverrideValue,
                      vec4f(material.p__TimeBlend.x));
    return blended;
}

const DITHER_8X8: array<f32, 64> = array<f32, 64>(
     0.0, 32.0,  8.0, 40.0,  2.0, 34.0, 10.0, 42.0,
    48.0, 16.0, 56.0, 24.0, 50.0, 18.0, 58.0, 26.0,
    12.0, 44.0,  4.0, 36.0, 14.0, 46.0,  6.0, 38.0,
    60.0, 28.0, 52.0, 20.0, 62.0, 30.0, 54.0, 22.0,
     3.0, 35.0, 11.0, 43.0,  1.0, 33.0,  9.0, 41.0,
    51.0, 19.0, 59.0, 27.0, 49.0, 17.0, 57.0, 25.0,
    15.0, 47.0,  7.0, 39.0, 13.0, 45.0,  5.0, 37.0,
    63.0, 31.0, 55.0, 23.0, 61.0, 29.0, 53.0, 21.0,
);

fn dither8x8(position: vec2f) -> f32 {
    let dp = position - floor(position / 8.0) * 8.0;
    let x = clamp(i32(dp.x), 0, 7);
    let y = clamp(i32(dp.y), 0, 7);
    return DITHER_8X8[u32(y * 8 + x)] / 64.0;
}

// ColorSpace.cginc helpers (kept for later shader bodies).
fn hue06_to_base_rgb(hue06: f32) -> vec3f {
    let r = -1.0 + abs(hue06 - 3.0);
    let g = 2.0 - abs(hue06 - 2.0);
    let b = 2.0 - abs(hue06 - 4.0);
    return saturate_v3(vec3f(r, g, b));
}

fn hue33_to_base_rgb(hue33: f32) -> vec3f {
    let r = -abs(hue33) + 2.0;
    let g = abs(hue33 + 1.0) - 1.0;
    let b = abs(hue33 - 1.0) - 1.0;
    return saturate_v3(vec3f(r, g, b));
}

fn sl_to_rgb(base_rgb: vec3f, saturation: f32, lightness: f32) -> vec3f {
    let max_chroma = 1.0 - abs(2.0 * lightness - 1.0);
    let chroma = max_chroma * saturation;
    return (base_rgb - vec3f(0.5)) * chroma + vec3f(lightness);
}

fn sv_to_rgb(base_rgb: vec3f, saturation: f32, value: f32) -> vec3f {
    return ((base_rgb - vec3f(1.0)) * saturation + vec3f(1.0)) * value;
}

fn cl_to_rgb(base_rgb: vec3f, chroma: f32, lightness: f32) -> vec4f {
    let max_chroma = 1.0 - abs(2.0 * lightness - 1.0);
    let rgb = (base_rgb - vec3f(0.5)) * chroma + vec3f(lightness);
    return select(vec4f(rgb, 1.0), vec4f(0.0), chroma > max_chroma);
}

const MAX_LUMA: vec3f = vec3f(0.299, 0.587, 0.114);

fn cy_to_rgb(base_rgb: vec3f, chroma_in: f32, luma: f32) -> vec3f {
    let rgb_luma = dot(base_rgb, MAX_LUMA);
    var chroma = chroma_in;
    if (luma < rgb_luma) {
        chroma *= luma / rgb_luma;
    } else if (luma < 1.0) {
        chroma *= (1.0 - luma) / (1.0 - rgb_luma);
    }
    return (base_rgb - vec3f(rgb_luma)) * chroma + vec3f(luma);
}

fn hsv_to_rgb(hsv: vec3f) -> vec3f {
    let hue = hsv.x * 6.0;
    var fsr = vec3f(0.0);
    if (hue < 1.0) {
        fsr = vec3f(hsv.y, hue * hsv.y, 0.0);
    } else if (hue < 2.0) {
        fsr = vec3f((2.0 - hue) * hsv.y, hsv.y, 0.0);
    } else if (hue < 3.0) {
        fsr = vec3f(0.0, hsv.y, (hue - 2.0) * hsv.y);
    } else if (hue < 4.0) {
        fsr = vec3f(0.0, (4.0 - hue) * hsv.y, hsv.y);
    } else if (hue < 5.0) {
        fsr = vec3f((hue - 4.0) * hsv.y, 0.0, hsv.y);
    } else {
        fsr = vec3f(hsv.y, 0.0, (6.0 - hue) * hsv.y);
    }
    let m = hsv.z - hsv.y * hsv.z;
    return fsr + vec3f(m);
}

fn rgb_to_hsv(rgb: vec3f) -> vec3f {
    let epsilon = 1e-10;
    let min_rgb = min(min(rgb.x, rgb.y), rgb.z);
    let max_rgb = max(max(rgb.x, rgb.y), rgb.z);
    let chroma = max_rgb - min_rgb;
    var hue: f32;
    if (max_rgb == rgb.x) {
        hue = (rgb.y - rgb.z) / (chroma + epsilon);
        if (hue < 0.0) {
            hue += 6.0;
        }
    } else if (max_rgb == rgb.y) {
        hue = (rgb.z - rgb.x) / chroma + 2.0;
    } else {
        hue = (rgb.x - rgb.y) / chroma + 4.0;
    }
    let value = max_rgb;
    return vec3f(hue / 6.0, chroma / (value + epsilon), value);
}

fn xy_to_polar(xy: vec2f) -> vec2f {
    let centered = xy * 2.0 - vec2f(1.0);
    let radius = length(centered);
    let angle = atan2(centered.y, centered.x) * (0.5 / PI);
    return vec2f(radius, angle);
}

// Math.cginc helpers.
fn remap(x1: f32, x2: f32, y1: f32, y2: f32, x: f32) -> f32 {
    let t = (x - x1) / (x2 - x1);
    return mix(y1, y2, t);
}

fn clamped_remap(x1: f32, x2: f32, y1: f32, y2: f32, x: f32) -> f32 {
    let t = clamp(x1, x2, x);
    return remap(x1, x2, y1, y2, t);
}

// ---------------------------------------------------------------------------
// Texture sampling helpers (ST from material p_<Name>)
// ---------------------------------------------------------------------------
fn transform_uv(uv: vec2f, st: vec4f) -> vec2f {
    return uv * st.xy + st.zw;
}

fn sample_main(uv: vec2f) -> vec4f {
    return textureSample(t_MainTex, s_linear, transform_uv(uv, material.p__MainTex));
}

fn sample_bump(uv: vec2f) -> vec4f {
    return textureSample(t_BumpMap, s_linear, transform_uv(uv, material.p__BumpMap));
}

fn sample_noise(uv: vec2f) -> vec4f {
    return textureSample(t_Noise, s_linear, transform_uv(uv, material.p__Noise));
}

fn sample_secondary(uv: vec2f) -> vec4f {
    return textureSample(t_SecondaryTex, s_linear,
                          transform_uv(uv, material.p__SecondaryTex));
}

fn sample_alpha_mask(uv: vec2f) -> vec4f {
    return textureSample(t_AlphaMask, s_linear,
                          transform_uv(uv, material.p__AlphaMask));
}

fn sample_spec_tex(uv: vec2f) -> vec4f {
    return textureSample(t_SpecTex, s_linear, transform_uv(uv, material.p__SpecTex));
}

fn sample_displace(uv: vec2f) -> vec4f {
    return textureSample(t_DisplaceTex, s_linear,
                          transform_uv(uv, material.p__DisplaceTex));
}

fn sample_global_noise(uv: vec2f) -> vec4f {
    return textureSample(t_GlobalNoiseTexture, s_linear, uv);
}

// Unity UnpackNormal equivalent (tangent-space normal map decode).
fn unpack_normal(tex: vec4f) -> vec3f {
    let n = tex.xyz * 2.0 - vec3f(1.0);
    let len = length(n);
    if (len > 1e-5) {
        return n / len;
    }
    return vec3f(0.0, 0.0, 1.0);
}

// Unity TRANSFORM_TEX / texture scale-offset without extra helper names.
fn transformed_uv(uv: vec2f, st: vec4f) -> vec2f {
    return uv * st.xy + st.zw;
}

// ---------------------------------------------------------------------------
// Clip start/end (vertex index) and dissolve dither shared logic
// ---------------------------------------------------------------------------
fn clip_by_vertex_index(id: f32) -> bool {
    if (material.p__ClipEnd.x > 0.0) {
        if (!(id > material.p__ClipStart.x && id < material.p__ClipEnd.x)) {
            return true;
        }
    }
    return false;
}

fn dissolve_dither(frag_px: vec2f) -> bool {
    if (material.p__Dissolve.x < 1.0) {
        // Convert WGSL top-left origin to Unity bottom-left screen origin.
        let unity_px = vec2f(frag_px.x, max(frame.resolution.y - frag_px.y, 0.0));
        if (dither8x8(unity_px) >= material.p__Dissolve.x) {
            return true;
        }
    }
    return false;
}

// ---------------------------------------------------------------------------
// Transform helpers (Frame.model is canvas xf_CS, column-major)
// ---------------------------------------------------------------------------
fn model_point(p: vec3f) -> vec3f {
    return (frame.model * vec4f(p, 1.0)).xyz;
}

fn model_normal(n: vec3f) -> vec3f {
    let m3 = mat3x3f(frame.model[0].xyz, frame.model[1].xyz, frame.model[2].xyz);
    let w = m3 * n;
    let l = length(w);
    return select(vec3f(0.0, 0.0, 1.0), w / l, l > 1e-6);
}

// ---------------------------------------------------------------------------
// Camera reconstruction from frame.view_proj (fixed Frame layout)
// ---------------------------------------------------------------------------
fn frame_row(m: mat4x4f, r: i32) -> vec4f {
    return vec4f(m[0][r], m[1][r], m[2][r], m[3][r]);
}

// Returns mat3x3f with columns (camera_right_ws, camera_up_ws, camera_forward_ws).
fn camera_basis_ws() -> mat3x3f {
    let r0 = frame_row(frame.view_proj, 0);
    let r1 = frame_row(frame.view_proj, 1);
    let r3 = frame_row(frame.view_proj, 3);
    let rt = normalize(vec3f(r0.x, r0.y, r0.z));
    let up = normalize(vec3f(r1.x, r1.y, r1.z));
    let fwd = normalize(vec3f(r3.x, r3.y, r3.z));
    return mat3x3f(rt, up, fwd);
}

fn camera_pos_ws() -> vec3f {
    let r0 = frame_row(frame.view_proj, 0);
    let r1 = frame_row(frame.view_proj, 1);
    let r3 = frame_row(frame.view_proj, 3);
    let p0 = vec3f(r0.x, r0.y, r0.z);
    let p1 = vec3f(r1.x, r1.y, r1.z);
    let p3 = vec3f(r3.x, r3.y, r3.z);
    let l0 = length(p0);
    let l1 = length(p1);
    let l3 = length(p3);
    let rt = select(vec3f(1.0, 0.0, 0.0), p0 / max(l0, 1e-9), l0 > 1e-9);
    let up = select(vec3f(0.0, 1.0, 0.0), p1 / max(l1, 1e-9), l1 > 1e-9);
    let fwd = select(vec3f(0.0, 0.0, -1.0), p3 / max(l3, 1e-9), l3 > 1e-9);
    let st = -r0.w / max(l0, 1e-9);
    let ut = -r1.w / max(l1, 1e-9);
    let ft = -r3.w;
    return rt * st + up * ut + fwd * ft;
}

// ---------------------------------------------------------------------------
// Lighting rig (Unity desktop Standard/Lambert surface shader equivalent)
// ---------------------------------------------------------------------------
// Light direction points *toward* the light (Unity _WorldSpaceLightPos0).
const LIGHT_DIR_WS: vec3f = vec3f(0.398014, 0.597021, -0.696530);
const LIGHT_COLOR_WS: vec3f = vec3f(1.0, 1.0, 1.0);
const AMBIENT_COLOR: vec3f = vec3f(0.22, 0.22, 0.24);

fn ambient_sh(normal: vec3f) -> vec3f {
    // Stand-in for Unity's SH9 ambient: hemisphere weighted constant.
    return AMBIENT_COLOR * (0.65 + 0.35 * normal.y);
}

// Unity Lambert surface model: ndotl = saturate(dot(N, L)); lighting =
// ndotl * light + SH(normal). (Half-Lambert wraps the same term.)
fn lambert_light(albedo: vec3f, normal: vec3f) -> vec3f {
    let n = normalize(normal);
    let ndotl = saturate(dot(n, LIGHT_DIR_WS));
    let lighting = ndotl * LIGHT_COLOR_WS + ambient_sh(n);
    return albedo * lighting;
}

fn half_lambert_term(n: vec3f) -> f32 {
    return saturate(dot(normalize(n), LIGHT_DIR_WS) * 0.5 + 0.5);
}

// Unity StandardSpecular-equivalent lighting: Lambert diffuse + normalized
// Blinn-Phong specular lobe driven by _SpecColor and _Shininess (smoothness).
fn standard_specular_light(
    albedo: vec3f,
    normal: vec3f,
    world_pos: vec3f,
    spec_color: vec3f,
    shininess: f32,
) -> vec3f {
    let n = normalize(normal);
    let v = normalize(camera_pos_ws() - world_pos);
    let l = LIGHT_DIR_WS;
    let ndotl = saturate(dot(n, l));
    let diffuse = albedo * (ndotl * LIGHT_COLOR_WS + ambient_sh(n));

    let smoothness = clamp(shininess, 0.0, 1.0);
    let power = clamp(2.0 + smoothness * 126.0, 1.0, 128.0);
    let h = normalize(l + v);
    let ndoth = saturate(dot(n, h));
    let ndotv = saturate(dot(n, v));
    let spec_norm = (power + 8.0) / 8.0;
    let spec_strength = pow(ndoth, power) * spec_norm * ndotl;
    let fresnel = 0.04 + 0.96 * pow(1.0 - saturate(dot(h, v)), 5.0);
    let spec = spec_color * LIGHT_COLOR_WS * spec_strength * fresnel;
    return diffuse + spec + spec_color * ambient_sh(n) * 0.02 * ndotv;
}

// ---------------------------------------------------------------------------
// Tangent-space basis for normal mapping
// ---------------------------------------------------------------------------
// Returns mat3x3f with columns (tangent_ws, bitangent_ws, normal_ws).
fn tangent_basis_ws(world_pos: vec3f, normal_os: vec3f, tangent_os: vec4f) -> mat3x3f {
    let m3 = mat3x3f(frame.model[0].xyz, frame.model[1].xyz, frame.model[2].xyz);
    var n = m3 * normal_os;
    let nl = length(n);
    n = select(vec3f(0.0, 0.0, 1.0), n / nl, nl > 1e-6);
    let t_in = vec3f(tangent_os.x, tangent_os.y, tangent_os.z);
    var t = m3 * t_in;
    // Gram-Schmidt orthogonalize; fall back to an arbitrary stable tangent.
    t = t - n * dot(n, t);
    let tl = length(t);
    if (tl < 1e-6) {
        let axis = select(vec3f(1.0, 0.0, 0.0), vec3f(0.0, 1.0, 0.0), abs(n.y) > 0.9);
        t = cross(axis, n);
        let tl2 = length(t);
        t = select(vec3f(1.0, 0.0, 0.0), t / tl2, tl2 > 1e-6);
    } else {
        t = t / tl;
    }
    let sign_w = select(1.0, -1.0, tangent_os.w < 0.0);
    let b = normalize(cross(n, t)) * sign_w;
    return mat3x3f(t, b, n);
}

fn apply_normal_map(tbn: mat3x3f, tnormal: vec3f) -> vec3f {
    let w = tbn[0] * tnormal.x + tbn[1] * tnormal.y + tbn[2] * tnormal.z;
    let l = length(w);
    return select(vec3f(0.0, 0.0, 1.0), w / l, l > 1e-6);
}


// Noise.cginc random(st): deterministic 2D hash used by tile/grid shaders.
fn noise_random(st: vec2f) -> f32 {
    return fracf(sin(dot(st, vec2f(12.9898, 78.233))) * 43758.5453123);
}

// Noise.cginc random2(st): two independent hashes from the x and y lanes.
fn noise_random2(st: vec2f) -> vec2f {
    return vec2f(
        noise_random(vec2f(st.x, st.x)),
        noise_random(vec2f(st.y, st.y)),
    );
}

// HLSL smoothstep(edge0, edge1, x) including reversed edges (used for
// antialias feathering where edge0 > edge1).
fn hlsl_smoothstep(edge0: f32, edge1: f32, x: f32) -> f32 {
    let denom = edge1 - edge0;
    if (abs(denom) < 1e-12) {
        return select(0.0, 1.0, x >= edge0);
    }
    let t = clamp((x - edge0) / denom, 0.0, 1.0);
    return t * t * (3.0 - 2.0 * t);
}

// Simplex noise / curl helpers from Assets/ThirdParty/Shaders/Noise.cginc.
// Only the 2D simplex snoise and snoise3D wrapper (three 2D calls) are
// needed by the shaders in this repo (curlX/curlY/curlZ).
fn noise_mod289_v2(x: vec2f) -> vec2f {
    return x - floor(x * (1.0 / 289.0)) * 289.0;
}

fn noise_mod289_v3(x: vec3f) -> vec3f {
    return x - floor(x * (1.0 / 289.0)) * 289.0;
}

fn noise_permute_v3(x: vec3f) -> vec3f {
    return noise_mod289_v3(((x * 34.0) + vec3f(1.0)) * x);
}

fn snoise2d(v: vec2f) -> f32 {
    let C = vec4f(
        0.211324865405187,
        0.366025403784439,
        -0.577350269189626,
        0.024390243902439,
    );
    // First corner
    let i = floor(v + vec2f(dot(v, vec2f(C.y, C.y))));
    let x0 = v - i + vec2f(dot(i, vec2f(C.x, C.x)));

    // Other corners
    let i1 = select(vec2f(0.0, 1.0), vec2f(1.0, 0.0), x0.x > x0.y);
    var x12 = vec4f(x0.x, x0.y, x0.x, x0.y)
        + vec4f(C.x, C.x, C.z, C.z);
    x12 = vec4f(x12.x - i1.x, x12.y - i1.y, x12.z, x12.w);

    // Permutations
    let im = noise_mod289_v2(i);
    let p = noise_permute_v3(
        noise_permute_v3(vec3f(im.y) + vec3f(0.0, i1.y, 1.0))
        + vec3f(im.x) + vec3f(0.0, i1.x, 1.0));

    let m_raw = vec3f(
        0.5 - dot(x0, x0),
        0.5 - dot(x12.xy, x12.xy),
        0.5 - dot(x12.zw, x12.zw),
    );
    var m = max(m_raw, vec3f(0.0));
    m = m * m;
    m = m * m;

    let x = 2.0 * vec3f(
        fracf(p.x * C.w), fracf(p.y * C.w), fracf(p.z * C.w)) - vec3f(1.0);
    let h = abs(x) - vec3f(0.5);
    let ox = floor(x + vec3f(0.5));
    let a0 = x - ox;

    m = m * (vec3f(1.79284291400159) - vec3f(0.85373472095314)
        * (a0 * a0 + h * h));

    // Compute final noise value at P
    let gx = a0.x * x0.x + h.x * x0.y;
    let gy = a0.y * x12.x + h.y * x12.y;
    let gz = a0.z * x12.z + h.z * x12.w;
    return 130.0 * dot(m, vec3f(gx, gy, gz));
}

fn snoise3d(v: vec3f) -> vec3f {
    return vec3f(
        snoise2d(vec2f(v.x, v.y)),
        snoise2d(vec2f(v.y, v.z)),
        snoise2d(vec2f(v.z, v.x)),
    );
}

// Noise.cginc true 3D simplex snoise(float3) (distinct from snoise3D wrapper
// above, which returns three 2D snoise lanes). Used by Space's fbm(float3).
fn noise_mod289_v4(x: vec4f) -> vec4f {
    return x - floor(x * (1.0 / 289.0)) * 289.0;
}

fn noise_permute_v4(x: vec4f) -> vec4f {
    return noise_mod289_v4(((x * 34.0) + vec4f(1.0)) * x);
}

fn noise_snoise3f(v: vec3f) -> f32 {
    let C = vec2f(1.0 / 6.0, 1.0 / 3.0);
    let D = vec4f(0.0, 0.5, 1.0, 2.0);

    // First corner
    let i0 = floor(v + vec3f(dot(v, vec3f(C.y))));
    let x0 = v - i0 + vec3f(dot(i0, vec3f(C.x)));

    // Other corners: g = step(x0.yzx, x0.xyz), l = 1 - g.
    let g = vec3f(
        select(0.0, 1.0, x0.x >= x0.y),
        select(0.0, 1.0, x0.y >= x0.z),
        select(0.0, 1.0, x0.z >= x0.x),
    );
    let l = vec3f(1.0) - g;
    let l_zxy = vec3f(l.z, l.x, l.y);
    let i1 = min(g, l_zxy);
    let i2 = max(g, l_zxy);

    let x1 = x0 - i1 + vec3f(C.x);
    let x2 = x0 - i2 + vec3f(C.y);
    let x3 = x0 - vec3f(D.y);

    // Permutations
    let im = noise_mod289_v3(i0);
    var p = noise_permute_v4(
        vec4f(im.z) + vec4f(0.0, i1.z, i2.z, 1.0));
    p = noise_permute_v4(
        p + vec4f(im.y) + vec4f(0.0, i1.y, i2.y, 1.0));
    p = noise_permute_v4(
        p + vec4f(im.x) + vec4f(0.0, i1.x, i2.x, 1.0));

    let n_ = 0.142857142857; // 1.0/7.0
    let ns = n_ * vec3f(D.w, D.y, D.z) - vec3f(D.x, D.z, D.x);

    let j = p - vec4f(49.0) * floor(p * vec4f(ns.z * ns.z));
    let x_ = floor(j * vec4f(ns.z));
    let y_ = floor(j - vec4f(7.0) * x_);

    let x = x_ * vec4f(ns.x) + vec4f(ns.y);
    let y = y_ * vec4f(ns.x) + vec4f(ns.y);
    let h = vec4f(1.0) - abs(x) - abs(y);

    let b0 = vec4f(x.x, x.y, y.x, y.y);
    let b1 = vec4f(x.z, x.w, y.z, y.w);

    let s0 = floor(b0) * vec4f(2.0) + vec4f(1.0);
    let s1 = floor(b1) * vec4f(2.0) + vec4f(1.0);
    let sh = -step(h, vec4f(0.0));

    let a0 = vec4f(b0.x, b0.z, b0.y, b0.w)
        + vec4f(s0.x, s0.z, s0.y, s0.w) * vec4f(sh.x, sh.x, sh.y, sh.y);
    let a1 = vec4f(b1.x, b1.z, b1.y, b1.w)
        + vec4f(s1.x, s1.z, s1.y, s1.w) * vec4f(sh.z, sh.z, sh.w, sh.w);

    let p0 = vec3f(a0.x, a0.y, h.x);
    let p1 = vec3f(a0.z, a0.w, h.y);
    let p2 = vec3f(a1.x, a1.y, h.z);
    let p3 = vec3f(a1.z, a1.w, h.w);

    // Normalise gradients (lenient taylorInvSqrt approximation).
    let norm = vec4f(1.79284291400159)
        - vec4f(0.85373472095314)
        * vec4f(dot(p0, p0), dot(p1, p1), dot(p2, p2), dot(p3, p3));
    let q0 = p0 * norm.x;
    let q1 = p1 * norm.y;
    let q2 = p2 * norm.z;
    let q3 = p3 * norm.w;

    let m = max(
        vec4f(0.5) - vec4f(
            dot(x0, x0), dot(x1, x1), dot(x2, x2), dot(x3, x3)),
        vec4f(0.0),
    );
    let m2 = m * m;
    return 42.0 * dot(
        m2 * m2,
        vec4f(dot(q0, x0), dot(q1, x1), dot(q2, x2), dot(q3, x3)),
    );
}

fn snoise3f(v: vec3f) -> f32 {
    return noise_snoise3f(v);
}

// Noise.cginc fractional brownian motion overloads (6 octaves, amp *0.516).
fn fbm1(st_in: f32) -> f32 {
    var st = st_in;
    var value = 0.0;
    var amplitude = 0.5;
    for (var i: i32 = 0; i < 6; i = i + 1) {
        value += amplitude * snoise2d(vec2f(st, 0.0));
        st *= 2.0;
        amplitude *= 0.516;
    }
    return value;
}

fn fbm2(st_in: vec2f) -> f32 {
    var st = st_in;
    var value = 0.0;
    var amplitude = 0.5;
    for (var i: i32 = 0; i < 6; i = i + 1) {
        value += amplitude * snoise2d(st);
        st *= 2.0;
        amplitude *= 0.516;
    }
    return value;
}

fn fbm3(st_in: vec3f) -> f32 {
    var st = st_in;
    var value = 0.0;
    var amplitude = 0.5;
    for (var i: i32 = 0; i < 6; i = i + 1) {
        value += amplitude * snoise3f(st);
        st *= 2.0;
        amplitude *= 0.516;
    }
    return value;
}

fn curl_x(v: vec3f, d: f32) -> f32 {
    let t1 = snoise3d(v + vec3f(0.0, d, 0.0)).z
        - snoise3d(v - vec3f(0.0, d, 0.0)).z;
    let t2 = snoise3d(v + vec3f(0.0, 0.0, d)).y
        - snoise3d(v - vec3f(0.0, 0.0, d)).y;
    return (t1 - t2) / 2.0 / d;
}

fn curl_y(v: vec3f, d: f32) -> f32 {
    let t1 = snoise3d(v + vec3f(0.0, 0.0, d)).x
        - snoise3d(v - vec3f(0.0, 0.0, d)).x;
    let t2 = snoise3d(v + vec3f(d, 0.0, 0.0)).z
        - snoise3d(v - vec3f(d, 0.0, 0.0)).z;
    return (t1 - t2) / 2.0 / d;
}

fn curl_z(v: vec3f, d: f32) -> f32 {
    let t1 = snoise3d(v + vec3f(d, 0.0, 0.0)).y
        - snoise3d(v - vec3f(d, 0.0, 0.0)).y;
    let t2 = snoise3d(v + vec3f(0.0, d, 0.0)).x
        - snoise3d(v - vec3f(0.0, d, 0.0)).x;
    return (t1 - t2) / 2.0 / d;
}

// ---------------------------------------------------------------------------
// Particles.cginc port (camera billboard, spread animation, preview shrink,
// rotation); available to GeniusParticlesBrush shaders in Phase 3.
// ---------------------------------------------------------------------------
const RECIP_SQRT_2: f32 = 0.70710678;

fn rotated_quad_corner(
    up: vec3f,
    rt: vec3f,
    center: vec3f,
    half_size: f32,
    corner: i32,
    rotation: f32,
) -> vec3f {
    let c = corner & 3;
    let x = select(-1.0, 1.0, c == 1 || c == 3);
    let y = select(-1.0, 1.0, c == 2 || c == 3);
    let pos = half_size * vec2f(x, y);
    let cr = cos(rotation);
    let sr = sin(rotation);
    let rotated = vec2f(cr * pos.x - sr * pos.y, sr * pos.x + cr * pos.y);
    return rt * rotated.x + up * rotated.y + center;
}

// Corner in object (canvas) space for a camera-facing particle.
fn orient_particle(
    center_os: vec3f,
    half_size_os: f32,
    corner: i32,
    rotation: f32,
) -> vec3f {
    let basis = camera_basis_ws();
    let cam_up_ws = basis[1];
    let cam_pos_ws = camera_pos_ws();
    let up_ish = (frame.inv_model * vec4f(cam_up_ws, 0.0)).xyz;
    let cam_os = (frame.inv_model * vec4f(cam_pos_ws, 1.0)).xyz;
    let fwd = center_os - cam_os;
    let rt = normalize(cross(up_ish, fwd));
    let up = normalize(cross(fwd, rt));
    return rotated_quad_corner(up, rt, center_os, half_size_os, corner, rotation);
}

// Corner in world space (center given in world space).
fn orient_particle_ws(
    center_ws: vec3f,
    half_size_os: f32,
    corner: i32,
    rotation: f32,
) -> vec3f {
    let basis = camera_basis_ws();
    let cam_up_ws = basis[1];
    let cam_pos_ws = camera_pos_ws();
    let fwd = center_ws - cam_pos_ws;
    let rt = normalize(cross(cam_up_ws, fwd));
    let up = normalize(cross(fwd, rt));
    let obj_scale = length(frame.model[0].xyz);
    let half_size_ws = half_size_os * obj_scale;
    return rotated_quad_corner(up, rt, center_ws, half_size_ws, corner, rotation);
}

// Sign bit of time flags preview mode (negative birth time): returns size
// adjustment for the preview shrink animation.
fn particle_size_adjust(birth_time: f32) -> f32 {
    if (birth_time < 0.0) {
        let t = -birth_time;
        let life01 = clamp(
            (frame.time - t) / GENIUS_PARTICLE_PREVIEW_LIFETIME, 0.0, 1.0);
        return 1.0 - life01 * life01;
    }
    return 1.0;
}

fn get_particle_half_size(corner: vec3f, center: vec3f, birth_time: f32) -> f32 {
    let adjust = particle_size_adjust(birth_time);
    return length(corner - center) * RECIP_SQRT_2 * adjust;
}

fn spread_progress(birth_time: f32, spread_rate: f32) -> f32 {
    let age = max(0.0, abs(frame.time) - abs(birth_time));
    return 1.0 - exp(-spread_rate * age);
}

fn spread_particle(center: vec3f, origin: vec3f, progress: f32) -> vec3f {
    return mix(origin, center, progress);
}
