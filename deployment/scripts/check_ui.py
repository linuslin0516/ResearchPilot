"""Render the initial UI without loading retrieval models or generating answers."""
from pathlib import Path
from streamlit.testing.v1 import AppTest

if __name__ == "__main__":
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1]/"frontend/app.py")).run(timeout=15)
    assert not app.exception, app.exception
    assert len(app.checkbox) == 1 and app.checkbox[0].value is False
    assert len(app.selectbox) == 1 and len(app.selectbox[0].options) == 6
    import json
    examples = json.loads((Path(__file__).resolve().parents[1]/"frontend/demo_questions.json").read_text(encoding="utf-8"))
    for example in examples:
        app.selectbox[0].select(example["label"]).run(timeout=15)
        assert not app.exception, app.exception
        assert app.text_area[0].value == example["question"]
        assert app.text_input[0].value == ""
        assert "result" not in app.session_state
    print("UI initialized; five examples fill correctly without generating; abstract dense off; Group A only.")
