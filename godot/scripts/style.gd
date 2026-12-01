class_name Style
extends RefCounted
## The game's visual language in one place: three fonts, one palette (plus a colorblind-safe
## variant), one theme. Every screen and panel builds from here so everything matches.

const FONT_DIR := "res://assets/fonts/"

# Palette: deep night blues and violets, candle amber for what matters.
const INK := Color(0.035, 0.03, 0.055)  # backgrounds
const PANEL := Color(0.06, 0.05, 0.09, 0.94)
const LINE := Color(0.42, 0.37, 0.56, 0.75)
const TEXT := Color(0.93, 0.9, 0.96)
const DIM := Color(0.62, 0.6, 0.72)
const AMBER := Color(1.0, 0.82, 0.5)  # objectives, highlights, focus
const GOOD := Color(0.55, 0.95, 0.6)
const BAD := Color(1.0, 0.45, 0.4)
# Colorblind-safe swaps (blue/orange instead of green/red).
const GOOD_SAFE := Color(0.35, 0.7, 1.0)
const BAD_SAFE := Color(1.0, 0.6, 0.15)

static var _fonts: Dictionary = {}


static func good() -> Color:
	return GOOD_SAFE if Prefs.get_value("colorblind", false) else GOOD


static func bad() -> Color:
	return BAD_SAFE if Prefs.get_value("colorblind", false) else BAD


## "ui" (Nunito), "maze" (Cormorant Garamond), "hand" (Caveat), at a weight (100-900).
static func font(kind: String, weight: int = 400) -> Font:
	var key := "%s:%d" % [kind, weight]
	if _fonts.has(key):
		return _fonts[key]
	var file: String = {"ui": "Nunito.ttf", "maze": "CormorantGaramond.ttf", "hand": "Caveat.ttf"}.get(kind, "Nunito.ttf")
	var base = load(FONT_DIR + file) if ResourceLoader.exists(FONT_DIR + file) else null
	if base == null:
		return ThemeDB.fallback_font
	var v := FontVariation.new()
	v.base_font = base
	v.variation_opentype = {"wght": weight}
	_fonts[key] = v
	return v


## Font size scaled by the player's text-size setting.
static func size(px: int) -> int:
	return int(round(px * float(Prefs.get_value("text_scale", 1.0))))


static func label_settings(kind: String, px: int, color: Color, weight: int = 400, outline: int = 4) -> LabelSettings:
	var s := LabelSettings.new()
	s.font = font(kind, weight)
	s.font_size = size(px)
	s.font_color = color
	s.outline_size = outline
	s.outline_color = Color(0, 0, 0, 0.85)
	return s


static func label(text: String, kind: String, px: int, color: Color, weight: int = 400) -> Label:
	var l := Label.new()
	l.text = text
	l.label_settings = label_settings(kind, px, color, weight)
	l.mouse_filter = Control.MOUSE_FILTER_IGNORE
	return l


static func _box(bg: Color, border: Color, radius: int = 3, margin: int = 12) -> StyleBoxFlat:
	var b := StyleBoxFlat.new()
	b.bg_color = bg
	b.border_color = border
	b.set_border_width_all(1)
	b.set_corner_radius_all(radius)
	b.set_content_margin_all(margin)
	return b


