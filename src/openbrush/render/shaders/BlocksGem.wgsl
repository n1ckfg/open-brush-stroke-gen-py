// Port of Assets/Resources/Brushes/Blocks/BlocksGem/BlocksGem.shader
// Desktop/main branch: surface surf StandardSpecular vertex:vert
// fullforwardshadows nofog, Blend One SrcAlpha (host descriptor m_BlendMode=2
// selects additive One One; RGB is added unattenuated by SrcAlpha's One source
// factor, so no alpha premultiply is needed), Cull Back, NOTOOLKIT.
// ODS_RENDER/ODS_RENDER_CM and SELECTION_ON/HIGHLIGHT_ON not ported. The
// inline GPU-Voronoi fBm (K=1/7, Ko=3/7, OCTAVES=1) is ported faithfully.
// No SHADER_SCRIPTING_ON clip/dissolve properties exist in this shader.

fn bg_permutation(x: vec3f) -> vec3f {
    // mod((34 * x + 1) * x, 289)
    let t = (34.0 * x + vec3f(1.0)) * x;
    return t - vec3f(289.0) * floor(t / vec3f(289.0));
}

fn bg_inoise(P: vec3f, jitter: f32) -> vec2f {
    let K: f32 = 0.142857142857; // 1/7
    let Ko: f32 = 0.428571428571; // 3/7

    let Pi = floor(P) - vec3f(289.0) * floor(floor(P) / vec3f(289.0));
    let Pf = fracf_vec3(P);
    let oi = vec3f(-1.0, 0.0, 1.0);
    let offs = vec3f(-0.5, 0.5, 1.5);
    let px = bg_permutation(Pi.x + oi);
    let py = bg_permutation(Pi.y + oi);

    var F = vec2f(1e6, 1e6);

    for (var i: i32 = 0; i < 3; i = i + 1) {
        for (var j: i32 = 0; j < 3; j = j + 1) {
            // p = Permutation(px[i] + py[j] + Pi.z + oi)
            var p = bg_permutation(
                vec3f(px[i] + py[j] + Pi.z) + oi);
            let ox = fracf_vec3(p * K) - vec3f(Ko);
            let oy = bg_mod_vec3_scalar(floor(p * K), 7.0) * K - vec3f(Ko);
            p = bg_permutation(p);
            let oz = fracf_vec3(p * K) - vec3f(Ko);

            let dx = vec3f(Pf.x - offs[i]) + jitter * ox;
            let dy = vec3f(Pf.y - offs[j]) + jitter * oy;
            let dz = vec3f(Pf.z) - offs + jitter * oz;
            let d = dx * dx + dy * dy + dz * dz;

            let darr = array<f32, 3>(d.x, d.y, d.z);
            for (var n: i32 = 0; n < 3; n = n + 1) {
                let dn = darr[n];
                if (dn < F.x) {
                    F.y = F.x;
                    F.x = dn;
                } else if (dn < F.y) {
                    F.y = dn;
                }
            }
        }
    }
    return F;
}

fn fracf_vec3(v: vec3f) -> vec3f {
    return v - floor(v);
}

fn bg_mod_vec3_scalar(x: vec3f, y: f32) -> vec3f {
    return x - y * floor(x / y);
}

fn fbm_f0(p: vec3f) -> vec2f {
    let freq = material.p__Frequency.x;
    let amp = 0.5;
    return bg_inoise(p * freq, material.p__Jitter.x) * amp;
}

struct VOut {
    @builtin(position) pos: vec4f,
    @location(0) local_pos: vec3f,
    @location(1) world_pos: vec3f,
    @location(2) world_normal: vec3f,
    @location(3) tbn0: vec3f,
    @location(4) tbn1: vec3f,
    @location(5) tbn2: vec3f,
};

@vertex
fn vs_main(in: VIn, @builtin(vertex_index) vid: u32) -> VOut {
    var o: VOut;
    // PrepForOds no-op; o.localPos = v.vertex.xyz in mesh-local space.
    o.local_pos = in.pos;
    let wp = model_point(in.pos);
    o.pos = frame.view_proj * vec4f(wp, 1.0);
    o.world_pos = wp;
    o.world_normal = model_normal(in.normal);
    let tbn = tangent_basis_ws(wp, in.normal, in.tangent);
    o.tbn0 = tbn[0];
    o.tbn1 = tbn[1];
    o.tbn2 = tbn[2];
    return o;
}

@fragment
fn fs_main(in: VOut) -> @location(0) vec4f {
    let k_perturb_intensity = 10.0;
    let F = fbm_f0(in.local_pos);
    let gem = F.y - F.x;

    // o.Normal = float3(0,0,1) + 10 * float3(ddy(gem), ddx(gem), 0)
    let tnormal = vec3f(0.0, 0.0, 1.0)
        + k_perturb_intensity * vec3f(dpdy(gem), dpdx(gem), 0.0);

    let tbn = mat3x3f(in.tbn0, in.tbn1, in.tbn2);
    let world_normal = apply_normal_map(tbn, normalize(tnormal));

    // WorldReflectionVector(IN, o.Normal) = reflect(-viewDir, worldNormal).
    let view_dir = normalize(camera_pos_ws() - in.world_pos);
    let refl_ws = reflect(-view_dir, world_normal);
    let refl = clamp(refl_ws + vec3f(gem), vec3f(-1.0), vec3f(1.0));
    let color_ramp = vec3f(1.0, 0.3, 0.0) * sin(refl.x * 30.0)
        + vec3f(0.0, 1.0, 0.5) * cos(refl.y * 37.77)
        + vec3f(0.0, 0.0, 1.0) * sin(refl.z * 43.33);

    // mask = saturate((1 - gem) + .25) is computed but unused in the source.

    let albedo = vec3f(0.0);
    let specular = material.p__Color.rgb + color_ramp * 0.1;
    let smoothness = material.p__Shininess.x;

    // Faithful quirk: IN.viewDir is world-space while o.Normal is the raw
    // tangent-space vector (not normalized).
    let rim_dot = saturate(dot(view_dir, tnormal));
    let emission_scalar = pow(1.0 - rim_dot, material.p__RimPower.x)
        * material.p__RimIntensity.x;
    let emission = vec3f(emission_scalar);

    let lit = standard_specular_light(
        albedo,
        world_normal,
        in.world_pos,
        specular,
        smoothness,
    );
    return vec4f(lit + emission, 1.0);
}
