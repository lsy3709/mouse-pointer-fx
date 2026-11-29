"""빌드 검증용 자체 점검(--selftest) 테스트.

exe 로 묶은 뒤 `MousePointerFX.exe --selftest 결과파일` 로 같은 점검을 돌린다.
여기서는 소스 상태에서 점검이 통과하는지, 실패를 제대로 잡아내는지 확인한다.
"""
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

EXPECTED_STEPS = ("모듈", "Qt", "그리기", "한글 조합", "오버레이", "설정 창",
                  "트레이 아이콘", "입력 후킹", "Win32")


def test_selftest_all_steps_pass(tmp_path):
    from mousepointerfx.selftest import run_selftest
    out = tmp_path / "selftest.txt"
    rc = run_selftest(str(out))
    text = out.read_text(encoding="utf-8")
    assert rc == 0, text
    assert "FAIL" not in text
    for name in EXPECTED_STEPS:
        assert name in text, f"'{name}' 점검이 빠짐\n{text}"


def test_selftest_reports_failure(tmp_path, monkeypatch):
    """한 단계가 실패하면 종료 코드 1 과 FAIL 표시가 남아야 한다(점검이 허울이 아닌지)."""
    from mousepointerfx import selftest

    def boom():
        raise RuntimeError("일부러 낸 실패")

    monkeypatch.setattr(selftest, "_check_hangul", boom)
    out = tmp_path / "selftest.txt"
    rc = selftest.run_selftest(str(out))
    text = out.read_text(encoding="utf-8")
    assert rc == 1
    assert "FAIL 한글 조합" in text
    assert "일부러 낸 실패" in text
