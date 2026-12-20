"""분석 작업 번호를 적기 전에 일꾼이 작업을 집는 차례(2026-12-20 마무리에서 지금 판으로 옮긴 고침).

무엇을 보나
- Session._submit_analysis 는 작업 줄(JobQueue)에 분석 작업을 넣고, submit 이 돌려준 작업 번호를 holder 에 적습니다.
  고치기 전에는 일꾼 스레드가 그보다 먼저 작업을 집으면, 작업 함수가 holder['id'] 를 잠금 밖에서 읽어
  KeyError('id') 로 끝났습니다. 화면에는 '처리 중에 뜻밖의 오류가 났습니다.'가 뜨고, 사진은 그 작업 번호를 쥔 채
  '분석 중'(busy)으로 남았습니다.
- 이 차례는 백업 가지(rda PR #403, 병합하지 않음)의 커밋 c0c2889 가 찾아 고쳤습니다. 그 가지의 시험은 7차 판의 API
  (info 의 'sync')를 쓰므로 그대로 옮기지 않고, 지금 판의 API(info 의 'busy'·'pending_job')로 다시 썼습니다.
- EagerQueue 는 진짜 JobQueue 그대로이고, submit 이 돌려주기 전에 일꾼이 작업을 집게 합니다(그 작업이 끝나거나
  EAGER_S 초가 지날 때까지 submit 이 기다림). 그래서 드물던 차례를 늘 만듭니다.

기대값의 출처
- 같은 차례가 아닐 때의 동작: 분석·축척 작업은 'done', 끝난 뒤 사진은 busy 가 아니고 pending_job 이 None,
  오류(error)가 없음. 결과 수치는 보지 않습니다(이 고침은 수치를 바꾸지 않음).
"""

import os
import threading

import numpy as np

from plantimg.api import write_image
from plantimg.app.jobs import JobQueue
from plantimg.app.session import Session

WAIT_S = 120.0


class EagerQueue(JobQueue):
    """submit 이 작업 번호를 돌려주기 전에 일꾼이 그 작업을 시작하게 하는 작업 줄."""

    EAGER_S = 0.5

    def submit(self, kind, work, image_id=None, steps=3):
        left = threading.Event()

        def eager(report):
            try:
                return work(report)
            finally:
                left.set()

        job_id = super().submit(kind, eager, image_id=image_id, steps=steps)
        left.wait(self.EAGER_S)
        return job_id


def _scene(path):
    """흰 바탕에 어두운 원 셋(분석이 물체를 찾을 만한 가장 작은 장면)."""
    img = np.full((220, 320, 3), 245, np.uint8)
    yy, xx = np.mgrid[0:220, 0:320]
    for cy, cx, r in ((60, 70, 22), (120, 170, 28), (160, 260, 18)):
        img[(yy - cy) ** 2 + (xx - cx) ** 2 <= r * r] = (60, 50, 40)
    write_image(path, img)


def test_작업_번호를_적기_전에_일꾼이_분석을_집어도_분석이_끝나고_사진이_분석_중으로_남지_않는다(tmp_path):
    folder = os.path.join(str(tmp_path), "사진 (합성)")
    os.makedirs(folder)
    path = os.path.join(folder, "가.png")
    _scene(path)
    q = EagerQueue()
    sess = Session(results_dir=os.path.join(str(tmp_path), "결과"), jobs=q,
                   app_info={"program": "plantimg", "version": "시험"}, memory_probe=lambda: None)
    try:
        pid = sess.open_paths(paths=[path])["added"][0]["id"]
        assert q.wait(sess.request_load(pid)["job_id"], timeout=WAIT_S)["status"] == "done"
        for _ in range(2):                                              # 첫 분석과 다시 분석
            out = sess.request_analysis(pid, {"base_version": sess.info(pid)["version"]})
            view = q.wait(out["job_id"], timeout=WAIT_S)
            assert view["status"] == "done", view
            info = sess.info(pid)
            assert info["busy"] is False and info["pending_job"] is None, info
            assert info["error"] is None and info["analyzed"] is True, info
        out = sess.set_scale(pid, {"base_version": sess.info(pid)["version"], "method": "dpi", "dpi": 300})
        assert out["job_id"] is not None                                # 분석한 뒤의 축척은 같은 길(_submit_analysis)
        view = q.wait(out["job_id"], timeout=WAIT_S)
        assert view["status"] == "done", view
        info = sess.info(pid)
        assert info["busy"] is False and info["pending_job"] is None, info
        assert info["scale"]["dpi"] == 300, info["scale"]
    finally:
        sess.close()
