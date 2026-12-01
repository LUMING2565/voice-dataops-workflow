from pathlib import Path
from streamlit.testing.v1 import AppTest

def test_report_rerun_is_session_safe():
    at=AppTest.from_file(Path(__file__).resolve().parents[1] / 'app.py', default_timeout=30).run()
    at.sidebar.radio[0].set_value('数据交付报告').run()
    assert not at.exception
    at.run()
    assert not at.exception
