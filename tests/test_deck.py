"""Deck skill (scripts/deck/make-deck.py): the parts that run without Marp or a browser. Created 2026-10-25."""
import importlib.util
import os
import subprocess
import sys
import zipfile

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIX = os.path.join(ROOT, "tests", "fixtures", "deck")
_spec = importlib.util.spec_from_file_location("make_deck", os.path.join(ROOT, "scripts", "deck", "make-deck.py"))
deck = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(deck)


def _transcript():
    return open(os.path.join(FIX, "lecture-social-fact.ru.txt"), encoding="utf-8").read()


def test_transcript_draft_has_title_and_no_empty_slide():
    title, slides = deck.slides_from_transcript(_transcript())
    assert title.startswith("Введение в социологию")
    md = deck.slides_to_markdown(title, slides, "default", "ru")
    parsed = deck.marp_slides(md)
    assert len(parsed) == len(slides)          # front matter is not a slide of its own
    assert parsed[0]["lead"] and all(p["heading"] for p in parsed)


def test_cut_bullet_keeps_full_sentence_in_notes():
    long = "Это предложение " + "очень " * 20 + "длинное."
    s = deck.slide_from_sentences(["Заголовок.", long])
    assert s["bullets"][0].endswith("…") and len(s["bullets"][0]) <= deck.BULLET_MAX + 1
    assert long in s["notes"]


def test_question_mark_survives():
    assert deck.strip_terminal("Why does it continue?") == "Why does it continue?"
    assert deck.strip_terminal("A point.") == "A point"


def test_language_is_the_majority_script():
    assert deck.mostly_cyrillic(_transcript())
    assert not deck.mostly_cyrillic('Culture: «Бьёт — значит любит» means "he beats you means he loves you", '
                                    "and nobody believes it literally, but it lowers the cost of silence.")


def test_pptx_zip_reader_on_fixture():
    raw = deck.pptx_slides_zip(os.path.join(FIX, "sample.pptx"))
    assert raw[0][0] == "Социология города"
    assert any(n for _, _, n in raw)            # the notes slide is read


def test_marp_slides_levels_notes_directives():
    md = ("---\nmarp: true\n---\n\n<!-- _class: lead -->\n# T\n\nSub\n\n---\n\n## H\n\n- a **b**\n  - c\n\n"
          "![w](wheel.png)\n\n<!--\nsay this\n-->\n")
    s = deck.marp_slides(md)
    assert s[0]["lead"] and s[0]["items"] == [(0, "Sub")] and s[0]["notes"] == []
    assert s[1]["items"] == [(0, "a b"), (1, "c")]
    assert "say this" in s[1]["notes"] and any(n.startswith("[image:") for n in s[1]["notes"])


def test_write_pptx_is_editable(tmp_path):
    pytest.importorskip("pptx")
    from pptx import Presentation
    md = deck.slides_to_markdown(*deck.slides_from_transcript(_transcript()), "default", "ru")
    out = tmp_path / "d.pptx"
    assert deck.write_pptx(md, str(out))
    prs = Presentation(str(out))
    assert prs.slides[0].shapes.title.text.startswith("Введение")
    assert prs.slides[1].has_notes_slide
    with zipfile.ZipFile(out) as z:             # text, not pictures
        assert not [n for n in z.namelist() if n.startswith("ppt/media/")]


def test_draft_only_cli(tmp_path):
    r = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "deck", "make-deck.py"),
                        os.path.join(FIX, "lecture-social-fact.ru.txt"), "--out", str(tmp_path), "--draft-only"],
                       capture_output=True, text=True, stdin=subprocess.DEVNULL)
    assert r.returncode == 0, r.stderr
    d = next(tmp_path.iterdir())
    assert (d / "deck.md").exists() and (d / "notes.md").exists() and (d / "manifest.json").exists()


# ---------------------------------------------------------------- features (2026-12-02, PARENTS-PACKS-1)

_FEAT_MD = ("---\nmarp: true\nlang: ru\n---\n\n<!-- _class: lead -->\n# Лекция\n\n---\n\n## Первая мысль\n\n- пункт\n\n"
            "![h:300](fig/a.png)\n\nИсточник: Дюркгейм 1895\n\n<!--\nговорю это\n-->\n\n---\n\n## Вторая мысль\n\n"
            "- ещё\n\n<!--\nи это\n-->\n")


