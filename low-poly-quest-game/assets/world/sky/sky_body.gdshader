shader_type spatial;
// The big low-poly sun and the moon. Unshaded, flat-shaded facets: the
// faces turned towards the camera are brightest and the rim is a deeper
// colour, so the ball reads as a 3D low-poly shape. `haze` sinks it into
// the horizon colour when it's below the horizon.
render_mode unshaded, cull_back, shadows_disabled, fog_disabled;

uniform vec3 center_color : source_color = vec3(1.0, 0.93, 0.35);
uniform vec3 rim_color : source_color = vec3(1.0, 0.70, 0.12);
uniform float brightness = 1.25;
uniform vec3 haze_color : source_color = vec3(1.0, 0.6, 0.3);
uniform float haze : hint_range(0.0, 1.0) = 0.0;

void fragment() {
	// NORMAL is per face (the mesh is flat-shaded), VIEW points at the camera.
	float facing = clamp(dot(NORMAL, VIEW), 0.0, 1.0);
	vec3 col = mix(rim_color, center_color, smoothstep(0.25, 0.95, facing));
	col *= brightness;
	ALBEDO = mix(col, haze_color, haze);
}
