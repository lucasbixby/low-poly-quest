shader_type spatial;
// Soft faceted halo behind the sun: a flat low-poly disc that always faces
// the camera, fading out towards its edge one ring of triangles at a time.
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, shadows_disabled, fog_disabled;

uniform vec3 color : source_color = vec3(1.0, 0.8, 0.35);
uniform float strength : hint_range(0.0, 2.0) = 0.45;

void vertex() {
	// Billboard.
	MODELVIEW_MATRIX = VIEW_MATRIX * mat4(
		INV_VIEW_MATRIX[0] * length(MODEL_MATRIX[0].xyz),
		INV_VIEW_MATRIX[1] * length(MODEL_MATRIX[1].xyz),
		INV_VIEW_MATRIX[2] * length(MODEL_MATRIX[2].xyz),
		MODEL_MATRIX[3]);
}

void fragment() {
	// UV.x holds the ring's strength (1 inside, 0 at the edge), flat per face.
	ALBEDO = color * strength * UV.x;
}
