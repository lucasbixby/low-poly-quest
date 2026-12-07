shader_type spatial;

// World-space grid for test levels, so you can judge speed and slopes.
uniform vec3 base_color : source_color = vec3(0.22, 0.24, 0.26);
uniform vec3 line_color : source_color = vec3(0.55, 0.56, 0.55);
uniform vec3 major_color : source_color = vec3(0.9, 0.65, 0.15);
uniform float cell = 2.0;
uniform float major_every = 10.0;
uniform float line_width = 0.04;

varying vec3 world_pos;

void vertex() {
	world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

float grid_line(vec2 p, float size, float width) {
	vec2 g = abs(fract(p / size - 0.5) - 0.5) * size;
	vec2 fw = fwidth(p) * 0.75;
	vec2 l = 1.0 - smoothstep(vec2(width) - fw, vec2(width) + fw, g);
	return max(l.x, l.y);
}

void fragment() {
	vec2 p = world_pos.xz;
	float minor = grid_line(p, cell, line_width);
	float major = grid_line(p, cell * major_every, line_width * 2.0);
	vec3 c = mix(base_color, line_color, minor * 0.6);
	c = mix(c, major_color, major);
	ALBEDO = c;
	ROUGHNESS = 0.9;
}
