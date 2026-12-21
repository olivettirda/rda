"""무거운 작업(사진 읽기·분석·내보내기)을 한 번에 하나만 돌리는 작업 줄(docs/PHASE4_PLAN.md 3장·5장 '오래 걸리는 계산').

서버는 작업 번호를 바로 돌려주고, 화면은 0.3초마다 GET /api/jobs/<번호> 로 진행 상태를 묻습니다.
- 작업은 들어온 순서대로 일꾼 스레드 하나가 돌립니다. 그래서 큰 사진 두 장을 동시에 읽거나 분석하지 않습니다.
- 중간 멈추기는 없습니다(analyze_image 안에서 안전하게 끊을 수 없음). 대신 아직 시작하지 않은 작업이나 끝난 결과가
  더 새 요청에 밀렸으면 'superseded'(밀림)로 끝냅니다(설정을 빨리 여러 번 바꾸면 마지막 것만 계산, 계획 4장).
- 작업 함수는 work(report) 꼴입니다. report(step, text) 로 '3단계 중 2단계' 같은 진행을 알립니다.
  돌려준 값이 작업 결과(JSON 으로 쓸 수 있는 dict)가 됩니다.

오류
- 작업 함수가 JobError 를 내면 그 code·message·advice 를 그대로 화면에 보냅니다.
- MemoryError 는 계획 2.2 의 문구('메모리가 모자라 분석하지 못했습니다.' + '다른 프로그램을 닫고 다시 분석해
  주십시오.')를 씁니다. 읽기·내보내기 작업은 그 작업에 맞는 동사로 바꿔 씁니다. OpenCV 가 메모리를 얻지 못해 낸
  cv2.error(code -4, StsNoMem)와 그 글이 든 오류도 메모리 부족으로 봅니다(is_memory_error, 검증 SEC-04).
- 그 밖의 예외는 'internal' 입니다. 예외의 종류와 글을 'detail' 에 넣고 콘솔에는 쓰지 않습니다(콘솔에는 시작·끝
  안내만, 계획 11장).
"""

import collections
import itertools
import threading
import time

__all__ = [
    "JobError",
    "Superseded",
    "JobQueue",
    "MEMORY_TEXT",
    "INTERNAL_MESSAGE",
    "INTERNAL_ADVICE",
    "STEP_TEXT",
    "KEEP_JOBS",
    "is_memory_error",
    "describe_error",
    "SUPERSEDED_ERROR_TEXT",
]

KEEP_JOBS = 200                   # 끝난 작업을 이만큼만 기억합니다(오래된 것부터 지움).

# 작업 종류 → (무엇이 안 됐는지, 할 일). MemoryError 일 때 씁니다(계획 2.2 의 분석 문구가 기본).
MEMORY_TEXT = {
    "analyze": ("메모리가 모자라 분석하지 못했습니다.", "다른 프로그램을 닫고 다시 분석해 주십시오."),
    "load": ("메모리가 모자라 사진을 읽지 못했습니다.", "다른 프로그램을 닫고 사진을 다시 눌러 주십시오."),
    "export": ("메모리가 모자라 내보내지 못했습니다.", "다른 프로그램을 닫고 다시 내보내 주십시오."),
}
INTERNAL_MESSAGE = "처리 중에 뜻밖의 오류가 났습니다."
INTERNAL_ADVICE = "화면을 새로 고친 뒤 다시 해 주십시오."

# 서버 단계(계획 2.2): 1 읽기, 2 analyze_image, 3 윤곽 만들기. 화면 글은 '3단계 중 N단계: <글>(초)' 꼴로 만듭니다.
STEP_TEXT = {
    1: "사진을 읽고 있습니다",
    2: "물체를 나누고 있습니다",
    3: "윤곽을 만들고 있습니다",
}


# OpenCV 의 메모리 부족 오류 번호(cv2.Error.StsNoMem)와 그 오류 글에 드는 표시
CV_NO_MEMORY_CODE = -4
CV_NO_MEMORY_TEXT = "(-4:Insufficient memory)"


def is_memory_error(exc):
    """exc 가 메모리 부족이면 True 입니다.

    MemoryError, OpenCV 의 cv2.error 가운데 code 가 -4(StsNoMem)인 것, 그리고 그 오류 글('(-4:Insufficient memory)')이
    든 오류(plantimg.io 는 cv2.error 를 이 글이 든 ImageReadError 로 바꿔 냄)를 메모리 부족으로 봅니다.
    원인(__cause__, __context__)도 다섯 단계까지 봅니다. cv2 를 불러오지 않고 모듈 이름과 code 로 알아봅니다.
    """
    seen = 0
    while exc is not None and seen < 5:
        if isinstance(exc, MemoryError):
            return True
        if type(exc).__module__ == "cv2" and getattr(exc, "code", None) == CV_NO_MEMORY_CODE:
            return True
        if CV_NO_MEMORY_TEXT in str(exc):
            return True
        exc = exc.__cause__ or exc.__context__
        seen += 1
    return False


