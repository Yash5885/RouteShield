from datetime import UTC, datetime

import httpx
import pytest
from defusedxml.common import DTDForbidden
from django.core.cache import caches

from trips import ndfd
from trips.providers import METEO, get_forecasts, match_weather

REF = datetime(2026, 12, 12, 0, tzinfo=UTC)
POINT = (-87.63, 41.88)


def dwml(kind="rain", snow="0.00", ice="0.00", wind="35"):
    markup = f"""<dwml><data>
    <location><location-key>city</location-key><point latitude="41.88" longitude="-87.63"/></location>
    <time-layout><layout-key>instant</layout-key>
      <start-valid-time>2026-12-11T18:00:00-06:00</start-valid-time>
      <start-valid-time>2026-12-11T21:00:00-06:00</start-valid-time>
    </time-layout>
    <time-layout><layout-key>precip</layout-key>
      <start-valid-time>2026-12-11T18:00:00-06:00</start-valid-time>
      <end-valid-time>2026-12-12T00:00:00-06:00</end-valid-time>
    </time-layout>
    <parameters applicable-location="city">
      <temperature units="Fahrenheit" type="hourly" time-layout="instant"><value>41</value><value>35</value></temperature>
      <wind-speed units="knots" type="sustained" time-layout="instant"><value>{wind}</value><value>38</value></wind-speed>
      <precipitation units="inches" type="liquid" time-layout="precip"><value>0.60</value></precipitation>
      <precipitation units="inches" type="snow" time-layout="precip"><value>{snow}</value></precipitation>
      <precipitation units="inches" type="ice" time-layout="precip"><value>{ice}</value></precipitation>
      <weather time-layout="instant"><weather-conditions><value weather-type="{kind}"/></weather-conditions>
        <weather-conditions><value weather-type="rain"/></weather-conditions></weather>
    </parameters></data></dwml>"""
    return markup.encode()


def test_dwml_converts_knots_and_rates_and_uses_actual_utc_layout():
    result = ndfd.parse_dwml(dwml())[POINT]
    start = int(REF.timestamp())
    assert result[start].wind_mph == pytest.approx(40.27728)
    assert result[start].rain_in is None
    assert result[start + 3600].temperature_f == 39
    assert result[start + 3600].rain_in == 0.1
    assert result[start + 21600].snow_in == 0
    assert start + 25200 not in result


def test_mixed_qpf_is_not_counted_as_rain():
    result = ndfd.parse_dwml(dwml(kind="snow", snow="1.20"))[POINT]
    assert result[int(REF.timestamp()) + 3600].snow_in == pytest.approx(0.2)
    assert result[int(REF.timestamp()) + 3600].rain_in is None
    assert ndfd.rain_amount(0.4, 1.2, 0.0, {"snow"}) == 0
    assert ndfd.rain_amount(None, 0, 0, {"rain"}) is None


def test_missing_instantaneous_value_is_not_interpolated():
    result = ndfd.parse_dwml(dwml(wind=""))[POINT]
    assert result[int(REF.timestamp()) + 3600].wind_mph is None


def test_rejects_dtd():
    with pytest.raises(DTDForbidden):
        ndfd.parse_dwml(b'<!DOCTYPE dwml SYSTEM "https://example.invalid/"><dwml/>')


def test_meteo_rate_limit_stops_batching_and_reuses_live_fallback():
    caches["weather"].clear()
    seen = []

    def respond(request):
        seen.append(request.url.host)
        if str(request.url.copy_with(query=None)) == METEO:
            return httpx.Response(429, headers={"Retry-After": "120"})
        assert request.url.host == "digital.weather.gov"
        assert len(request.url.params["listLatLon"].split()) <= 50
        return httpx.Response(200, content=dwml())

    points = [POINT, (-87.6301, 41.8799), *((-96 + i / 30, 42) for i in range(25))]
    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        result = get_forecasts(points, REF, client)
        again = get_forecasts([POINT], REF, client)

    assert seen == ["api.open-meteo.com", "digital.weather.gov"]
    assert result[POINT].source == ndfd.SOURCE
    assert again[POINT] == result[POINT]
    assert match_weather(again[POINT], REF.replace(minute=35))[0].rain_in == pytest.approx(0.10)
    caches["weather"].clear()
