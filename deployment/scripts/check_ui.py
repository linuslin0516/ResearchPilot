"""Render the initial UI without loading retrieval models or generating answers."""
from pathlib import Path
from streamlit.testing.v1 import AppTest

if __name__ == "__main__":
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1]/"frontend/app.py")).run(timeout=15)
    assert not app.exception, app.exception
    assert len(app.checkbox) == 1 and app.checkbox[0].value is False
    assert len(app.selectbox) == 0
    print("UI initialized; abstract dense off; only the Group A pipeline is exposed.")