class JobError(Exception):
    """작업이 할 일을 하지 못했을 때 냅니다. 화면에 그대로 보일 글을 담습니다(code, message, advice, names, detail).

    extra 는 오류 dict 에 더할 값(예: 내보내기 'same_name' 의 'folders')입니다. 같은 이름의 키는 덮어쓰지 않습니다.
    """

    def __init__(self, code, message, advice, names=(), detail="", extra=None):
        super().__init__("%s %s" % (message, advice))
        self.code = code
        self.message = message
        self.advice = advice
        self.names = list(names)
        self.detail = detail
        self.extra = dict(extra or {})

    def as_dict(self):
        out = {"code": self.code, "message": self.message, "advice": self.advice}
        if self.names:
            out["names"] = list(self.names)
        if self.detail:
            out["detail"] = self.detail
        for k, v in self.extra.items():
            out.setdefault(k, v)
        return out


class Superseded(Exception):
    """더 새 요청에 밀려 이 작업의 결과를 쓰지 않을 때 작업 함수가 냅니다. 오류가 아닙니다."""


# 일괄(모두 분석)에서 밀린 사진 작업을 실패로 적을 때의 글(DESIGN_P7 2.5). 일괄 중에는 다른 분석을 받지 않으므로
# 보통 생기지 않습니다.
SUPERSEDED_ERROR_TEXT = ("더 새 요청이 있어 이 사진은 분석하지 않았습니다.", "모두 분석을 다시 해 주십시오.")


def _memory_error_dict(kind):
    message, advice = MEMORY_TEXT.get(kind, MEMORY_TEXT["analyze"])
    return {"code": "memory", "message": message, "advice": advice}


def describe_error(kind, exc):
    """작업 함수가 낸 예외 → 화면에 보낼 오류 dict({'code','message','advice',('names','detail',…)}).

    JobQueue 의 작업 줄이 작업 오류를 적을 때 쓰는 규칙 그대로입니다(DESIGN_P7 2.5, 작업 줄도 이 함수를 씁니다).
    - JobError: 그 code·message·advice(와 names·detail·extra)
    - MemoryError: MEMORY_TEXT[kind] 의 글(code 'memory')
    - OpenCV 의 메모리 부족(is_memory_error): 같은 글 + detail
    - Superseded: code 'superseded'(일괄의 사진 작업을 실패로 적을 때만 씀. 작업 줄은 이것을 오류로 보지 않습니다)
    - 그 밖: code 'internal', 예외의 종류와 글을 detail 에
    """
    if isinstance(exc, Superseded):
        message, advice = SUPERSEDED_ERROR_TEXT
        return {"code": "superseded", "message": message, "advice": advice}
    if isinstance(exc, JobError):
        return exc.as_dict()
    if isinstance(exc, MemoryError):
        return _memory_error_dict(kind)
    if is_memory_error(exc):            # OpenCV 의 메모리 부족(cv2.error code -4)
        error = _memory_error_dict(kind)
        error["detail"] = "%s: %s" % (type(exc).__name__, exc)
        return error
    return {"code": "internal", "message": INTERNAL_MESSAGE, "advice": INTERNAL_ADVICE,
            "detail": "%s: %s" % (type(exc).__name__, exc)}


class _Job:
    __slots__ = ("id", "kind", "image_id", "status", "step", "steps", "text", "created", "started", "finished",
                 "result", "error", "work")

    def __init__(self, job_id, kind, image_id, steps, work):
        self.id = job_id
        self.kind = kind
        self.image_id = image_id
        self.status = "queued"
        self.step = 0
        self.steps = steps
        self.text = "차례를 기다리고 있습니다"
        self.created = time.monotonic()
        self.started = None
        self.finished = None
        self.result = None
        self.error = None
        self.work = work


