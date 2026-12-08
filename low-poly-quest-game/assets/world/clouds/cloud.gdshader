shader_type spatial;
// Low-poly cumulus look from Lucas's sky reference: bright white tops,
// grey-blue shaded undersides, and billow detail from cloud_detail.png
// (cut from the reference photo). Unshaded on purpose, so the clouds keep
// the same look as they roll past the sun, and cast no shadows.
//
// Slightly see-through: drawn blended at `opacity` (set per ring from
// CloudRing's Opacity setting). CloudRing draws cloud_depth.gdshader
// first, so only the front surface of each cloud shows and the puffs
// inside a cloud don't show through each other.
render_mode unshaded, cull_back, blend_mix, depth_draw_never;

// 1 = solid, lower = more see-through.
instance uniform float opacity : hint_range(0.0, 1.0) = 0.8;
// Time-of-day colour, set by DayNightCycle (white = plain daylight).
instance uniform vec3 tint = vec3(1.0, 1.0, 1.0);

uniform vec3 top_color : source_color = vec3(1.0, 1.0, 1.0);
uniform vec3 mid_color : source_color = vec3(0.93, 0.95, 0.98);
uniform vec3 under_color : source_color = vec3(0.47, 0.54, 0.65);
// Fake sun in the cloud's own space (+Y = away from the road), so every
// cloud is lit the same way wherever it is on the ring.
uniform vec3 sun_dir = vec3(0.35, 1.0, 0.45);
uniform float facet_contrast : hint_range(0.0, 1.0) = 0.25;
uniform sampler2D detail_tex : source_color, filter_linear_mipmap, repeat_enable;
uniform float detail_scale = 0.05;
uniform float detail_strength : hint_range(0.0, 1.0) = 0.45;

varying vec3 local_pos;
varying vec3 local_normal;
varying float height01;

void vertex() {
	local_pos = VERTEX;
	local_normal = NORMAL;
	// The generator stores 0 at the flat base and 1 at the top in UV.y.
	height01 = UV.y;
}

void fragment() {
	vec3 n = normalize(local_normal);
	// Undersides go grey-blue, tops stay white.
	float h = smoothstep(0.0, 0.75, height01);
	vec3 col = mix(under_color, mid_color, h);
	col = mix(col, top_color, smoothstep(0.45, 1.0, height01) * 0.8);
	// Facet lighting keeps the low-poly shapes readable.
	float lit = clamp(dot(n, normalize(sun_dir)) * 0.5 + 0.5, 0.0, 1.0);
	col *= mix(1.0 - facet_contrast, 1.0 + facet_contrast * 0.25, lit);
	// Triplanar billow detail in the cloud's own space.
	vec3 w = pow(abs(n), vec3(4.0));
	w /= (w.x + w.y + w.z);
	vec3 p = local_pos * detail_scale;
	float d = texture(detail_tex, p.yz).r * w.x
		+ texture(detail_tex, p.xz).r * w.y
		+ texture(detail_tex, p.xy).r * w.z;
	col *= mix(1.0, 0.6 + d * 0.9, detail_strength);
	ALBEDO = clamp(col, 0.0, 1.0) * tint;
	ALPHA = opacity;
}