static func make_theme() -> Theme:
	var t := Theme.new()
	t.default_font = font("ui", 500)
	t.default_font_size = size(13)
	var panel := _box(PANEL, LINE, 4, 14)
	panel.shadow_color = Color(0, 0, 0, 0.5)
	panel.shadow_size = 6
	t.set_stylebox("panel", "PanelContainer", panel)

	var normal := _box(Color(0.09, 0.08, 0.13, 0.95), Color(0.3, 0.27, 0.42), 3, 7)
	var hover := _box(Color(0.17, 0.14, 0.25), AMBER.darkened(0.25), 3, 7)
	var focus := _box(Color(0.17, 0.14, 0.25), AMBER, 3, 7)
	focus.set_border_width_all(2)
	var disabled := _box(Color(0.07, 0.06, 0.1, 0.8), Color(0.2, 0.18, 0.28), 3, 7)
	for state in ["normal", "hover", "pressed", "focus", "disabled"]:
		var box: StyleBoxFlat = {"normal": normal, "hover": hover, "pressed": hover, "focus": focus,
			"disabled": disabled}[state]
		t.set_stylebox(state, "Button", box)
		t.set_stylebox(state, "OptionButton", box)
	t.set_color("font_color", "Button", TEXT)
	t.set_color("font_hover_color", "Button", AMBER)
	t.set_color("font_focus_color", "Button", AMBER)
	t.set_color("font_disabled_color", "Button", DIM.darkened(0.3))
	t.set_color("font_color", "OptionButton", TEXT)
	t.set_color("font_color", "Label", TEXT)
	t.set_color("font_color", "CheckBox", TEXT)
	t.set_color("font_hover_color", "CheckBox", AMBER)
	t.set_color("font_focus_color", "CheckBox", AMBER)
	t.set_stylebox("focus", "CheckBox", focus)
	t.set_stylebox("focus", "HSlider", focus)

	var edit := _box(Color(0, 0, 0, 0.55), Color(0.3, 0.27, 0.42), 3, 8)
	var edit_focus := _box(Color(0, 0, 0, 0.6), AMBER.darkened(0.2), 3, 8)
	t.set_stylebox("normal", "LineEdit", edit)
	t.set_stylebox("focus", "LineEdit", edit_focus)
	t.set_color("font_color", "LineEdit", TEXT)
	t.set_color("font_placeholder_color", "LineEdit", DIM.darkened(0.2))
	t.set_color("caret_color", "LineEdit", AMBER)

	var track := StyleBoxFlat.new()
	track.bg_color = Color(0.15, 0.13, 0.22)
	track.set_content_margin_all(2)
	track.set_corner_radius_all(2)
	var fill := track.duplicate() as StyleBoxFlat
	fill.bg_color = AMBER.darkened(0.15)
	t.set_stylebox("slider", "HSlider", track)
	t.set_stylebox("grabber_area", "HSlider", fill)
	t.set_stylebox("grabber_area_highlight", "HSlider", fill)

	# tabs: a dark page with amber underline on the chosen tab
	var page := _box(Color(0.05, 0.045, 0.08, 0.92), Color(0.3, 0.27, 0.42), 3, 12)
	t.set_stylebox("panel", "TabContainer", page)
	var tab_off := _box(Color(0.07, 0.06, 0.1, 0.9), Color(0, 0, 0, 0), 2, 6)
	var tab_on := _box(Color(0.12, 0.1, 0.18), Color(0, 0, 0, 0), 2, 6)
	tab_on.border_width_bottom = 2
	tab_on.border_color = AMBER
	var tab_hover := tab_off.duplicate() as StyleBoxFlat
	tab_hover.bg_color = Color(0.14, 0.12, 0.2)
	t.set_stylebox("tab_unselected", "TabContainer", tab_off)
	t.set_stylebox("tab_selected", "TabContainer", tab_on)
	t.set_stylebox("tab_hovered", "TabContainer", tab_hover)
	t.set_stylebox("tab_focus", "TabContainer", focus)
	t.set_color("font_selected_color", "TabContainer", AMBER)
	t.set_color("font_unselected_color", "TabContainer", DIM)
	t.set_color("font_hovered_color", "TabContainer", TEXT)
	# toggles: no heavy box, just a subtle highlight and a clear focus ring
	var quiet := StyleBoxEmpty.new()
	quiet.set_content_margin_all(4)
	var quiet_hover := _box(Color(1, 1, 1, 0.04), Color(0, 0, 0, 0), 3, 4)
	for kind in ["CheckBox", "CheckButton"]:
		t.set_stylebox("normal", kind, quiet)
		t.set_stylebox("pressed", kind, quiet)
		t.set_stylebox("hover", kind, quiet_hover)
		t.set_stylebox("hover_pressed", kind, quiet_hover)
		t.set_stylebox("focus", kind, focus)
		t.set_color("font_color", kind, TEXT)
		t.set_color("font_pressed_color", kind, TEXT)
		t.set_color("font_hover_color", kind, AMBER)
		t.set_color("font_focus_color", kind, AMBER)

	var scroll := StyleBoxFlat.new()
	scroll.bg_color = Color(0.5, 0.45, 0.65, 0.85)  # visible enough to say "there is more below"
	scroll.set_corner_radius_all(2)
	t.set_stylebox("grabber", "VScrollBar", scroll)
	t.set_stylebox("scroll", "VScrollBar", StyleBoxEmpty.new())
	return t
