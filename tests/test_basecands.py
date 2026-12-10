from poe2radar.basecands import build_templates, parse_candidates

FILTER = '''Show # %D7 $type->endgame->normalcraft->economy $tier->group1t1
\tItemLevel >= 82
\tRarity Normal
\tBaseType == "Gold Ring" "Sekhema Sandals"
\tSetFontSize 40

Show # %D6 $type->endgame->normalcraft->economy $tier->group3t2
\tItemLevel >= 79
\tRarity Normal
\tBaseType == "Sacred Focus"

Show # %D6 $type->endgame->normalcraft->any $tier->t2ideallevel
\tItemLevel >= 82
\tBaseType == "Not Wanted"

Show # %D6 $type->endgame->jewellery $tier->jt1ideallevel
\tItemLevel >= 82
\tBaseType == "Prismatic Ring" "Gold Ring"
'''


def test_parse_only_wanted_sections():
    c = parse_candidates(FILTER)
    assert set(c) == {"Gold Ring", "Sekhema Sandals", "Sacred Focus", "Prismatic Ring"}
    assert c["Sacred Focus"]["ilvl"] == 79 and c["Gold Ring"]["ilvl"] == 82
    assert len(c["Gold Ring"]["tags"]) == 2


def test_build_templates_keeps_status_and_skips_unknown_category():
    c = parse_candidates(FILTER)
    cats = {"Gold Ring": "accessory", "Sekhema Sandals": "armour", "Prismatic Ring": "accessory"}
    ts = build_templates(c, cats, keep_status={"base-gold-ring": "retired"})
    by = {t["id"]: t for t in ts}
    assert "base-sacred-focus" not in by                      # 找不到类别 → 跳过
    assert by["base-gold-ring"]["status"] == "retired" and by["base-sekhema-sandals"]["status"] == "trial"
    t = by["base-sekhema-sandals"]
    assert t["kind"] == "base" and t["rarity"] == "normal" and t["ilvl_min"] == 82 and t["every_hours"] == 24
    assert t["evidence"][0]["source"].startswith("NeverSink")
