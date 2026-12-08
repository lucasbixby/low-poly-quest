shader_type sky;
// Low-poly sky for the day/night cycle. The sky is split into flat
// triangles (rings of elevation, slices of azimuth, each cell cut in two)
// and every triangle gets one colour, taken at its centre, so the
// gradient reads as facets like the rest of the low-poly world.
//
// DayNightCycle (scripts/day_night_cycle.gd) sets the colours and the sun
// direction as the day goes on. The big sun and moon are separate 3D
// meshes that DayNightCycle places; this shader only adds the warm glow
// around the sun and the stars at night.

uniform vec3 zenith_color : source_color = vec3(0.24, 0.52, 0.92);
uniform vec3 horizon_color : source_color = vec3(0.70, 0.85, 0.98);
// Colour of the sky just below the horizon (seen past the curve of the
// street and the ends of the cylinder).
uniform vec3 below_color : source_color = vec3(0.62, 0.74, 0.86);
// Warm light around the sun, strongest at sunrise and sunset.
uniform vec3 glow_color : source_color = vec3(1.0, 0.62, 0.32);
uniform float glow_strength : hint_range(0.0, 1.0) = 0.0;
// Direction towards the sun (world space).
uniform vec3 sun_direction = vec3(0.0, 1.0, 0.0);
// 0 in daytime, 1 at full night.
uniform float star_amount : hint_range(0.0, 1.0) = 0.0;
uniform vec3 star_color : source_color = vec3(1.0, 0.97, 0.86);

// Facet size: rings of `ring_degrees` elevation, `slices` around.
uniform float ring_degrees = 7.0;
uniform float slices = 28.0;
// How much each facet's brightness wobbles, for the faceted look.
uniform float facet_jitter : hint_range(0.0, 0.2) = 0.035;


float hash12(vec2 p) {
	vec3 p3 = fract(vec3(p.xyx) * 0.1031);
	p3 += dot(p3, p3.yzx + 33.33);
	return fract((p3.x + p3.y) * p3.z);
}

vec3 dir_from(float az, float el) {
	return vec3(cos(el) * sin(az), sin(el), cos(el) * cos(az));
}

vec3 sky_color(vec3 d) {
	float el = asin(clamp(d.y, -1.0, 1.0));
	vec3 col;
	if (el >= 0.0) {
		// Most of the change happens low down, like a real sky.
		float t = pow(clamp(el / (PI * 0.5), 0.0, 1.0), 0.55);
		col = mix(horizon_color, zenith_color, t);
	} else {
		col = mix(horizon_color, below_color, smoothstep(0.0, 0.25, -el));
	}
	// Sun glow: wide and low around the sun, hugging the horizon.
	float to_sun = dot(d, normalize(sun_direction)) * 0.5 + 0.5;
	float glow = pow(to_sun, 6.0) * (1.0 - smoothstep(0.0, 0.9, abs(el)));
	glow += pow(to_sun, 24.0) * 0.6;
	col = mix(col, glow_color, clamp(glow * glow_strength, 0.0, 1.0));
	return col;
}

void sky() {
	if (AT_CUBEMAP_PASS) {
		// Ambient light and reflections: the smooth colours are enough.
		COLOR = sky_color(EYEDIR);
	} else {
		vec3 d = normalize(EYEDIR);
		float az = atan(d.x, d.z);  // -PI..PI
		float el = asin(clamp(d.y, -1.0, 1.0));
		float ring_h = radians(ring_degrees);
		float row = floor(el / ring_h);
		// Every other ring is shifted half a slice, so the triangles
		// zig-zag instead of lining up in columns.
		float slice_w = 2.0 * PI / slices;
		float shift = mod(row, 2.0) * 0.5;
		float col_f = az / slice_w + shift;
		float column = floor(col_f);
		vec2 f = vec2(fract(col_f), fract(el / ring_h));
		// Which half of the cell (triangle) we're in.
		bool upper = f.y > f.x;
		vec2 c = upper ? vec2(1.0, 2.0) / 3.0 : vec2(2.0, 1.0) / 3.0;
		float c_az = (column + c.x - shift) * slice_w;
		float c_el = (row + c.y) * ring_h;
		vec3 col = sky_color(dir_from(c_az, c_el));
		float j = hash12(vec2(column, row * 2.0 + (upper ? 1.0 : 0.0)));
		col *= 1.0 + (j - 0.5) * 2.0 * facet_jitter;

		// Stars: one chance per small cell, a tiny four-point sparkle.
		if (star_amount > 0.0 && d.y > -0.05) {
			vec2 sp = vec2(az * 60.0 / PI, el * 60.0 / PI);
			vec2 cell = floor(sp);
			float h = hash12(cell + 17.0);
			if (h > 0.86) {
				vec2 pos = vec2(hash12(cell + 3.1), hash12(cell + 7.7)) * 0.6 + 0.2;
				vec2 q = abs(fract(sp) - pos) * vec2(cos(el), 1.0);
				float size = mix(0.035, 0.09, hash12(cell + 11.3));
				float s = step(q.x + q.y, size);
				float fade = smoothstep(-0.05, 0.15, d.y);
				col = mix(col, star_color, s * star_amount * fade * mix(0.5, 1.0, h));
			}
		}
		COLOR = col;
	}
}
