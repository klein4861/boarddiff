from boarddiff.parser import parse_text

def test_parse_single_line():
    line = '{"type":"ATTR","ticket":2,"id":"a1b2c3"}||{"key":"Designator","value":"R1"}|'
    result = parse_text(line + "\n")
    assert len(result.records) == 1
    rec = result.records[0]
    assert (rec.type, rec.ticket, rec.id) == ("ATTR", 2, "a1b2c3")
    assert rec.payload["key"] == "Designator"
    assert rec.line_no == 1

def test_bad_line_skipped_with_warning():
    result = parse_text("not-json-at-all\n")
    assert result.records == []
    assert len(result.skipped) == 1
    assert result.warnings == ["line 1: 跳过无法解析的行"]

def test_unknown_type_warns_but_keeps():
    line = '{"type":"MYSTERY","ticket":1,"id":"x1"}||{"a":1}|'
    result = parse_text(line + "\n")
    assert len(result.records) == 1
    assert result.warnings == ["line 1: 未知行类型 MYSTERY，透传保留"]


def test_dochead_is_known_type():
    line = '{"type":"DOCHEAD","ticket":1,"id":"d1"}||{"docType":"SCH_PAGE"}|'
    result = parse_text(line + "\n")
    assert len(result.records) == 1
    assert result.warnings == []


def test_known_pcb_types_do_not_warn():
    lines = [
        '{"type":"TEARDROP","ticket":1,"id":"t1"}||{}|',
        '{"type":"RULE","ticket":2,"id":"r1"}||{}|',
        '{"type":"PRIMITIVE","ticket":3,"id":"p1"}||{}|',
        '{"type":"LAYER_PHYS","ticket":4,"id":"l1"}||{}|',
        '{"type":"SILK_OPTS","ticket":5,"id":"s1"}||{}|',
        '{"type":"PANELIZE","ticket":6,"id":"pn1"}||{}|',
        '{"type":"STRING","ticket":7,"id":"st1"}||{}|',
        '{"type":"ACTIVE_LAYER","ticket":8,"id":"a1"}||{}|',
        '{"type":"PREFERENCE","ticket":9,"id":"pf1"}||{}|',
    ]
    result = parse_text("\n".join(lines) + "\n")
    assert result.warnings == []
