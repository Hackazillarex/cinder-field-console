"""RF survey sample, heatmap, export and screen tests."""

from __future__ import annotations

from types import SimpleNamespace

from cinder.hardware import rfsurvey


class FakeGps:
    def fix(self):
        return SimpleNamespace(lat=40.1, lon=-75.2, altitude=12.0, accuracy=4.0)


def test_samples_heatmap_and_export(tmp_path):
    paths = SimpleNamespace(data=tmp_path)
    session = rfsurvey.RfSurveySession(paths, gps=FakeGps())
    session.file = tmp_path / "survey-test.jsonl"
    session._add("wifi", "02:11:22:33:44:55", "FIELD-LAB", -42, "ch6 WPA2")
    session._add("bt", "02:11:22:33:44:66", "Tag", -70, "LE Random")
    session._add("lora", "N0CALL-7", "N0CALL-7", -90, "aprs")
    status = session.status()
    assert status["samples"] == 3
    assert status["gps"] == 3
    assert status["sources"] == {"wifi": 1, "bt": 1, "lora": 1}
    assert status["unique"] == {"wifi": 1, "bt": 1, "lora": 1}
    cells = session.heatmap(20, 10)
    assert cells and all(0 <= x < 20 and 0 <= y < 10 for x, y, _ in cells)
    exported = session.export()
    assert len(exported) == 2
    assert exported[0].exists() and exported[1].exists()
    assert "FeatureCollection" in exported[1].read_text()


def test_sim_samples_and_channel_counts():
    session = rfsurvey.RfSurveySession(SimpleNamespace(data="/tmp"),
                                       gps=FakeGps())
    session.samples = rfsurvey.sim_samples()
    assert len(session.samples) == 4
    counts = session.channel_counts()
    assert counts
    assert session.heatmap(10, 10)


def test_rf_survey_screens_construct(tmp_path):
    from cinder.app import App
    from cinder.screens.rfsurvey import (RfSurveyChannelsScreen,
                                         RfSurveyMapScreen, RfSurveyScreen)

    app = App(sim=True, data_dir=tmp_path / "data")
    try:
        screen = RfSurveyScreen(app)
        app.push(screen)
        app.draw()
        assert any(item.label == "Start survey" for item in screen.all_items)
        session = rfsurvey.RfSurveySession(app.paths, gps=FakeGps())
        session.samples = rfsurvey.sim_samples()
        for view in (RfSurveyMapScreen(app, session),
                     RfSurveyChannelsScreen(app, session)):
            app.push(view)
            app.draw()
            app.pop()
    finally:
        app.shutdown()


def test_survey_web_pages_and_phone_gps(tmp_path):
    paths = SimpleNamespace(data=tmp_path)
    from cinder.hardware.wardrive import GpsReader
    gps = GpsReader()
    session = rfsurvey.RfSurveySession(paths, gps=gps)
    web = rfsurvey.RfSurveyWeb(session, paths)
    assert web.map_url().startswith("http")
    assert "token=" in web.gps_url()
    map_page = rfsurvey._map_page(web)
    gps_page = rfsurvey._gps_page(web)
    assert "CINDER RF Survey" in map_page
    assert "samples.json" in map_page
    assert "watchPosition" in gps_page
    gps.phone_update(40.1, -75.2, 5)
    assert gps.status().startswith("40.10000")