class JobQueue:
    """작업 줄. 일꾼 스레드 하나가 작업을 차례로 돌립니다.

    submit(kind, work, image_id=None, steps=3) -> 작업 번호(str, 'j1', 'j2', …)
        kind  : 'load', 'analyze', 'export' 등(MemoryError 문구와 기록에 씀)
        work  : work(report) -> dict. report(step, text) 로 진행을 알립니다(text 가 None 이면 STEP_TEXT[step]).
    get(job_id) -> dict 또는 None(모르는 번호):
        {'id', 'kind', 'image_id', 'status'('queued'|'running'|'done'|'error'|'superseded'),
         'step', 'steps', 'text', 'progress_text'('3단계 중 2단계: 물체를 나누고 있습니다(12초)'),
         'elapsed_s'(시작부터 지금 또는 끝까지의 초, 시작 전이면 0.0), 'result'(done 일 때), 'error'(error 일 때:
         {'code', 'message', 'advice', ('names', 'detail')})}
    wait(job_id, timeout=None) -> get() 과 같은 dict(끝날 때까지 기다림. 시험과 도구용)
    busy() -> 돌고 있거나 기다리는 작업이 있으면 True
    active_for(image_id) -> 그 사진의 작업이 돌고 있거나 기다리면 True(목록에서 빼기를 막을 때 씁니다)
    close() : 일꾼을 멈춥니다(남은 작업은 돌리지 않음).
    """

    def __init__(self, keep=KEEP_JOBS):
        self._lock = threading.Lock()
        self._cond = threading.Condition(self._lock)
        self._jobs = collections.OrderedDict()
        self._queue = collections.deque()
        self._ids = itertools.count(1)
        self._keep = int(keep)
        self._closed = False
        self._thread = threading.Thread(target=self._run, name="plantimg-jobs", daemon=True)
        self._thread.start()

    # -- 넣기와 보기 ----------------------------------------------------------

    def submit(self, kind, work, image_id=None, steps=3):
        if not callable(work):
            raise ValueError("work 는 함수여야 합니다.")
        with self._cond:
            if self._closed:
                raise RuntimeError("작업 줄이 닫혔습니다.")
            job = _Job("j%d" % next(self._ids), str(kind), image_id, int(steps), work)
            self._jobs[job.id] = job
            self._queue.append(job)
            self._trim()
            self._cond.notify_all()
            return job.id

    def get(self, job_id):
        with self._lock:
            job = self._jobs.get(job_id)
            return None if job is None else self._view(job)

    def wait(self, job_id, timeout=None):
        end = None if timeout is None else time.monotonic() + timeout
        with self._cond:
            while True:
                job = self._jobs.get(job_id)
                if job is None:
                    return None
                if job.status in ("done", "error", "superseded"):
                    return self._view(job)
                left = None if end is None else end - time.monotonic()
                if left is not None and left <= 0:
                    return self._view(job)
                self._cond.wait(left if left is not None else 1.0)

    def busy(self):
        """돌고 있거나 기다리는 작업이 있으면 True."""
        with self._lock:
            return any(j.status in ("queued", "running") for j in self._jobs.values())

    def active_for(self, image_id):
        """그 사진의 작업(submit 의 image_id 가 같은 것) 가운데 돌고 있거나 기다리는 것이 있으면 True."""
        with self._lock:
            return any(j.image_id == image_id and j.status in ("queued", "running") for j in self._jobs.values())

    def close(self):
        with self._cond:
            self._closed = True
            self._cond.notify_all()

    # -- 안쪽 ----------------------------------------------------------------

    def _trim(self):
        done = [k for k, j in self._jobs.items() if j.status in ("done", "error", "superseded")]
        extra = len(self._jobs) - self._keep
        for k in done[:max(0, extra)]:
            del self._jobs[k]

    @staticmethod
    def _elapsed(job):
        if job.started is None:
            return 0.0
        end = job.finished if job.finished is not None else time.monotonic()
        return round(end - job.started, 3)

    def _view(self, job):
        elapsed = self._elapsed(job)
        out = {
            "id": job.id,
            "kind": job.kind,
            "image_id": job.image_id,
            "status": job.status,
            "step": job.step,
            "steps": job.steps,
            "text": job.text,
            "progress_text": self._progress_text(job, elapsed),
            "elapsed_s": elapsed,
        }
        if job.status == "done":
            out["result"] = job.result
        elif job.status == "error":
            out["error"] = dict(job.error)
        return out

    @staticmethod
    def _progress_text(job, elapsed):
        if job.status == "queued":
            return job.text
        if job.step and job.steps:
            return "%d단계 중 %d단계: %s(%d초)" % (job.steps, job.step, job.text, int(elapsed))
        return "%s(%d초)" % (job.text, int(elapsed))

    def _report_for(self, job):
        def report(step, text=None):
            with self._lock:
                job.step = int(step)
                job.text = text if text is not None else STEP_TEXT.get(int(step), job.text)
        return report

    @staticmethod
    def _memory_error(kind):
        return _memory_error_dict(kind)

    def _run(self):
        while True:
            with self._cond:
                while not self._queue and not self._closed:
                    self._cond.wait()
                if self._closed:
                    return
                job = self._queue.popleft()
                job.status = "running"
                job.started = time.monotonic()
                job.text = "시작했습니다"
            status, result, error = "done", None, None
            try:
                result = job.work(self._report_for(job))
            except Superseded:
                status = "superseded"
            except Exception as e:          # 뜻밖의 오류도 작업 줄을 멈추지 않게 받습니다(MemoryError 도 여기로 옴)
                status, error = "error", describe_error(job.kind, e)
            with self._cond:
                job.status = status
                job.result = result
                job.error = error
                job.finished = time.monotonic()
                if status == "superseded":
                    job.text = "더 새 요청이 있어 이 결과는 쓰지 않았습니다"
                elif status == "done":
                    job.text = "끝났습니다"
                job.work = None
                self._trim()
                self._cond.notify_all()