def test_features_resolve(tmp_path, monkeypatch):
    monkeypatch.delenv("DECK_FEATURES", raising=False)
    monkeypatch.setattr(deck, "FEATURES_FILE", str(tmp_path / "none.json"))
    f, origin = deck.resolve_features()
    assert all(f.values()) and origin.startswith("default")
    f, _ = deck.resolve_features("visuals,notes")
    assert f == {"visuals": True, "citations": False, "notes": True, "cards": False, "summary": False}
    assert not any(deck.resolve_features("none")[0].values())
    p = tmp_path / "f.json"
    p.write_text('{"features": {"cards": false}}')
    monkeypatch.setenv("DECK_FEATURES", str(p))
    f, origin = deck.resolve_features()
    assert f["cards"] is False and f["visuals"] is True and origin == str(p)
    with pytest.raises(SystemExit):
        deck.resolve_features("visuals,colour")


def test_features_all_ticked_adds_summary_and_reports_gaps():
    md, rep = deck.apply_features(_FEAT_MD, dict.fromkeys(deck.FEATURES, True), "ru")
    s = deck.marp_slides(md)
    assert s[-1]["heading"] == "Итоги" and [t for _, t in s[-1]["items"]] == ["Первая мысль", "Вторая мысль"]
    assert rep == {"uncited": [3], "no_visual": [3], "summary_added": True}
    assert s[1]["images"] == ["fig/a.png"] and s[1]["cite"] == "Источник: Дюркгейм 1895"
    assert "Источник" not in " ".join(t for _, t in s[1]["items"])
    again, rep2 = deck.apply_features(md, dict.fromkeys(deck.FEATURES, True), "ru")
    assert not rep2["summary_added"] and again == md          # a deck with its summary gets no second one


def test_features_unticked_take_things_off():
    md, rep = deck.apply_features(_FEAT_MD, dict.fromkeys(deck.FEATURES, False), "ru")
    assert "говорю это" not in md and "Источник" not in md and "![" not in md and "Итоги" not in md
    assert "_class: lead" in md                                # directives stay
    assert rep == {"uncited": [], "no_visual": [], "summary_added": False}


def test_cards_written(tmp_path):
    n = deck.write_cards(_FEAT_MD, str(tmp_path), "Лекция", "ru")
    assert n == 2
    text = (tmp_path / "cards.md").read_text()
    assert "Слайд 2. Первая мысль" in text and "говорю это" in text and "Дюркгейм 1895" in text
    assert "<details>" in (tmp_path / "cards.html").read_text()


def test_pptx_places_picture_and_source(tmp_path):
    pytest.importorskip("pptx")
    from pptx import Presentation
    import base64
    (tmp_path / "fig").mkdir()
    png = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAIAAAABCAYAAAD0In+KAAAAEUlEQVR4nGP4z8DwHwyBDABr4QX7Z/ZG6wAAAABJRU5ErkJggg==")
    (tmp_path / "fig" / "a.png").write_bytes(png)
    assert deck._image_size(str(tmp_path / "fig" / "a.png")) == (2, 1)
    out = tmp_path / "d.pptx"
    assert deck.write_pptx(_FEAT_MD, str(out), base_dir=str(tmp_path), features=dict.fromkeys(deck.FEATURES, True))
    prs = Presentation(str(out))
    kinds = [sh.shape_type for sh in prs.slides[1].shapes]
    assert 13 in kinds                                         # MSO_SHAPE_TYPE.PICTURE
    assert any(sh.has_text_frame and sh.text_frame.text.startswith("Источник") for sh in prs.slides[1].shapes)
    assert "[image:" not in prs.slides[1].notes_slide.notes_text_frame.text
    out2 = tmp_path / "d2.pptx"
    deck.write_pptx(_FEAT_MD, str(out2), base_dir=str(tmp_path), features=dict.fromkeys(deck.FEATURES, False))
    prs2 = Presentation(str(out2))
    assert 13 not in [sh.shape_type for sh in prs2.slides[1].shapes]
    assert not prs2.slides[1].has_notes_slide or not prs2.slides[1].notes_slide.notes_text_frame.text


def test_render_copies_relative_pictures(tmp_path):
    src = tmp_path / "src"
    (src / "fig").mkdir(parents=True)
    (src / "fig" / "a.png").write_bytes(b"\x89PNG\r\n\x1a\n")
    (src / "deck.md").write_text(_FEAT_MD)
    r = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "deck", "make-deck.py"), str(src / "deck.md"),
                        "--out", str(tmp_path / "out"), "--slug", "d", "--draft-only"], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert (tmp_path / "out" / "d" / "fig" / "a.png").is_file()
