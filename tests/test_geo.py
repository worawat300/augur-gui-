import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from smartphylo_build.geo import (add_region_columns, build_lat_longs, gazetteer, standardise_countries,
                           standardise_provinces, write_lat_longs)


def test_gazetteer_complete():
    g = gazetteer()
    assert len(g.provinces) == 77
    assert {p["region_th"] for p in g.provinces} == {"Northern", "Northeastern", "Central", "Eastern",
                                                     "Western", "Southern"}
    assert sorted({int(p["health_region"]) for p in g.provinces}) == list(range(1, 14))
    for p in g.provinces:
        assert 5.5 < float(p["lat"]) < 20.6 and 97.3 < float(p["long"]) < 105.7, p["name_en"]
    assert "thailand" in g.countries and len(g.countries) > 150


def test_matching_variants():
    g = gazetteer()
    for v, want in [("เชียงใหม่", "Chiang Mai"), ("จังหวัดเชียงใหม่", "Chiang Mai"), ("จ.ขอนแก่น", "Khon Kaen"),
                    ("chiangmai", "Chiang Mai"), ("Chiang Mai Province", "Chiang Mai"), ("กทม", "Bangkok"),
                    ("Korat", "Nakhon Ratchasima"), ("Ayutthaya", "Phra Nakhon Si Ayutthaya"),
                    ("Chon Buri", "Chonburi"), ("Si Sa Ket", "Sisaket"), ("Phang-nga", "Phang Nga"),
                    ("สุราษฎร์ธานี", "Surat Thani"), ("Chumphon", "Chumphon"), ("พิจิตร", "Phichit")]:
        p = g.province(v)
        assert p and p["name_en"] == want, (v, p and p["name_en"])
    assert g.province("Hanoi") is None
    assert g.country("ไทย")[0] == "Thailand" and g.country("laos")[0].lower() == "laos"


def test_table_ops_and_lat_longs():
    rows = [{"strain": "A", "division": "เชียงใหม่", "country": "ไทย"},
            {"strain": "B", "division": "Korat", "country": "Thailand"},
            {"strain": "C", "division": "Vientiane", "country": "Laos"},
            {"strain": "D", "division": "", "country": "Narnia"}]
    n, bad = standardise_provinces(rows, "division")
    assert n == 2 and bad == ["Vientiane"]
    n, bad = standardise_countries(rows)
    assert n == 1 and bad == ["Narnia"]
    assert add_region_columns(rows, "division") == 2
    assert rows[0]["region_th"] == "Northern" and rows[0]["health_region"] == "Health Region 1"
    assert rows[1]["health_region"] == "Health Region 9" and rows[2]["region_th"] == ""
    entries, unmatched, notes = build_lat_longs(rows, ["division", "country", "health_region"])
    names = {(c, v) for c, v, _, _ in entries}
    assert ("division", "Chiang Mai") in names and ("country", "Thailand") in names
    assert ("health_region", "Health Region 9") in names
    assert unmatched == [("division", "Vientiane"), ("country", "Narnia")] and notes == {}
    entries, unmatched, notes = build_lat_longs(rows, ["division", "country"], worldwide=True)
    assert unmatched == [("country", "Narnia")]
    assert ("division", "Vientiane") in notes
    g = gazetteer()
    (lat, lon), note = g.world("Georgia", "division")
    assert 30 < lat < 35 and lon < -80 and "share" in note   # US state, flagged
    (lat, lon), _ = g.world("Georgia", "country")
    assert 41 < lat < 43 and 40 < lon < 46
    with tempfile.TemporaryDirectory() as tmp:
        p = os.path.join(tmp, "ll.tsv")
        write_lat_longs(p, entries)
        line = open(p).readline().rstrip("\n").split("\t")
        assert line[0] == "division" and line[1] == "Chiang Mai" and float(line[2]) > 18


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
