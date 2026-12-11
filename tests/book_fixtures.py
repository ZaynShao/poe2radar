"""说明书测试用的小型合成数据源(形状照真实 RePoE / CoE / EE2 / trade2,数值是假的)。"""


def tiny_src():
    base_items = {
        "B1": {"name": "Rusted Cuirass", "item_class": "Body Armour", "release_state": "released", "domain": "item",
               "tags": ["str_armour", "body_armour", "armour", "default"], "drop_level": 1,
               "requirements": {"level": 1, "strength": 10}, "implicits": [],
               "properties": {"armour": {"min": 45, "max": 45}, "evasion": None, "description": None}},
        "B2": {"name": "Hidden Vest", "item_class": "Body Armour", "release_state": "unique_only", "domain": "item",
               "tags": ["str_armour"], "drop_level": 1, "requirements": {}, "implicits": [], "properties": {}},
        "C1": {"name": "Chaos Orb", "item_class": "StackableCurrency", "release_state": "released", "domain": "undefined",
               "tags": [], "drop_level": 1, "requirements": None, "implicits": [],
               "properties": {"description": "Removes a random modifier and augments a [ItemRarity|Rare] item",
                              "directions": "Right click this item then left click a [Rare] item.", "stack_size": 20}},
    }
    mods = {
        "IncreasedLife1": {"name": "Hale", "generation_type": "prefix", "groups": ["IncreasedLife"], "type": "IncreasedLife",
                           "required_level": 1, "text": "+(10-19) to maximum Life",
                           "stats": [{"id": "base_maximum_life", "min": 10, "max": 19}]},
        "IncreasedLife2": {"name": "Healthy", "generation_type": "prefix", "groups": ["IncreasedLife"], "type": "IncreasedLife",
                           "required_level": 6, "text": "+(20-29) to maximum Life",
                           "stats": [{"id": "base_maximum_life", "min": 20, "max": 29}]},
        "FireResist1": {"name": "of the Whelpling", "generation_type": "suffix", "groups": ["FireResistance"],
                        "type": "FireResistance", "required_level": 1, "text": "+(6-10)% to [Fire|Fire] Resistance",
                        "stats": [{"id": "base_fire_damage_resistance_%", "min": 6, "max": 10}]},
    }
    mods_by_base = {"Body Armours": {"str_armour,body_armour,armour,default": {
        "bases": ["B1", "B2"],
        "mods": {"prefix": {"IncreasedLife": {"IncreasedLife1": 1, "IncreasedLife2": 6}},
                 "suffix": {"FireResistance": {"FireResist1": 1}}, "unique": {"X": {"UniqueX": 1}}}}}}
    stat_desc = [
        {"ids": ["base_maximum_life"], "trade_stats": [
            {"id": "explicit.stat_3299347043", "text": "# to maximum Life", "type": "explicit"},
            {"id": "implicit.stat_3299347043", "text": "# to maximum Life", "type": "implicit"}]},
        {"ids": ["base_fire_damage_resistance_%"], "trade_stats": [
            {"id": "explicit.stat_3372524247", "text": "#% to Fire Resistance", "type": "explicit"}]},
    ]
    coe = {"modifiers": {"seq": [{"id_modifier": "1", "modgroups": "[\"IncreasedLife\"]"},
                                 {"id_modifier": "2", "modgroups": "[\"FireResistance\"]"}]},
           "tiers": {"1": {"10": [{"ilvl": "1", "weighting": "1000"}, {"ilvl": "6", "weighting": "1000"}]},
                     "2": {"10": [{"ilvl": "1", "weighting": "1"}]}}}
    ee2_zh = [
        {"name": "鏽蝕胸甲", "refName": "Rusted Cuirass", "namespace": "ITEM"},
        {"name": "混沌石", "refName": "Chaos Orb", "namespace": "ITEM"},
        {"name": "卡蘭之心", "refName": "Kaom's Heart", "namespace": "UNIQUE"},
        {"name": "火球", "refName": "Fireball", "namespace": "GEM"},
    ]
    trade_items = {"result": [
        {"id": "armour", "entries": [{"type": "Rusted Cuirass"}, {"type": "Hidden Vest"},
                                     {"name": "Kaom's Heart", "type": "Rusted Cuirass", "flags": {"unique": True}}]},
        {"id": "currency", "entries": [{"type": "Chaos Orb"}]},
        {"id": "gem", "entries": [{"type": "Fireball"}]},
    ]}
    zh_stats = {"# to maximum Life": {"zh": [["+# 最大生命", False]]}}
    skill_gems = {"G1": {"base_item": {"display_name": "Fireball", "release_state": "released"}, "gem_type": "active",
                         "color": "b", "tags": ["spell", "fire"], "requirement_weights": {"intelligence": 100},
                         "support_text": None},
                  "G2": {"base_item": {"display_name": "Old Gem", "release_state": "legacy"}, "gem_type": "active"}}
    return {"base_items": base_items, "mods": mods, "mods_by_base": mods_by_base, "stat_desc": stat_desc, "coe": coe,
            "ee2_zh": ee2_zh, "trade_items": trade_items, "zh_stats": zh_stats, "skill_gems": skill_gems}
