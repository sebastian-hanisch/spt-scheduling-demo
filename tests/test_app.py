"""AppTest-Rauchtests: Voreinstellung, jedes Preset, jeder Schritt, Randwerte, Würfel-Knöpfe, Permalink-Grenzen,
Vehikel-Umschalter, Experimente auf Abruf, Footer."""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

import spt_constants as C

APP = str(Path(__file__).resolve().parent.parent / "app.py")


def _run(spt_step=1, **state):
    at = AppTest.from_file(APP, default_timeout=300)
    for k, v in state.items():
        at.session_state[k] = v
    at.run()
    if spt_step != 1:
        at.select_slider(key="spt_step").set_value(spt_step).run()
    return at


def _ok(at):
    assert not at.exception, [e.value for e in at.exception]


def _metric(at, label):
    return next(m.value for m in at.metric if m.label == label)


def test_default_run_has_no_exception_and_shows_the_measured_default():
    at = _run()
    _ok(at)
    assert _metric(at, "SPT (Σ Fertigstellungen)") == "6.927"
    assert _metric(at, "LPT (längste zuerst)") == "+106.5 %"
    assert _metric(at, "Zufällige Reihenfolge (Mittel über 20)") == "+55.7 %"
    assert any("beweisbar die beste überhaupt" in s.value for s in at.success)


def test_switching_to_the_logistik_vehicle_actually_changes_the_main_metric():
    """Regressionsschutz: der Vehikel-Umschalter muss die HAUPT-Kennzahl ändern, nicht nur eine separate Box
    weiter unten - genau die Lücke, die der Nutzer an der App gefunden hat."""
    at_neutral = _run(n_slider=10, seed_input=7, vehicle_radio="neutral")
    at_logistik = _run(n_slider=10, seed_input=7, vehicle_radio="logistik", setup_time_slider=60, n_families_slider=2)
    _ok(at_neutral)
    _ok(at_logistik)
    neutral_total = _metric(at_neutral, "SPT (Σ Fertigstellungen)")
    logistik_total = _metric(at_logistik, "SPT (Σ Fertigstellungen)")
    assert neutral_total != logistik_total


def test_logistik_vehicle_at_zero_setup_time_matches_neutral():
    at_neutral = _run(n_slider=10, seed_input=7, vehicle_radio="neutral")
    at_logistik = _run(n_slider=10, seed_input=7, vehicle_radio="logistik", setup_time_slider=0)
    _ok(at_neutral)
    _ok(at_logistik)
    assert _metric(at_neutral, "SPT (Σ Fertigstellungen)") == _metric(at_logistik, "SPT (Σ Fertigstellungen)")


@pytest.mark.parametrize("name", list(C.PRESETS))
def test_every_preset_button_runs(name):
    at = _run()
    next(b for b in at.button if b.key == f"preset_{name}").click().run()
    _ok(at)
    p = C.PRESETS[name]
    assert at.session_state["n_slider"] == p["n"] and at.session_state["vehicle_radio"] == p["vehicle"]
    assert at.metric


@pytest.mark.parametrize("step", [1, 2, 3])
@pytest.mark.parametrize("vehicle", ["neutral", "logistik"])
def test_every_step_runs_on_both_vehicles(step, vehicle):
    at = _run(n_slider=10, vehicle_radio=vehicle, spt_step=step)
    _ok(at)
    assert at.session_state["spt_step"] == step


def test_step_two_has_the_eingeplant_slider_defaulting_to_all_jobs():
    at = _run(n_slider=12, spt_step=2)
    _ok(at)
    lv = next(s for s in at.slider if s.key == "spt_upto")
    assert lv.value == lv.max == 12


def test_brute_force_limit_is_respected_in_the_metric():
    at = _run(n_slider=C.BRUTE_FORCE_MAX_N)
    _ok(at)
    assert _metric(at, "Vollaufzählung (Gegenprobe)") == "trifft SPT exakt"
    at2 = _run(n_slider=C.BRUTE_FORCE_MAX_N + 1)
    _ok(at2)
    assert "nur bis n" in _metric(at2, "Vollaufzählung")


def test_dice_buttons_change_the_seeds():
    at = _run()
    old = at.session_state["seed_input"]
    next(b for b in at.button if b.label == "🎲 Neue Instanz generieren").click().run()
    _ok(at)
    assert at.session_state["seed_input"] != old
    old_c = at.session_state["chain_seed_input"]
    next(b for b in at.button if b.label == "🎲 Neue Kette würfeln").click().run()
    _ok(at)
    assert at.session_state["chain_seed_input"] != old_c


