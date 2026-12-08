// Flat-coloured horizon silhouettes (see scripts/horizon_landscape.gd).
// Vertex colour = face colour (sRGB), vertex alpha = how much haze_color
// to mix in. tint multiplies everything, for a day/night cycle.
shader_type spatial;
render_mode unshaded, cull_disabled, shadows_disabled, fog_disabled;

uniform vec4 tint : source_color = vec4(1.0);
uniform vec4 haze_color : source_color = vec4(0.66, 0.67, 0.69, 1.0);

vec3 srgb_to_linear(vec3 c) {
	return mix(c / 12.92, pow((c + 0.055) / 1.055, vec3(2.4)), step(vec3(0.04045), c));
}

void fragment() {
	vec3 face = srgb_to_linear(COLOR.rgb);
	ALBEDO = mix(face, haze_color.rgb, COLOR.a) * tint.rgb;
}
