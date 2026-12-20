#!/bin/bash
# 설계 N v2 의 작은 모형 전체를 하나씩 차례로 돌립니다(한 번에 프로세스 하나, 묶음마다 170초 한도).
# 2026-12-18 의 runall.sh(임시 폴더 p20/designN/model_v2)와 같은 묶음·같은 인자입니다.
# 다른 점(2026-12-20): 임시 폴더의 절대 경로 대신 이 스크립트가 있는 폴더에서 run.js 를 돌리고,
# 출력은 이 폴더가 아니라 결과 폴더에 씁니다(저장소 안에 결과 파일이 생기지 않게).
#
# 쓰는 법: bash tools/order_model_N/run_all.sh [결과 폴더]
#   결과 폴더를 주지 않으면 새 임시 폴더를 만들어 씁니다. 마지막 줄에 결과 폴더를 알려 드립니다.
#   결과 폴더 안의 out_*.txt·time_*.txt·all_base.txt·runall.log 는 지우고 새로 씁니다.
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)" || exit 1
if [ -n "$1" ]; then
  mkdir -p "$1" || exit 1
  OUT="$(cd "$1" && pwd)" || exit 1
else
  OUT="$(mktemp -d "${TMPDIR:-/tmp}/order_model_N.XXXXXX")" || exit 1
fi
cd "$DIR" || exit 1
N="nice -n 19 node --max-old-space-size=1500 run.js"
rm -f "$OUT"/out_*.txt "$OUT"/time_*.txt "$OUT"/all_base.txt "$OUT"/runall.log
for g in g1 g2 g3 g4 g5 g6 g7 g9 g11; do ( time timeout 170 $N base $g > "$OUT/out_$g.txt" ) 2> "$OUT/time_$g.txt"; echo "$g rc=$?" >> "$OUT/runall.log"; done
( time timeout 170 $N base g8 R0,R1,F0,F1,R0p,F0p > "$OUT/out_g8.txt" ) 2> "$OUT/time_g8.txt"; echo "g8 rc=$?" >> "$OUT/runall.log"
( export IDS3=1; time timeout 170 $N base g10 R0,R1,F0 > "$OUT/out_g10.txt" ) 2> "$OUT/time_g10.txt"; echo "g10 rc=$?" >> "$OUT/runall.log"
( time timeout 170 $N eye > "$OUT/out_eye.txt" ) 2> "$OUT/time_eye.txt"; echo "eye rc=$?" >> "$OUT/runall.log"
( time timeout 170 $N evict k3a,k8a,r604,n_an_fail,n_focus,n_sort,k8c,m_selreply > "$OUT/out_evict1.txt" ) 2> "$OUT/time_evict1.txt"; echo "evict1 rc=$?" >> "$OUT/runall.log"
( time timeout 170 $N evict n_flaky,n_touch,k7b,m_export,k4c,v_incl,x_order,v_sort_undo > "$OUT/out_evict2.txt" ) 2> "$OUT/time_evict2.txt"; echo "evict2 rc=$?" >> "$OUT/runall.log"
( time timeout 170 $N mut > "$OUT/out_mut.txt" ) 2> "$OUT/time_mut.txt"; echo "mut rc=$?" >> "$OUT/runall.log"
( time timeout 170 $N mut2 > "$OUT/out_mut2.txt" ) 2> "$OUT/time_mut2.txt"; echo "mut2 rc=$?" >> "$OUT/runall.log"
( export IDS3=1; time timeout 170 $N one x_nb,x_nb_dlg R0,F0 neighborNext > "$OUT/out_mut3.txt" ) 2> "$OUT/time_mut3.txt"; echo "mut3 rc=$?" >> "$OUT/runall.log"
( cd "$OUT" && cat out_g1.txt out_g2.txt out_g3.txt out_g4.txt out_g5.txt out_g6.txt out_g7.txt out_g8.txt out_g9.txt out_g10.txt out_g11.txt out_eye.txt out_evict1.txt out_evict2.txt > all_base.txt )
echo done >> "$OUT/runall.log"
echo "결과 폴더: $OUT"
