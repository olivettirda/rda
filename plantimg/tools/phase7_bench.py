"""Phase 7 명령줄 일괄 처리의 시간·메모리 재기(DESIGN_P7 8장). 시험이 아닙니다.

    python tools/phase7_bench.py <작업 폴더> [--sizes 240x320,1200x1600] [--n 100] [--keep]

크기마다 합성 사진 폴더(tools/phase7_scenes.make_folder, 낟알 6개, 600 dpi)를 만들고
`python -m plantimg.batch <폴더> --recipe seed_shape --out <작업 폴더>/<크기>/결과` 를 돌립니다.
잴 때마다 작은 감싸기 프로세스를 새로 띄워 그 자식(명령줄)의 최대 RSS(RUSAGE_CHILDREN)와 걸린 시간을 잽니다
(바로 부르는 프로세스의 RUSAGE_CHILDREN 에는 앞서 돈 자식의 최댓값이 섞이기 때문, 설계 8장).
분석·내보내기 시간은 명령줄 콘솔 줄(사진마다 'N.N초')과 전체 시간으로 나눠 적습니다.
결과 표는 <작업 폴더>/bench.json 과 표준 출력에 냅니다. Linux 에서만 잽니다(resource 모듈).
"""

import argparse
import json
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

WRAPPER = ("import resource,subprocess,sys,time; t=time.perf_counter(); "
           "r=subprocess.run(sys.argv[1:], stdout=subprocess.PIPE, stderr=subprocess.STDOUT); "
           "sys.stdout.buffer.write(r.stdout); "
           "print('BENCH', r.returncode, round(time.perf_counter()-t,2), "
           "resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss//1024)")
LINE = re.compile(r"^\[\s*\d+/\d+\] .*  분석함 · 물체 (\d+)개 · ([0-9.]+)초$")


def measure(folder, out, recipe="seed_shape"):
    """감싸기 프로세스로 명령줄 한 번을 재고 {'rc','seconds','max_rss_mb','analysis_s','photos','text'} 를 돌려줍니다."""
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    cmd = [sys.executable, "-c", WRAPPER, sys.executable, "-m", "plantimg.batch", folder, "--recipe", recipe,
           "--out", out]
    p = subprocess.run(cmd, cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    text = p.stdout.decode("utf-8", errors="replace")
    last = [ln for ln in text.splitlines() if ln.startswith("BENCH ")][-1].split()
    per = [float(m.group(2)) for m in (LINE.match(ln) for ln in text.splitlines()) if m]
    return {"rc": int(last[1]), "seconds": float(last[2]), "max_rss_mb": int(last[3]), "analysis_s": round(sum(per), 2),
            "photos": len(per), "text": text}


def measure_inprocess(folder, out, recipe="seed_shape"):
    """같은 폴더를 세션 함수(Session._start_batch, request_export)로 바로 불러 열기·분석·내보내기 시간을 나눠 잽니다.
    명령줄의 콘솔 줄은 장당 시간을 0.1초 단위로만 적으므로 나눈 시간은 이것으로 적습니다."""
    if ROOT not in sys.path:
        sys.path.insert(0, ROOT)
    from plantimg.app.jobs import JobQueue
    from plantimg.app.session import Session
    s = Session(results_dir=out, jobs=JobQueue(), part_recipes=True)
    try:
        t0 = time.perf_counter()
        s.open_paths(paths=[folder])
        t1 = time.perf_counter()
        ids = list(s.images)
        template = s.batch_template_for(recipe)
        bid = s._start_batch({i: template for i in ids}, ids)["batch_id"]
        view = s.wait_batch(bid)
        t2 = time.perf_counter()
        analyzed = view["batch"]["analyzed_ids"]
        job = s.request_export(image_ids=analyzed)["job_id"]
        ex = s.jobs.wait(job)
        t3 = time.perf_counter()
        return {"open_s": round(t1 - t0, 2), "analysis_s": round(t2 - t1, 2), "export_s": round(t3 - t2, 2),
                "analyzed": len(analyzed), "export_status": ex["status"]}
    finally:
        s.close()


def main(argv=None):
    ap = argparse.ArgumentParser(description="Phase 7 명령줄 일괄 처리 시간·메모리 재기")
    ap.add_argument("work")
    ap.add_argument("--sizes", default="240x320")
    ap.add_argument("--n", type=int, default=100)
    ap.add_argument("--extras", action="store_true", help="깨진 사진 둘·빈 사진·메모를 함께 둠")
    args = ap.parse_args(argv)
    import phase7_scenes
    rows = []
    for spec in args.sizes.split(","):
        h, w = (int(v) for v in spec.lower().split("x"))
        base = os.path.join(args.work, "%dx%d" % (h, w))
        t = time.perf_counter()
        info = phase7_scenes.make_folder(base, n=args.n, size=(h, w), extras=args.extras)
        made = time.perf_counter() - t
        out = os.path.join(base, "결과")
        r = measure(info["folder"], out)
        with open(os.path.join(base, "콘솔.txt"), "w", encoding="utf-8") as f:
            f.write(r.pop("text"))
        r.pop("analysis_s")
        row = dict(size="%d×%d" % (w, h), n=args.n, recipe="seed_shape", make_s=round(made, 1), **r)
        row.update(measure_inprocess(info["folder"], os.path.join(base, "결과 (세션 직접)")))
        row["analysis_per_photo_s"] = round(row["analysis_s"] / max(1, row["analyzed"]), 3)
        rows.append(row)
        print("%(size)s %(n)d장 %(recipe)s 명령줄: 종료 %(rc)d, 전체 %(seconds).1f s, 최대 RSS %(max_rss_mb)d MB | "
              "세션 직접: 열기 %(open_s).2f s, 분석 %(analysis_s).2f s(장당 %(analysis_per_photo_s).3f s), "
              "내보내기 %(export_s).2f s" % row)
    with open(os.path.join(args.work, "bench.json"), "w", encoding="utf-8") as f:
        json.dump(rows, f, ensure_ascii=False, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
