shader_type spatial;
// Depth-only pass for the see-through clouds. It draws nothing you can
// see (alpha 0) but writes depth, so the colour pass that follows
// (cloud.gdshader, drawn as this material's next pass) only lands on the
// front surface of each cloud. Without it, the overlapping puffs inside
// a cloud, and clouds behind clouds, would show through as darker
// patches. CloudRing sets this up; you don't need to use it directly.
render_mode unshaded, cull_back, blend_mix, depth_draw_always, shadows_disabled;

void fragment() {
	ALBEDO = vec3(0.0);
	ALPHA = 0.0;
}