@pytest.mark.parametrize("kw", [dict(n_slider=C.N_MIN), dict(n_slider=C.N_MAX), dict(vehicle_radio="logistik", setup_time_slider=C.SETUP_TIME_MIN),
                                 dict(vehicle_radio="logistik", setup_time_slider=C.SETUP_TIME_MAX), dict(vehicle_radio="logistik", n_families_slider=C.N_FAMILIES_MIN)])
def test_extreme_settings_run(kw):
    _ok(_run(**kw))


def test_permalink_values_are_clamped_and_snapped():
    at = AppTest.from_file(APP, default_timeout=300)
    at.query_params["n"] = "9999"
    at.query_params["vehicle"] = "logistik"
    at.query_params["setup"] = "9999"
    at.run()
    _ok(at)
    assert at.session_state["n_slider"] == C.N_MAX and at.session_state["vehicle_radio"] == "logistik"
    assert at.session_state["setup_time_slider"] == C.SETUP_TIME_MAX


def test_permalink_ignores_an_invalid_vehicle():
    at = AppTest.from_file(APP, default_timeout=300)
    at.query_params["vehicle"] = "nicht_vorhanden"
    at.run()
    _ok(at)
    assert at.session_state["vehicle_radio"] == C.DEFAULT_VEHICLE


def test_sweeps_run_on_demand():
    at = _run(n_slider=10)
    at.selectbox(key="sweep_select").set_value("tf").run()
    next(b for b in at.button if b.key == "sweep_start").click().run()
    _ok(at)
    assert at.get("plotly_chart")


def test_experiments_run_on_demand():
    at = _run(n_slider=10, vehicle_radio="logistik")
    for key, flag in (("opt_start", "opt_on"), ("timing_start", "timing_on"), ("setup_start", "setup_on")):
        next(b for b in at.button if b.key == key).click().run()
        _ok(at)
        assert at.session_state[flag]


def test_footer_and_grenzen_are_present():
    at = _run()
    assert any("Diese Demo ist Teil des Portfolios von [Sebastian Hanisch](https://sebastianhanisch.net)" in c.value for c in at.caption)
    assert any("Wo die Annahmen enden" in s.value for s in at.subheader)
    assert any("hängt nicht von der Reihenfolge ab" in m.value for m in at.markdown)


@pytest.mark.parametrize("n", [C.BRUTE_FORCE_MAX_N, C.DEFAULT_N])
def test_with_setup_times_no_box_claims_that_spt_is_provably_best(n):
    """Mit Rüstzeiten gilt der Vertauschungsbeweis nicht: keine Meldung darf SPT dann als beweisbar beste Reihenfolge ausgeben,
    weder bei n <= 9 (Vollaufzählung läuft mit) noch darüber (Optimum unbekannt)."""
    at = _run(n_slider=n, vehicle_radio="logistik", setup_time_slider=C.DEFAULT_SETUP_TIME)
    _ok(at)
    boxes = [b.value for b in list(at.success) + list(at.info) + list(at.warning)]
    assert not any("beweisbar die beste" in b for b in boxes), boxes
    assert "so schlecht kann eine Reihenfolge werden" not in next(m.help for m in at.metric if m.label == "LPT (längste zuerst)")


def test_negative_gaps_are_shown_with_a_minus_sign_and_never_as_more():
    """Mit Rüstzeiten kann SPT schlechter sein als LPT und als der Zufall (5 Aufträge, Seed 41, 60 Minuten, 2 Familien):
    die Abstände sind dann negativ und dürfen nicht als „+-8,3 %“ oder „-6,5 % mehr“ erscheinen."""
    at = _run(spt_step=3, n_slider=5, seed_input=41, chain_seed_input=1, vehicle_radio="logistik", setup_time_slider=60, n_families_slider=2)
    _ok(at)
    assert _metric(at, "Zufällige Reihenfolge (Mittel über 20)") == "-8.3 %"
    assert _metric(at, "LPT (längste zuerst)") == "-6.5 %"
    step_caption = next(c.value for c in at.caption if c.value.startswith("SPT: Σ Fertigstellungszeiten"))
    assert "(-6.5 % gegenüber SPT)" in step_caption, step_caption
