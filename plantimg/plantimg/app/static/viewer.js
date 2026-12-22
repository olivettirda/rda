/* 사진 보기: 타일 사진 위에 물체 윤곽과 번호를 겹쳐 그립니다(docs/PHASE4_PLAN.md 2.4·3장, docs/DESIGN.md 2.4).

   이 파일은 전역 window.PlantimgViewer 하나만 만듭니다. Node 에서 require 하면 DOM 없이 쓸 수 있는 순수 함수만 내놓습니다
   (tests/unit/test_app_viewer_js.py 가 그렇게 씁니다).

   좌표 약속(plantimg/app/viewer.py 머리글과 같음)
   - 원본 픽셀 (열 c, 행 r) 은 [c, c+1) × [r, r+1) 입니다. 윤곽 꼭짓점은 픽셀 모서리의 정수 좌표이고,
     번호 자리(anchor)는 픽셀 중심(c + 0.5, r + 0.5)입니다.
   - 화면 좌표(CSS px) = (사진 좌표 − 보이는 왼쪽 위) × 배율. 배율 1.0 은 사진 1픽셀이 CSS 1 px 인 100 % 입니다.
   - 타일 단계 L 의 픽셀 x 는 원본의 [x·scale_x, (x+1)·scale_x) 입니다. 2^L 이 아니라 사진 정보의 scale_x·scale_y 를
     씁니다(홀수 크기를 올림한 단계에서 어긋나지 않게).

   그리는 방법
   - 층은 둘입니다. 아래 캔버스에 타일을, 위 캔버스에 윤곽·번호·점을 그립니다. 두 캔버스의 크기는 기기 픽셀
     (devicePixelRatio)에 맞추고, 보이는 왼쪽 위를 기기 픽셀 정수에 맞춰 두 층이 같은 자리에 놓이게 합니다.
   - 타일은 <img>(Image)로 받아 캔버스에 그립니다. 이웃 타일의 경계를 같은 기기 픽셀로 반올림하므로 틈이 생기지
     않습니다. 새 단계의 타일이 올 때까지 가장 거친 단계와 앞 단계의 그림을 밑에 깝니다.
   - 색은 이 파일에 적지 않습니다. tokens.css 의 --photo-* 토큰을 getComputedStyle 로 읽습니다.
   - 그리기는 requestAnimationFrame 으로 한 번에 모읍니다. 보이는 물체만 그리고, 배율 1 미만에서는 화면 1 px 안의
     꼭짓점을 건너뛴 윤곽을 그립니다.

   결과 수치에는 손대지 않습니다. 이 파일은 그리기만 합니다. */
(function () {
  'use strict';

  var TILE_SIZE = 512;          // 서버 TILE_SIZE 와 같음(사진 정보의 tile_size 가 있으면 그 값을 씁니다)
  var MAX_ZOOM = 8;             // 800 %
  var PIXEL_ZOOM = 2;           // 200 % 를 넘으면 픽셀을 흐리지 않습니다
  var FIT_PAD = 16;             // 맞춤일 때 사진 둘레에 두는 여백(CSS px)
  var MAX_LOD = 12;
  var ANIMATION_MS = 160;       // DESIGN 4장: 움직임은 150~200 ms
  var MAGIC = [80, 76, 79, 49]; // 'PLO1'
  var I16_ESCAPE = -32768;
  var I32_MIN = -2147483648;
  var I32_MAX = 2147483647;

  // 키보드·두 번 누르기의 확대 단계. ImageJ 1.54p 의 ij/gui/ImageCanvas.java zoomLevels 에서 800 % 까지를 옮겼습니다.
  var ZOOM_STEPS = [1 / 72, 1 / 48, 1 / 32, 1 / 24, 1 / 16, 1 / 12, 1 / 8, 1 / 6, 1 / 4, 1 / 3, 1 / 2, 0.75, 1, 1.5,
    2, 3, 4, 6, 8];

  // ---------------------------------------------------------------------------
  // 순수 함수(DOM 없이 씀)
  // ---------------------------------------------------------------------------

  /* 윤곽 2진 꼴 PLO1 을 풉니다. plantimg.app.viewer.decode_outlines 와 같은 결과입니다.
     받는 것: ArrayBuffer 또는 그 위의 뷰(Uint8Array, Node 의 Buffer).
     돌려주는 것: Map<번호, {xs: Int32Array, ys: Int32Array}>. 번호가 작은 것부터 들어 있습니다.
     틀린 자료(머리가 다름, 중간에 끊김, 끝에 남는 바이트, 꼭짓점 수 0, 좌표가 i32 밖)는 Error 를 던집니다. */
  function decodeOutlines(data) {
    var view;
    if (data instanceof ArrayBuffer) {
      view = new DataView(data);
    } else if (ArrayBuffer.isView(data)) {
      view = new DataView(data.buffer, data.byteOffset, data.byteLength);
    } else {
      throw new TypeError('윤곽 자료는 ArrayBuffer 여야 합니다.');
    }
    var size = view.byteLength;
    var i;
    if (size < 8) throw new Error("윤곽 자료의 머리가 'PLO1' 이 아닙니다.");
    for (i = 0; i < 4; i++) {
      if (view.getUint8(i) !== MAGIC[i]) throw new Error("윤곽 자료의 머리가 'PLO1' 이 아닙니다.");
    }
    var count = view.getUint32(4, true);
    var off = 8;
    var out = new Map();
    for (i = 0; i < count; i++) {
      if (off + 16 > size) throw new Error('윤곽 자료가 중간에 끊겼습니다(물체 머리).');
      var label = view.getUint32(off, true);
      var n = view.getUint32(off + 4, true);
      var x = view.getInt32(off + 8, true);
      var y = view.getInt32(off + 12, true);
      off += 16;
      if (n < 1) throw new Error('물체 ' + label + ' 의 꼭짓점 수가 0 입니다.');
      // 꼭짓점 하나는 적어도 4바이트입니다. 남은 바이트로 담을 수 없는 수라면 끊긴 자료입니다(큰 배열을 잡기 전에 봅니다).
      if (n - 1 > (size - off) / 4) throw new Error('윤곽 자료가 중간에 끊겼습니다(물체 ' + label + ' 의 걸음).');
      var xs = new Int32Array(n);
      var ys = new Int32Array(n);
      xs[0] = x;
      ys[0] = y;
      for (var k = 1; k < n; k++) {
        if (off + 4 > size) throw new Error('윤곽 자료가 중간에 끊겼습니다(물체 ' + label + ' 의 걸음).');
        var a = view.getInt16(off, true);
        if (a === I16_ESCAPE) {
          if (off + 12 > size) throw new Error('윤곽 자료가 중간에 끊겼습니다(물체 ' + label + ' 의 넓은 걸음).');
          x = view.getInt32(off + 4, true);
          y = view.getInt32(off + 8, true);
          off += 12;
        } else {
          x += a;
          y += view.getInt16(off + 2, true);
          off += 4;
        }
        if (x < I32_MIN || x > I32_MAX || y < I32_MIN || y > I32_MAX) {
          throw new Error('물체 ' + label + ' 의 좌표가 i32 범위를 넘습니다.');
        }
        xs[k] = x;
        ys[k] = y;
      }
      out.set(label, { xs: xs, ys: ys });
    }
    if (off !== size) throw new Error('윤곽 자료 끝에 남는 바이트가 ' + (size - off) + ' 개 있습니다.');
    return out;
  }

  /* 지금 배율과 기기 배율에 맞는 타일 단계(levels 의 순번)를 고릅니다.
     단계 픽셀 하나가 기기 픽셀 하나보다 크지 않은(늘려서 흐려지지 않는) 단계 가운데 가장 거친 단계입니다.
     그런 단계가 없으면(100 % 넘게 확대) 단계 0(원본)입니다. 단계의 크기는 2^L 이 아니라 scale_x·scale_y 로 봅니다. */
  function chooseLevel(levels, zoom, dpr) {
    var limit = 1 / (zoom * (dpr || 1));
    var best = 0;
    for (var i = 0; i < levels.length; i++) {
      var s = Math.max(levels[i].scale_x, levels[i].scale_y);
      if (s <= limit * (1 + 1e-9)) best = i;
    }
    return best;
  }

  /* 단계 픽셀 좌표 → 원본 좌표. [x·scale_x, y·scale_y] */
  function levelToImage(level, lx, ly) {
    return [lx * level.scale_x, ly * level.scale_y];
  }

  /* 타일 (tx, ty) 가 덮는 원본 좌표의 사각형 {x, y, w, h} 와 타일의 픽셀 크기 {pw, ph}.
     오른쪽·아래 가장자리 타일은 남은 만큼만 있습니다. */
  function tileRect(level, tx, ty) {
    var ts = level.tile_size || TILE_SIZE;
    var px = tx * ts;
    var py = ty * ts;
    var pw = Math.min(ts, level.width - px);
    var ph = Math.min(ts, level.height - py);
    return { x: px * level.scale_x, y: py * level.scale_y, w: pw * level.scale_x, h: ph * level.scale_y, pw: pw, ph: ph };
  }

  /* 원본 좌표의 사각형 [x0, x1) × [y0, y1) 에 걸치는 타일 목록 [{tx, ty}]. 사진 밖이면 빈 목록입니다. */
  function visibleTiles(level, x0, y0, x1, y1) {
    var ts = level.tile_size || TILE_SIZE;
    var cols = level.cols || Math.ceil(level.width / ts);
    var rows = level.rows || Math.ceil(level.height / ts);
    var cw = ts * level.scale_x;
    var ch = ts * level.scale_y;
    var ax0 = Math.max(0, x0);                                 // 사진 안으로 자릅니다
    var ay0 = Math.max(0, y0);
    var ax1 = Math.min(level.width * level.scale_x, x1);
    var ay1 = Math.min(level.height * level.scale_y, y1);
    if (!(ax1 > ax0) || !(ay1 > ay0)) return [];
    var tx0 = Math.min(cols - 1, Math.floor(ax0 / cw));
    var ty0 = Math.min(rows - 1, Math.floor(ay0 / ch));
    var tx1 = Math.min(cols - 1, Math.ceil(ax1 / cw) - 1);
    var ty1 = Math.min(rows - 1, Math.ceil(ay1 / ch) - 1);
    var out = [];
    for (var ty = ty0; ty <= ty1; ty++) {
      for (var tx = tx0; tx <= tx1; tx++) out.push({ tx: tx, ty: ty });
    }
    return out;
  }

  /* 맞춤 배율: 사진 전체가 여백(pad)을 두고 보이는 배율. 100 % 를 넘기지 않습니다(작은 사진을 늘리지 않음). */
  function fitZoom(imageW, imageH, viewW, viewH, pad) {
    var p = pad === undefined ? FIT_PAD : pad;
    var w = Math.max(1, viewW - 2 * p);
    var h = Math.max(1, viewH - 2 * p);
    return Math.min(w / imageW, h / imageH, 1);
  }

  function clampAxis(pos, imageLen, viewLen, zoom, pad) {
    var shown = imageLen * zoom;
    if (shown + 2 * pad <= viewLen) return -(viewLen - shown) / (2 * zoom);   // 화면보다 작으면 가운데
    return Math.min(Math.max(pos, -pad / zoom), imageLen - (viewLen - pad) / zoom);
  }

  /* 보이는 왼쪽 위 (x, y) 를 사진이 화면을 벗어나지 않게 고칩니다. 돌려주는 것: [x, y] */
  function clampView(zoom, x, y, imageW, imageH, viewW, viewH, pad) {
    var p = pad === undefined ? FIT_PAD : pad;
    return [clampAxis(x, imageW, viewW, zoom, p), clampAxis(y, imageH, viewH, zoom, p)];
  }

  /* 사진 좌표 → 화면 좌표(CSS px). view = {zoom, x, y} */
  function imageToScreen(view, x, y) {
    return [(x - view.x) * view.zoom, (y - view.y) * view.zoom];
  }

  /* 화면 좌표(CSS px) → 사진 좌표 */
  function screenToImage(view, sx, sy) {
    return [view.x + sx / view.zoom, view.y + sy / view.zoom];
  }

  /* 확대 단계: dir > 0 이면 지금보다 큰 첫 단계, dir < 0 이면 지금보다 작은 첫 단계. [minZoom, maxZoom] 안에서 멈춥니다. */
  function nextZoomStep(zoom, dir, minZoom, maxZoom) {
    var i;
    var next = zoom;
    if (dir > 0) {
      next = maxZoom;
      for (i = 0; i < ZOOM_STEPS.length; i++) {
        if (ZOOM_STEPS[i] > zoom * (1 + 1e-6)) { next = ZOOM_STEPS[i]; break; }
      }
    } else if (dir < 0) {
      next = minZoom;
      for (i = ZOOM_STEPS.length - 1; i >= 0; i--) {
        if (ZOOM_STEPS[i] < zoom * (1 - 1e-6)) { next = ZOOM_STEPS[i]; break; }
      }
    }
    return Math.min(Math.max(next, minZoom), maxZoom);
  }

  /* 점 (x, y) 가 다각형 안인지(짝홀 규칙). xs, ys 는 닫힌 다각형의 꼭짓점입니다. */
  function pointInPolygon(xs, ys, x, y) {
    var inside = false;
    var n = xs.length;
    for (var i = 0, j = n - 1; i < n; j = i++) {
      var yi = ys[i];
      var yj = ys[j];
      if ((yi > y) !== (yj > y)) {
        if (x < (xs[j] - xs[i]) * (y - yi) / (yj - yi) + xs[i]) inside = !inside;
      }
    }
    return inside;
  }

  /* 다각형 넓이(신발끈 공식의 절댓값). 바깥 윤곽이 두른 넓이라 구멍도 들어갑니다. */
  function polygonArea(xs, ys) {
    var sum = 0;
    var n = xs.length;
    for (var i = 0, j = n - 1; i < n; j = i++) sum += xs[j] * ys[i] - xs[i] * ys[j];
    return Math.abs(sum) / 2;
  }

  /* 점에서 다각형 둘레까지의 가장 짧은 거리 */
  function distanceToPolygon(xs, ys, x, y) {
    var best = Infinity;
    var n = xs.length;
    for (var i = 0, j = n - 1; i < n; j = i++) {
      var ax = xs[j];
      var ay = ys[j];
      var dx = xs[i] - ax;
      var dy = ys[i] - ay;
      var len = dx * dx + dy * dy;
      var t = len > 0 ? ((x - ax) * dx + (y - ay) * dy) / len : 0;
      if (t < 0) t = 0; else if (t > 1) t = 1;
      var px = ax + t * dx - x;
      var py = ay + t * dy - y;
      var d = px * px + py * py;
      if (d < best) best = d;
    }
    return Math.sqrt(best);
  }

  /* 배율 1 미만에서 쓰는 단순화 윤곽. 원래 꼭짓점은 모두, 돌려준 다각형에서 tol 안에 있습니다(사진 픽셀, 직선거리).
     방법은 둘입니다.
     - tol 이 4 보다 크면 먼저, 앞서 남긴 꼭짓점에서 가로·세로 모두 tol/4 보다 가까운 꼭짓점을 건너뜁니다(꼭짓점 수를 빨리 줄입니다).
     - 그다음 두 끝을 이은 선분에서 가장 먼 꼭짓점을 남기는 일을 되풀이합니다(Douglas-Peucker). 허용 거리는 tol(앞 단계를 썼으면 0.6 × tol)입니다.
     돌려주는 것: {xs: Int32Array, ys: Int32Array}. 꼭짓점은 원래 꼭짓점 가운데에서 고릅니다(새 점을 만들지 않습니다).
     tol 이 0 이하이거나 꼭짓점이 4개 이하면 받은 배열을 그대로 돌려줍니다. 아주 가는 물체는 꼭짓점 둘(선분)로 줄 수 있습니다.
     물체가 tol/2 보다 작아 첫 단계에서 꼭짓점이 하나만 남으면 경계 상자의 네 꼭짓점을 돌려줍니다(작은 물체가 화면에서 사라지지 않게). */
  function simplifyOutline(xs, ys, tol) {
    var n = xs.length;
    if (!(tol > 0) || n <= 4) return { xs: xs, ys: ys };
    var px = xs;
    var py = ys;
    var e = tol;
    var r = tol / 4;
    var i, k;
    if (r > 1) {
      var fx = new Int32Array(n);
      var fy = new Int32Array(n);
      var m = 1;
      var lx = xs[0];
      var ly = ys[0];
      fx[0] = lx;
      fy[0] = ly;
      for (i = 1; i < n; i++) {
        if (Math.abs(xs[i] - lx) >= r || Math.abs(ys[i] - ly) >= r) {
          lx = fx[m] = xs[i];
          ly = fy[m] = ys[i];
          m++;
        }
      }
      if (m < 2) {
        var x0 = xs[0], x1 = xs[0], y0 = ys[0], y1 = ys[0];
        for (k = 1; k < n; k++) {
          if (xs[k] < x0) x0 = xs[k]; else if (xs[k] > x1) x1 = xs[k];
          if (ys[k] < y0) y0 = ys[k]; else if (ys[k] > y1) y1 = ys[k];
        }
        return { xs: Int32Array.of(x0, x1, x1, x0), ys: Int32Array.of(y0, y0, y1, y1) };
      }
      px = fx;
      py = fy;
      n = m;
      e = tol * 0.6;                 // tol/4 × √2 + 0.6 × tol < tol
    }
    if (n < 3) return { xs: px.slice(0, n), ys: py.slice(0, n) };
    // 닫힌 다각형을 두 줄로 나눕니다: 0번 꼭짓점과, 거기서 가장 먼 꼭짓점.
    var far = 0;
    var best = -1;
    for (i = 1; i < n; i++) {
      var ddx = px[i] - px[0];
      var ddy = py[i] - py[0];
      var dd = ddx * ddx + ddy * ddy;
      if (dd > best) { best = dd; far = i; }
    }
    var keep = new Uint8Array(n + 1);
    keep[0] = 1;
    keep[far] = 1;
    var e2 = e * e;
    var stack = [0, far, far, n];    // n 번은 0 번과 같은 점입니다(한 바퀴 돌아 닫는 자리)
    while (stack.length) {
      var hi = stack.pop();
      var lo = stack.pop();
      if (hi - lo < 2) continue;
      var ax = px[lo];
      var ay = py[lo];
      var bx = px[hi === n ? 0 : hi];
      var by = py[hi === n ? 0 : hi];
      var ux = bx - ax;
      var uy = by - ay;
      var len2 = ux * ux + uy * uy;
      var worst = -1;
      var at = -1;
      for (k = lo + 1; k < hi; k++) {
        var vx = px[k] - ax;
        var vy = py[k] - ay;
        var d2;
        if (len2 === 0) {
          d2 = vx * vx + vy * vy;
        } else {
          var t = (vx * ux + vy * uy) / len2;
          if (t <= 0) {
            d2 = vx * vx + vy * vy;
          } else if (t >= 1) {
            var wx = px[k] - bx;
            var wy = py[k] - by;
            d2 = wx * wx + wy * wy;
          } else {
            var c = vx * uy - vy * ux;
            d2 = c * c / len2;
          }
        }
        if (d2 > worst) { worst = d2; at = k; }
      }
      if (worst > e2) {
        keep[at] = 1;
        stack.push(lo, at, at, hi);
      }
    }
    var count = 0;
    for (i = 0; i < n; i++) if (keep[i]) count++;
    var ox = new Int32Array(count);
    var oy = new Int32Array(count);
    var j = 0;
    for (i = 0; i < n; i++) {
      if (keep[i]) {
        ox[j] = px[i];
        oy[j] = py[i];
        j++;
      }
    }
    return { xs: ox, ys: oy };
  }

  /* 배율에 맞는 단순화 단계 k. 배율 1 이상은 0(윤곽 그대로)이고, 배율 1 미만은 1 부터입니다(배율이 반이 될 때마다 1 씩 커집니다). */
  function lodForZoom(zoom) {
    if (!(zoom < 1)) return 0;
    var k = 1 + Math.floor(Math.log2(1 / zoom) + 1e-9);
    return Math.max(1, Math.min(MAX_LOD, k));
  }

  /* 단순화 단계 k 에서 허용하는 거리(사진 픽셀): 2^(k-2). 화면에서는 0.25 px 보다 크고 0.5 px 를 넘지 않습니다. 단계 0 은 0(그대로).
     화면 1 px 까지 허용해 보니 윤곽이 각져 보이고 물체에서 떨어져 보여서 0.5 px 로 정했습니다(합성 큰 사진 25 % 화면에서 확인). */
  function lodTolerance(lod) {
    return lod > 0 ? Math.pow(2, lod - 2) : 0;
  }

  /* 경계 상자 격자: 점 하나를 덮을 수 있는 물체 후보를 빨리 찾습니다. items 는 {x0, y0, x1, y1} 을 가진 배열입니다. */
  function buildGrid(items) {
    var n = items.length;
    if (!n) return null;
    var x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    var i;
    for (i = 0; i < n; i++) {
      var it = items[i];
      if (it.x0 < x0) x0 = it.x0;
      if (it.y0 < y0) y0 = it.y0;
      if (it.x1 > x1) x1 = it.x1;
      if (it.y1 > y1) y1 = it.y1;
    }
    var w = Math.max(1, x1 - x0);
    var h = Math.max(1, y1 - y0);
    var cell = Math.max(16, Math.sqrt(w * h / n) * 2);
    var cols = Math.max(1, Math.min(256, Math.ceil(w / cell)));
    var rows = Math.max(1, Math.min(256, Math.ceil(h / cell)));
    var grid = { x0: x0, y0: y0, cw: w / cols, ch: h / rows, cols: cols, rows: rows, cells: new Array(cols * rows) };
    for (i = 0; i < n; i++) {
      var b = items[i];
      var c0 = gridIndex(b.x0 - x0, grid.cw, cols);
      var c1 = gridIndex(b.x1 - x0, grid.cw, cols);
      var r0 = gridIndex(b.y0 - y0, grid.ch, rows);
      var r1 = gridIndex(b.y1 - y0, grid.ch, rows);
      for (var r = r0; r <= r1; r++) {
        for (var c = c0; c <= c1; c++) {
          var key = r * cols + c;
          if (grid.cells[key]) grid.cells[key].push(i); else grid.cells[key] = [i];
        }
      }
    }
    return grid;
  }

  function gridIndex(v, size, count) {
    var k = Math.floor(v / size);
    return k < 0 ? 0 : (k >= count ? count - 1 : k);
  }

  /* 사각형 [x0, x1] × [y0, y1] 에 걸치는 칸의 물체 순번을 fn(순번) 으로 넘깁니다(같은 순번이 두 번 올 수 있음). */
  function gridEach(grid, x0, y0, x1, y1, fn) {
    if (!grid) return;
    var c0 = gridIndex(x0 - grid.x0, grid.cw, grid.cols);
    var c1 = gridIndex(x1 - grid.x0, grid.cw, grid.cols);
    var r0 = gridIndex(y0 - grid.y0, grid.ch, grid.rows);
    var r1 = gridIndex(y1 - grid.y0, grid.ch, grid.rows);
    for (var r = r0; r <= r1; r++) {
      for (var c = c0; c <= c1; c++) {
        var cell = grid.cells[r * grid.cols + c];
        if (cell) for (var i = 0; i < cell.length; i++) fn(cell[i]);
      }
    }
  }

  /* SG 길이 선·폭 선(결과 행의 sg_lines = 엔진의 SG_draw)을 사진 좌표 선분 둘로 바꿉니다(SG 화면 단계 C).
     sg_lines 의 좌표는 OpenCV 방식(정수 = 픽셀 중심. 픽셀 (행 i, 열 j)의 중심이 (x=j, y=i))이고, 이 보기의 사진 좌표는
     픽셀 (i, j) 가 [j, j+1] × [i, i+1] 이므로 x, y 에 0.5 를 더합니다. 값은 옮기기만 하고 다시 재지 않습니다.
     돌려주는 것: Float64Array [Lx0, Ly0, Lx1, Ly1, Wx0, Wy0, Wx1, Wy1] 또는 null(잴 수 없는 물체, SG 값이 없는 결과,
     꼴이 맞지 않는 값). */
  function measureSegments(sgLines) {
    if (!sgLines || typeof sgLines !== 'object') return null;
    var out = new Float64Array(8);
    var keys = ['L', 'W'];
    for (var k = 0; k < 2; k++) {
      var seg = sgLines[keys[k]];
      if (!seg || seg.length !== 2) return null;
      for (var e = 0; e < 2; e++) {
        var p = seg[e];
        if (!p || p.length !== 2) return null;
        var x = Number(p[0]);
        var y = Number(p[1]);
        if (typeof p[0] !== 'number' || typeof p[1] !== 'number' || !isFinite(x) || !isFinite(y)) return null;
        out[4 * k + 2 * e] = x + 0.5;
        out[4 * k + 2 * e + 1] = y + 0.5;
      }
    }
    return out;
  }

  /* 윤곽을 점선으로 그리는 물체 표시(분리로 생김·테두리에 닿음·분리 의심). 뺄 물체 후보 표시(Phase 10: 'odd_shape'
     모양 다름 '△', 'short_piece' 싸라기 의심 '싸')는 번호 옆 글자만 붙이고 윤곽은 그대로입니다(QA 그림과 같음,
     docs/DESIGN.md 2.4). 한 물체에 글자는 하나(서버의 rows[].mark, '?' > '△' > '싸' > '!')라 '△' 가 붙은 물체도
     분리로 생겼으면 점선입니다. 그래서 점선은 글자가 아니라 표시 목록(rows[].flags)으로 정합니다. */
  var DASH_FLAGS = ['split', 'edge', 'split_suspect'];

  /* 행의 윤곽을 점선으로 그릴지. flags 가 없는 행(예전 꼴)은 글자로 봅니다('!'·'?' 이면 점선). */
  function dashedRow(row) {
    if (Array.isArray(row.flags)) {
      for (var i = 0; i < row.flags.length; i++) {
        if (DASH_FLAGS.indexOf(row.flags[i]) >= 0) return true;
      }
      return false;
    }
    return row.mark === '!' || row.mark === '?';
  }

  /* 물체 자료를 누르기·그리기용으로 고릅니다.
     rows: [{label, bbox: [x, y, w, h], anchor: [x, y], area_px, mark, flags, user_excluded, sg_lines}],
       outlines: decodeOutlines 의 Map.
     돌려주는 것: [{label, x0, y0, x1, y1, ax, ay, areaPx, mark, dashed, userExcluded, xs, ys, polyArea, inset, lines}]
       dashed 는 윤곽을 점선으로 그릴지(dashedRow)입니다.
       polyArea 는 바깥 윤곽이 두른 넓이, inset 은 번호 자리에서 윤곽까지의 거리(물체 두께의 절반)입니다.
       lines 는 SG 길이 선·폭 선(measureSegments, 사진 좌표) 또는 null 입니다.
       윤곽이 없는 물체는 경계 상자를 윤곽으로 씁니다. */
  function prepareObjects(rows, outlines) {
    var out = [];
    for (var i = 0; i < (rows ? rows.length : 0); i++) {
      var row = rows[i];
      var b = row.bbox || [0, 0, 0, 0];
      var poly = outlines ? outlines.get(row.label) : null;
      var xs, ys;
      if (poly && poly.xs.length >= 3) {
        xs = poly.xs;
        ys = poly.ys;
      } else {
        xs = Int32Array.of(b[0], b[0] + b[2], b[0] + b[2], b[0]);
        ys = Int32Array.of(b[1], b[1], b[1] + b[3], b[1] + b[3]);
      }
      var ax = row.anchor ? row.anchor[0] : b[0] + b[2] / 2;
      var ay = row.anchor ? row.anchor[1] : b[1] + b[3] / 2;
      out.push({
        label: row.label, x0: b[0], y0: b[1], x1: b[0] + b[2], y1: b[1] + b[3], ax: ax, ay: ay,
        areaPx: row.area_px || 0, mark: row.mark || '', dashed: dashedRow(row), userExcluded: !!row.user_excluded,
        xs: xs, ys: ys, polyArea: polygonArea(xs, ys), inset: distanceToPolygon(xs, ys, ax, ay),
        lines: measureSegments(row.sg_lines)
      });
    }
    return out;
  }

  /* 누른 자리 (x, y)(사진 좌표)의 물체 번호. 없으면 null.
     경계 상자로 먼저 거르고 다각형 안인지 봅니다. 겹치면 넓이가 가장 작은 물체를 고릅니다(구멍 안의 물체).
     넓이는 바깥 윤곽이 두른 넓이(polyArea)로 견줍니다. 구멍 안의 물체는 바깥 물체의 윤곽 안에 들어 있어 이 넓이가 언제나
     더 작습니다. 픽셀 수(areaPx)는 고리가 가늘면 안쪽 물체보다 작을 수 있어 같을 때에만 씁니다.
     안에 든 물체가 없고 tol > 0 이면 윤곽에서 tol(사진 픽셀) 안에 있는 가장 가까운 물체를 고릅니다(작게 보이는 물체용). */
  function hitTest(items, x, y, tol, grid) {
    var t = tol > 0 ? tol : 0;
    var best = -1;
    var near = -1;
    var nearD = Infinity;
    function check(i) {
      var o = items[i];
      if (x < o.x0 - t || x > o.x1 + t || y < o.y0 - t || y > o.y1 + t) return;
      if (pointInPolygon(o.xs, o.ys, x, y)) {
        if (best < 0 || smaller(o, items[best])) best = i;
      } else if (t > 0 && best < 0) {
        var d = distanceToPolygon(o.xs, o.ys, x, y);
        if (d <= t && (d < nearD || (d === nearD && smaller(o, items[near])))) { near = i; nearD = d; }
      }
    }
    if (grid) gridEach(grid, x - t, y - t, x + t, y + t, check);
    else for (var i = 0; i < items.length; i++) check(i);
    if (best >= 0) return items[best].label;
    return near >= 0 ? items[near].label : null;
  }

  function smaller(a, b) {
    if (a.polyArea !== b.polyArea) return a.polyArea < b.polyArea;
    if (a.areaPx !== b.areaPx) return a.areaPx < b.areaPx;
    return a.label < b.label;
  }

  /* 물체마다 겹친 깊이: 다른 물체의 윤곽 안(구멍)에 든 물체는 바깥 물체보다 1 큽니다. 겹치지 않으면 모두 0 입니다.
     바깥 선을 물체 밖에만 남기려고 안쪽을 지울 때, 구멍 안 물체의 선이 함께 지워지지 않게 깊이 순서로 그립니다. */
  function nestingDepths(items, grid) {
    var n = items.length;
    var depth = new Int32Array(n);
    var order = [];
    var i;
    for (i = 0; i < n; i++) order.push(i);
    order.sort(function (a, b) { return items[b].polyArea - items[a].polyArea; });
    var g = grid || buildGrid(items);
    for (var k = 0; k < n; k++) {
      i = order[k];
      var o = items[i];
      var d = 0;
      gridEach(g, o.ax, o.ay, o.ax, o.ay, function (j) {
        var p = items[j];
        if (j === i || p.polyArea <= o.polyArea) return;
        if (o.x0 < p.x0 || o.x1 > p.x1 || o.y0 < p.y0 || o.y1 > p.y1) return;
        if (depth[j] + 1 > d && pointInPolygon(p.xs, p.ys, o.ax, o.ay)) d = depth[j] + 1;
      });
      depth[i] = d;
    }
    return depth;
  }

  /* 번호 알약을 보일지: 화면에서 물체보다 알약이 크면 숨깁니다.
     알약 높이가 물체 두께(번호 자리에서 윤곽까지 거리의 2배)보다 크거나, 너비가 경계 상자의 긴 변보다 크면 숨깁니다. */
  function labelFits(pillW, pillH, inset, boxW, boxH, zoom) {
    return pillH <= 2 * inset * zoom + 1e-9 && pillW <= Math.max(boxW, boxH) * zoom + 1e-9;
  }

  var pure = {
    TILE_SIZE: TILE_SIZE,
    MAX_ZOOM: MAX_ZOOM,
    PIXEL_ZOOM: PIXEL_ZOOM,
    FIT_PAD: FIT_PAD,
    ZOOM_STEPS: ZOOM_STEPS,
    decodeOutlines: decodeOutlines,
    chooseLevel: chooseLevel,
    levelToImage: levelToImage,
    tileRect: tileRect,
    visibleTiles: visibleTiles,
    fitZoom: fitZoom,
    clampView: clampView,
    imageToScreen: imageToScreen,
    screenToImage: screenToImage,
    nextZoomStep: nextZoomStep,
    pointInPolygon: pointInPolygon,
    polygonArea: polygonArea,
    distanceToPolygon: distanceToPolygon,
    simplifyOutline: simplifyOutline,
    lodForZoom: lodForZoom,
    lodTolerance: lodTolerance,
    buildGrid: buildGrid,
    prepareObjects: prepareObjects,
    hitTest: hitTest,
    nestingDepths: nestingDepths,
    labelFits: labelFits
  };


  // ---------------------------------------------------------------------------
  // 화면에 붙는 부분(브라우저에서만 씁니다)
  // ---------------------------------------------------------------------------

  // 윤곽 꼴. 한 물체는 한 번에 한 꼴로 그립니다(뒤쪽이 우선).
  var STYLE_SOLID = 0;      // 물체 윤곽: 흰 선 + 바깥 검은 선
  var STYLE_DASH = 1;       // 주의('!')·분리 의심('?')(표시 목록으로 정함, dashedRow): 흰·검 점선 + 바깥 검은 선
  var STYLE_THIN = 2;       // 내가 뺀 물체: 가는 점선
  var STYLE_HOVER = 3;      // 마우스를 올린 물체(표의 행 포함): 고른 물체 굵기의 흰 선
  var STYLE_SELECTED = 4;   // 고른 물체: 틸블루 + 바깥 흰 선
  var STYLE_COUNT = 5;

  var PILL_H = 16;          // 번호 알약 높이(CSS px). 글자 11 px 의 줄 높이(DESIGN 3장 '단위·각주 11/16')
  var PILL_PAD = 5;         // 알약 좌우 여백
  var MARK_H = 12;          // '?' 알약: 번호 알약의 3/4(글자는 11 px 그대로. 11 px 보다 작은 글자는 쓰지 않습니다)
  var PILL_GAP = 2;         // 번호와 번호 옆 글자('!'·'△'·'싸'), 번호 알약과 '?' 알약 사이
  // 번호 알약 안 번호 뒤에 붙이는 글자: '!'(주의), '△'(모양 다름), '싸'(싸라기 의심, Phase 10). '?'(분리 의심)만 따로
  // 작은 알약입니다. 알약 폭은 글자 폭을 재서 정하므로 넓은 글자('△' 11 px, '싸' 10 px 안팎)도 잘리지 않습니다.
  var INLINE_MARKS = ['!', '△', '싸'];      // plantimg/qa.py 의 CAUTION_MARK·ODD_MARK·SHORT_MARK
  // 알약을 보일지(labelFits) 견줄 때 번호만의 너비로 견주는 글자(Phase 10 의 뺄 물체 후보 표시). 짧은 조각('싸')은 물체가
  // 작아 글자까지 넣은 알약이 물체보다 넓기 쉬운데, 그때 번호까지 숨으면 표시가 붙어 오히려 안 보입니다. 그래서 번호만이면
  // 보였을 알약은 글자를 붙여 그대로 보입니다(글자만큼 물체 밖으로 나갈 수 있음). '!' 는 예전처럼 글자까지 넣어 견줍니다.
  var FIT_NUMBER_ONLY = ['△', '싸'];
  // 화면에 든 고른 물체가 이보다 많으면 고른 물체의 번호 알약도 다른 물체처럼 물체 안에 들 때만 그립니다(labelFits).
  // 사각형 고르기로 봉투 쪽 수백 개를 한 번에 고르면 맞춤 배율에서 알약이 서로 겹쳐 사진이 검게 덮였습니다(Phase 10 재수정,
  // 독립 검증 V2-V2-03). 고른 물체는 틸블루 윤곽으로 어느 배율에서나 보이고, 마우스를 올린 물체의 알약은 언제나 그립니다.
  // 30 은 [△]·[싸] 단추로 고르는 흔한 수(사진 한 장에 수 개~수십 개)에서는 예전처럼 번호가 다 보이게 잡은 수입니다.
  var SELECTED_LABELS_MAX = 30;
  var USER_EXCLUDED_WORD = '뺌';   // 'N 뺌'. plantimg/export.py 의 USER_EXCLUDED_TAG 와 같은 글
  var ATLAS_W = 1024;
  var ATLAS_H = 512;
  var ATLAS_MAX_PAGES = 16;
  var CLICK_SLOP_MOUSE = 4;   // 이만큼(px) 넘게 움직이면 누르기가 아니라 끌기로 봅니다
  var CLICK_SLOP_TOUCH = 10;
  var PICK_SLOP_MOUSE = 3;    // 윤곽에서 이만큼(px) 벗어나 눌러도 그 물체로 봅니다
  var PICK_SLOP_TOUCH = 8;
  var KEY_PAN = 64;           // 화살표 한 번에 옮기는 거리(px)
  var DIM_ALPHA = 0.35;      // 분석 중·다시 분석 필요일 때 앞 결과를 흐리게(번호 알약은 흐리지 않음, Phase 8 P8-21)
  var REGION_VERTEX_MAX = 300000;   // 부분 영역 꼭짓점 합의 상한(서버 MAX_PART_OUTLINE_VERTICES 와 같음, Phase 6 설계 6.4)
  var TILE_RETRY_MS = 2000;   // 받지 못한 타일은 이만큼 지나야 다시 받아 봅니다
  var TILE_RETRY_MAX = 3;     // 저절로 다시 받아 보는 횟수(서버가 꺼졌을 때 끝없이 묻지 않게)

  function callSafely(fn, a, b) {
    if (typeof fn !== 'function') return;
    try {
      fn(a, b);
    } catch (err) {
      setTimeout(function () { throw err; }, 0);   // 부른 쪽의 오류로 보기가 멈추지 않게, 콘솔에는 남깁니다
    }
  }

  function create(container, options) {
    if (!container || typeof container.appendChild !== 'function') {
      throw new TypeError('PlantimgViewer.create 에는 사진을 넣을 요소를 주어야 합니다.');
    }
    var opt = options || {};
    var doc = container.ownerDocument;
    var win = doc.defaultView;

    // -- DOM: container 안에만 만듭니다 -----------------------------------------
    var root = doc.createElement('div');
    root.style.cssText = 'position:absolute;left:0;top:0;right:0;bottom:0;overflow:hidden;' +
      'touch-action:none;user-select:none;-webkit-user-select:none;cursor:grab;';
    var tileCanvas = doc.createElement('canvas');
    var overlayCanvas = doc.createElement('canvas');
    [tileCanvas, overlayCanvas].forEach(function (c) {
      c.style.cssText = 'position:absolute;left:0;top:0;display:block;pointer-events:none;';
      c.setAttribute('aria-hidden', 'true');
      c.width = 1;
      c.height = 1;
      root.appendChild(c);
    });
    tileCanvas.setAttribute('data-layer', 'tiles');
    overlayCanvas.setAttribute('data-layer', 'overlay');
    container.appendChild(root);
    var tctx = tileCanvas.getContext('2d');
    var octx = overlayCanvas.getContext('2d');

    // -- 상태 -----------------------------------------------------------------
    var image = null;               // {key, width, height, levels}
    var view = { zoom: 1, x: 0, y: 0 };   // 지금 그리는 자리(움직이는 중이면 중간 값)
    var anim = null;                // {from, to, t0, anchor}
    var pendingFit = false;         // 크기를 알게 되면 맞춤으로 시작
    var vw = 0;
    var vh = 0;
    var dpr = 1;
    var minZoom = 1;                // 맞춤 배율
    var objects = [];
    var byLabel = new Map();
    var grid = null;
    var depths = new Int32Array(0);
    var autoExcluded = [];
    var selection = new Set();
    var hover = null;
    // measureLines: SG 길이 선·폭 선(SG 화면 단계 C). 길이·폭 정의 SG 를 보는 동안 app.js 가 켭니다. 윤곽을 끄면 함께 꺼집니다.
    var show = { outlines: true, numbers: true, autoExcluded: false, dimmed: false, measureLines: false };
    // 색 범주 겹쳐 보기(Phase 5, DESIGN_P5 5.4): app.js 가 setOptions 로 넘깁니다. 그림(ImageBitmap·캔버스)은 사진 전체를
    // 덮는 축소 그림이고, 진하기는 0~1 입니다. 표본 점은 [{x, y, color, active}](원본 정수 좌표, color 는 '#' + 16진 여섯 자리)
    var category = { image: null, alpha: 0.6 };
    var samplePoints = [];
    // 부분 영역(Phase 6 설계 6.4): app.js 가 setOptions 로 넘깁니다. regions 는 [{points: [[x, y], ...]}](원본 좌표, 픽셀
    // (c, r) 은 [c, c+1) × [r, r+1)), regionDraft 는 그리는 중인 다각형 {points} 또는 null 입니다. 새 메서드·생성 옵션은
    // 두지 않습니다(계약 시험). 꼭짓점 합이 REGION_VERTEX_MAX 를 넘는 다각형은 그리지 않습니다(app.js 가 알림).
    var regionPaths = [];
    var regionDraft = null;
    var mode = 'pan';
    var points = [];
    var style = null;
    var tiles = new Map();
    var raf = 0;
    var dirtyTiles = false;
    var dirtyOverlay = false;
    var needTileUpdate = false;
    var notifiedZoom = null;
    var destroyed = false;
    var atlas = { pages: [], map: new Map(), cur: null, version: 0, full: false };
    var stats = { frames: 0, tilesMs: 0, overlayMs: 0, overlayMaxMs: 0, objectsDrawn: 0, vertices: 0, labelsDrawn: 0,
      selectedLabelsFit: false, lod: 0, level: 0, tilesReady: 0, tilesLoading: 0, tilesRequested: 0, tilesFailed: 0,
      measureLines: 0 };
    var reduceMotion = win.matchMedia ? win.matchMedia('(prefers-reduced-motion: reduce)') : null;
    var deviceBox = null;           // ResizeObserver 가 알려 준 기기 픽셀 크기

    // -- 색·굵기·글꼴: tokens.css 의 --photo-* 를 읽습니다 --------------------------
    function readStyle() {
      var cs = win.getComputedStyle(container);
      var fallback = cs.color;      // 토큰 파일이 빠졌을 때만 씁니다(색 값을 이 파일에 적지 않으려고)
      function color(name) { return cs.getPropertyValue(name).trim() || fallback; }
      function number(name, base) {
        var v = parseFloat(cs.getPropertyValue(name));
        return isFinite(v) ? v : base;
      }
      var s = {
        outline: color('--photo-outline'),
        outlineOuter: color('--photo-outline-outer'),
        outlinePx: number('--photo-outline-px', 2),
        outlineOuterPx: number('--photo-outline-outer-px', 1),
        selected: color('--photo-selected'),
        selectedPx: number('--photo-selected-px', 3),
        selectedOuter: color('--photo-selected-outer'),
        selectedOuterPx: number('--photo-selected-outer-px', 1),
        dashLight: color('--photo-dash-light'),
        dashDark: color('--photo-dash-dark'),
        labelText: color('--photo-label-text'),
        labelBg: color('--photo-label-bg'),
        labelBgAlpha: number('--photo-label-bg-alpha', 0.6),
        fontPx: number('--photo-label-font-px', 11),
        fontWeight: number('--photo-label-font-weight', 600),
        fontFamily: cs.fontFamily || 'sans-serif',
        // 부분 영역(Phase 6 설계 6.4, DESIGN 2.4 '부분 영역 = 틸블루 35 % 채움 + 틸블루 실선 1.5 px')
        regionFill: color('--photo-region-fill'),
        regionFillAlpha: number('--photo-region-fill-alpha', 0.35),
        regionLine: color('--photo-region-line'),
        regionLinePx: number('--photo-region-line-px', 1.5),
        // 사각형 고르기(Phase 10 P10-5, DESIGN 2.4 '사각형 고르기'): 끄는 동안만 그리는 사각형. 고른 물체의 틸블루 선과
        // 바깥 흰 선의 색·굵기 토큰을 그대로 쓰고, 틸블루 선 굵기는 윤곽 흰 선 굵기(2 px)입니다. 새 토큰은 없습니다.
        boxLine: color('--photo-selected'),
        boxLinePx: number('--photo-outline-px', 2),
        boxOuter: color('--photo-selected-outer'),
        boxOuterPx: number('--photo-selected-outer-px', 1)
      };
      s.font = s.fontWeight + ' ' + s.fontPx + 'px ' + s.fontFamily;
      // SG 계측 선의 굵기(CSS px, DESIGN 2.4): 흰 선 = 2 × ⌊윤곽 흰 선 / 4⌋ + 1(홀수), 검은 선(한쪽) = max(1, ⌊흰 선 / 2⌋).
      // 윤곽 흰 선 2 px 이면 흰 1 px + 양쪽 검정 1 px 입니다(plantimg.qa._measure_line_widths 와 같은 식).
      s.measureWhite = 2 * Math.floor(Math.max(2, s.outlinePx) / 4) + 1;
      s.measureBlack = Math.max(1, Math.floor(s.measureWhite / 2));
      // 꼴마다: 안쪽 선 굵기 w, 바깥 선 굵기 outer·색 outerColor, 안쪽 선 색 color, 점선이면 밑에 깔 색 under 와 점 길이 dash
      s.lines = [];
      s.lines[STYLE_SOLID] = { w: s.outlinePx, outer: s.outlineOuterPx, outerColor: s.outlineOuter, color: s.outline,
        under: null, dash: 0 };
      s.lines[STYLE_DASH] = { w: s.outlinePx, outer: s.outlineOuterPx, outerColor: s.outlineOuter, color: s.dashLight,
        under: s.dashDark, dash: 3 * s.outlinePx };
      s.lines[STYLE_THIN] = { w: s.outlinePx / 2, outer: s.outlineOuterPx, outerColor: s.outlineOuter,
        color: s.dashLight, under: s.dashDark, dash: 1.5 * s.outlinePx };
      s.lines[STYLE_HOVER] = { w: s.selectedPx, outer: s.outlineOuterPx, outerColor: s.outlineOuter, color: s.outline,
        under: null, dash: 0 };
      s.lines[STYLE_SELECTED] = { w: s.selectedPx, outer: s.selectedOuterPx, outerColor: s.selectedOuter,
        color: s.selected, under: null, dash: 0 };
      style = s;
    }

    function motionOk() {
      return opt.animate !== false && !(reduceMotion && reduceMotion.matches);
    }

    // -- 보이는 자리 ------------------------------------------------------------
    function targetView() { return anim ? anim.to : view; }

    function viewRect(v) {
      return { x0: v.x, y0: v.y, x1: v.x + vw / v.zoom, y1: v.y + vh / v.zoom };
    }

    function clampZoom(z) { return Math.min(MAX_ZOOM, Math.max(minZoom, z)); }

    function clamped(zoom, x, y) {
      var c = clampView(zoom, x, y, image.width, image.height, vw, vh, FIT_PAD);
      return { zoom: zoom, x: c[0], y: c[1] };
    }

    function fitView() { return clamped(minZoom, 0, 0); }

    function atFit() { return targetView().zoom <= minZoom * (1 + 1e-9); }

    function invalidate(tilesToo) {
      if (tilesToo) { dirtyTiles = true; needTileUpdate = true; }
      dirtyOverlay = true;
      schedule();
    }

    function schedule() {
      if (!raf && !destroyed) raf = win.requestAnimationFrame(frame);
    }

    function notifyZoom() {
      var z = image ? targetView().zoom : null;
      if (z === null || z === notifiedZoom) return;
      notifiedZoom = z;
      callSafely(opt.onZoom, z);
    }

    /* 보이는 자리를 to 로 바꿉니다. animate 이고 움직임 효과를 써도 되면 ANIMATION_MS 동안 옮깁니다.
       anchor = {sx, sy, px, py} 를 주면 옮기는 동안 화면 점 (sx, sy) 아래에 사진 점 (px, py) 를 둡니다. */
    function go(to, animate, anchor) {
      var moved = to.zoom !== view.zoom || to.x !== view.x || to.y !== view.y;
      if (!moved && !anim) return;                        // 달라진 것이 없으면 다시 그리지 않습니다(맞춤 배율에서 끌 때 등)
      if (animate && moved && motionOk() && vw > 0) {
        anim = { from: { zoom: view.zoom, x: view.x, y: view.y }, to: to, t0: win.performance.now(), anchor: anchor || null };
      } else {
        anim = null;
        view = to;
      }
      invalidate(true);
      notifyZoom();
    }

    function finishAnimation() {
      if (!anim) return;
      view = anim.to;
      anim = null;
      invalidate(true);
    }

    function stepAnimation(now) {
      var t = (now - anim.t0) / ANIMATION_MS;
      if (!(t < 1)) {
        view = anim.to;
        anim = null;
        needTileUpdate = true;
        return;
      }
      if (t < 0) t = 0;
      var e = 1 - Math.pow(1 - t, 3);
      var a = anim.from;
      var b = anim.to;
      var z = a.zoom * Math.pow(b.zoom / a.zoom, e);
      var x, y;
      if (anim.anchor) {
        x = anim.anchor.px - anim.anchor.sx / z;
        y = anim.anchor.py - anim.anchor.sy / z;
      } else {
        // 화면 가운데가 가리키는 사진 점을 곧게 옮깁니다
        var ax = a.x + vw / (2 * a.zoom);
        var ay = a.y + vh / (2 * a.zoom);
        var bx = b.x + vw / (2 * b.zoom);
        var by = b.y + vh / (2 * b.zoom);
        x = ax + (bx - ax) * e - vw / (2 * z);
        y = ay + (by - ay) * e - vh / (2 * z);
      }
      view = clamped(z, x, y);
    }

    function zoomAt(sx, sy, zoom, animate) {
      if (!image || vw <= 0) return;
      var tv = targetView();
      var z = clampZoom(zoom);
      var p = screenToImage(tv, sx, sy);
      go(clamped(z, p[0] - sx / z, p[1] - sy / z), animate, { sx: sx, sy: sy, px: p[0], py: p[1] });
    }

    function panBy(dx, dy) {
      if (!image || vw <= 0) return;
      var tv = targetView();
      go(clamped(tv.zoom, tv.x + dx / tv.zoom, tv.y + dy / tv.zoom), false);
    }

    // -- 크기와 기기 배율 ---------------------------------------------------------
    function sizeCanvas(c, dw, dh) {
      if (c.width !== dw) c.width = dw;
      if (c.height !== dh) c.height = dh;
      c.style.width = (dw / dpr) + 'px';
      c.style.height = (dh / dpr) + 'px';
    }

    function measure(entry) {
      if (destroyed) return;
      var rect = root.getBoundingClientRect();
      var w = rect.width;
      var h = rect.height;
      var ratio = win.devicePixelRatio || 1;
      var dw = Math.round(w * ratio);
      var dh = Math.round(h * ratio);
      var box = entry && entry.devicePixelContentBoxSize && entry.devicePixelContentBoxSize[0];
      if (box && Math.abs(box.inlineSize - w * ratio) <= 1.5 && Math.abs(box.blockSize - h * ratio) <= 1.5) {
        // 브라우저가 알려 준 기기 픽셀 크기를 씁니다(배율이 1.25·1.5 일 때 반올림이 어긋나지 않게).
        // 배율을 흉내 내는 환경에서는 이 값이 devicePixelRatio 와 맞지 않으므로, 맞을 때만 씁니다.
        deviceBox = { w: w, h: h, ratio: ratio, dw: box.inlineSize, dh: box.blockSize };
      }
      if (deviceBox && deviceBox.w === w && deviceBox.h === h && deviceBox.ratio === ratio) {
        dw = deviceBox.dw;
        dh = deviceBox.dh;
      }
      if (w === vw && h === vh && ratio === dpr && tileCanvas.width === dw && tileCanvas.height === dh) return;
      var wasFit = image ? atFit() : true;
      if (anim) { view = anim.to; anim = null; }
      var centre = image && vw > 0 ? screenToImage(view, vw / 2, vh / 2) : null;
      if (ratio !== dpr) resetSprites();
      vw = w;
      vh = h;
      dpr = ratio;
      if (dw < 1 || dh < 1) return;
      sizeCanvas(tileCanvas, dw, dh);
      sizeCanvas(overlayCanvas, dw, dh);
      if (image) {
        minZoom = fitZoom(image.width, image.height, vw, vh, FIT_PAD);
        if (pendingFit || wasFit || !centre) {
          view = fitView();
          pendingFit = false;
        } else {
          var z = clampZoom(view.zoom);
          view = clamped(z, centre[0] - vw / (2 * z), centre[1] - vh / (2 * z));
        }
        notifyZoom();
      }
      // 캔버스 크기를 바꾸면 그림이 지워집니다. 빈 화면이 한 번 보이지 않게 바로 다시 그립니다.
      dirtyTiles = true;
      dirtyOverlay = true;
      updateTiles();
      drawTiles();
      drawOverlay();
    }

    // -- 타일 ------------------------------------------------------------------
    function dropTile(t) {
      tiles.delete(t.key);
      t.img.onload = null;
      t.img.onerror = null;
      if (t.state === 'loading') t.img.removeAttribute('src');   // 받는 중이면 그만 받습니다
    }

    function clearTiles() {
      tiles.forEach(function (t) {
        t.img.onload = null;
        t.img.onerror = null;
        if (t.state === 'loading') t.img.removeAttribute('src');
      });
      tiles = new Map();
    }

    function requestTile(li, tx, ty, now) {
      var key = li + '/' + tx + '/' + ty;
      var t = tiles.get(key);
      var tries = 0;
      if (t) {
        if (t.state !== 'error' || now - t.at < TILE_RETRY_MS) return t;
        tries = t.tries;
        tiles.delete(key);                                     // 받지 못한 타일은 2초 뒤부터 다시 받아 봅니다
      }
      var lv = image.levels[li];
      var img = new win.Image();
      img.decoding = 'async';
      var rect = tileRect(lv, tx, ty);
      var ts = lv.tile_size || TILE_SIZE;
      // 그릴 자리는 단계 픽셀의 정수 경계(lx0 … ly1)에 scale 을 곱해 셉니다. 이웃 타일이 같은 식을 쓰므로 틈이 없습니다.
      t = { key: key, li: li, img: img, state: 'loading', rect: rect, at: now, tries: tries + 1,
        sx: lv.scale_x, sy: lv.scale_y, lx0: tx * ts, ly0: ty * ts, lx1: tx * ts + rect.pw, ly1: ty * ts + rect.ph };
      img.onload = function () {
        if (tiles.get(key) !== t) return;
        var done = function () {
          if (tiles.get(key) !== t) return;
          t.state = 'ready';
          invalidate(true);
        };
        if (typeof img.decode === 'function') img.decode().then(done, done); else done();
      };
      img.onerror = function () {
        if (tiles.get(key) !== t) return;
        t.state = 'error';
        t.at = win.performance.now();
        needTileUpdate = true;
        schedule();
        // 저절로는 TILE_RETRY_MAX 번까지만 다시 받아 봅니다. 그 뒤에는 사진을 옮기거나 확대할 때 다시 받습니다.
        if (t.tries < TILE_RETRY_MAX) {
          win.setTimeout(function () {
            if (destroyed || tiles.get(key) !== t) return;
            needTileUpdate = true;
            schedule();
          }, TILE_RETRY_MS + 50);
        } else if (t.tries === TILE_RETRY_MAX) {
          // 끝내 받지 못했습니다. 부른 쪽(app.js)이 까닭을 묻고 알릴 수 있게 한 번 알립니다(검증 P-04).
          stats.tilesFailed++;
          callSafely(opt.onTileError, { level: lv.level, tx: tx, ty: ty, url: opt.tileUrl(lv.level, tx, ty) });
        }
      };
      tiles.set(key, t);
      stats.tilesRequested++;
      img.src = opt.tileUrl(lv.level, tx, ty);
      return t;
    }

    /* 받지 못한 타일을 지금 다시 받아 봅니다(다시 받기 횟수도 처음부터 셉니다). */
    function retryTiles() {
      var failed = [];
      tiles.forEach(function (t) { if (t.state === 'error') failed.push(t); });
      failed.forEach(dropTile);
      needTileUpdate = true;
      schedule();
    }

    function touches(rect, r) {
      return rect.x < r.x1 && rect.x + rect.w > r.x0 && rect.y < r.y1 && rect.y + rect.h > r.y0;
    }

    /* 지금 배율에 맞는 단계의 보이는 타일을 받고, 쓰지 않는 타일을 버립니다.
       가장 거친 단계(타일 한두 장)는 언제나 둡니다. 새 단계 타일이 다 올 때까지는 앞 단계의 보이는 타일도 둡니다. */
    function updateTiles() {
      needTileUpdate = false;
      if (!image || vw <= 0 || vh <= 0 || typeof opt.tileUrl !== 'function') return;
      var tv = targetView();
      var now = win.performance.now();
      var li = chooseLevel(image.levels, tv.zoom, dpr);
      var wanted = new Set();
      var allReady = true;
      var i, t;
      var base = image.levels.length - 1;
      var baseTiles = visibleTiles(image.levels[base], 0, 0, image.width, image.height);
      for (i = 0; i < baseTiles.length; i++) {
        wanted.add(requestTile(base, baseTiles[i].tx, baseTiles[i].ty, now).key);
      }
      var r = viewRect(tv);
      var list = visibleTiles(image.levels[li], r.x0, r.y0, r.x1, r.y1);
      var cx = (r.x0 + r.x1) / 2;
      var cy = (r.y0 + r.y1) / 2;
      var lv = image.levels[li];
      list.forEach(function (p) {
        var q = tileRect(lv, p.tx, p.ty);
        p.d = Math.abs(q.x + q.w / 2 - cx) + Math.abs(q.y + q.h / 2 - cy);
      });
      list.sort(function (p, q) { return p.d - q.d; });      // 가운데에서 가까운 것부터 받습니다
      for (i = 0; i < list.length; i++) {
        t = requestTile(li, list[i].tx, list[i].ty, now);
        wanted.add(t.key);
        if (t.state !== 'ready') allReady = false;           // 받는 중이거나 받지 못했으면 앞 단계 그림을 그대로 둡니다
      }
      var cur = viewRect(view);
      var ready = 0;
      var loading = 0;
      tiles.forEach(function (tile, key) {
        if (!wanted.has(key)) {
          var keep = tile.state === 'ready' && (anim || !allReady) && (touches(tile.rect, cur) || touches(tile.rect, r));
          if (!keep) { dropTile(tile); return; }
        }
        if (tile.state === 'ready') ready++; else if (tile.state === 'loading') loading++;
      });
      stats.level = image.levels[li].level;
      stats.tilesReady = ready;
      stats.tilesLoading = loading;
    }

    function drawTiles() {
      dirtyTiles = false;
      var ctx = tctx;
      ctx.setTransform(1, 0, 0, 1, 0, 0);
      ctx.clearRect(0, 0, tileCanvas.width, tileCanvas.height);
      if (!image) return;
      var a = view.zoom * dpr;
      var ox = Math.round(view.x * a);
      var oy = Math.round(view.y * a);
      var smooth = view.zoom <= PIXEL_ZOOM;                  // 200 % 를 넘으면 픽셀을 흐리지 않습니다
      ctx.imageSmoothingEnabled = smooth;
      if (smooth) ctx.imageSmoothingQuality = 'low';
      tileCanvas.style.imageRendering = smooth ? 'auto' : 'pixelated';
      var W = tileCanvas.width;
      var H = tileCanvas.height;
      // 지금 배율에 맞는 단계의 보이는 타일이 다 왔으면 그 타일만 그립니다(밑에 깔 거친 그림을 그리지 않아 한 번만 칠합니다).
      // 하나라도 덜 왔으면 받은 타일을 모두, 거친 단계부터 그립니다.
      var li = chooseLevel(image.levels, view.zoom, dpr);
      var need = visibleTiles(image.levels[li], (ox - 1) / a, (oy - 1) / a, (ox + W + 1) / a, (oy + H + 1) / a);
      var only = need.length ? new Set() : null;
      for (var n = 0; only && n < need.length; n++) {
        var have = tiles.get(li + '/' + need[n].tx + '/' + need[n].ty);
        if (have && have.state === 'ready') only.add(have.key); else only = null;
      }
      var list = [];
      tiles.forEach(function (t) {
        if (t.state !== 'ready' || (only && !only.has(t.key))) return;
        var x0 = Math.round(t.lx0 * t.sx * a) - ox;
        var y0 = Math.round(t.ly0 * t.sy * a) - oy;
        var x1 = Math.round(t.lx1 * t.sx * a) - ox;
        var y1 = Math.round(t.ly1 * t.sy * a) - oy;
        if (x1 <= 0 || y1 <= 0 || x0 >= W || y0 >= H || x1 <= x0 || y1 <= y0) return;
        list.push({ t: t, x: x0, y: y0, w: x1 - x0, h: y1 - y0 });
      });
      list.sort(function (p, q) { return q.t.li - p.t.li; });   // 거친 단계를 밑에, 고운 단계를 위에
      for (var i = 0; i < list.length; i++) {
        var d = list[i];
        ctx.drawImage(d.t.img, d.x, d.y, d.w, d.h);
      }
      // 색 범주 겹쳐 보기: 타일 위, 윤곽·번호(겹침 캔버스) 아래. 그림 전체가 원본 [0, W) × [0, H) 를 덮으므로 타일과 같은
      // 식(원본 좌표 × a − ox)으로 놓습니다. 범주 경계를 흐리지 않게 가장 가까운 픽셀로 키웁니다. 분석 중에는 윤곽처럼 흐리게.
      if (category.image && category.alpha > 0) {
        ctx.save();
        ctx.imageSmoothingEnabled = false;
        ctx.globalAlpha = category.alpha * (show.dimmed ? 0.35 : 1);
        ctx.drawImage(category.image, -ox, -oy, Math.round(image.width * a), Math.round(image.height * a));
        ctx.restore();
      }
    }

    // -- 번호 알약: 한 번 그려 둔 그림을 찍습니다 ------------------------------------
    function resetSprites() {
      atlas.pages = [];
      atlas.map = new Map();
      atlas.cur = null;
      atlas.full = false;
      atlas.version++;
      atlas.metrics = null;
    }

    function textMetrics(ctx) {
      if (!atlas.metrics) {
        ctx.font = style.font;
        var m = ctx.measureText('0123456789');
        var up = m.actualBoundingBoxAscent;
        var down = m.actualBoundingBoxDescent;
        if (!isFinite(up) || !isFinite(down)) { up = style.fontPx * 0.72; down = 0; }
        atlas.metrics = { up: up, down: down };
      }
      return atlas.metrics;
    }

    /* 알약 하나를 (0, 0) 에서 w × h(CSS px) 로 그립니다. ctx 의 변환은 부르는 쪽이 정합니다. */
    function paintPill(ctx, w, h, parts, widths) {
      var m = textMetrics(ctx);
      ctx.globalAlpha = style.labelBgAlpha;
      ctx.fillStyle = style.labelBg;
      ctx.beginPath();
      var r = h / 2;
      ctx.moveTo(r, 0);
      ctx.arcTo(w, 0, w, h, r);
      ctx.arcTo(w, h, 0, h, r);
      ctx.arcTo(0, h, 0, 0, r);
      ctx.arcTo(0, 0, w, 0, r);
      ctx.closePath();
      ctx.fill();
      ctx.globalAlpha = 1;
      ctx.fillStyle = style.labelText;
      ctx.font = style.font;
      ctx.textAlign = 'left';
      ctx.textBaseline = 'alphabetic';
      var total = 0;
      var i;
      for (i = 0; i < widths.length; i++) total += widths[i] + (i ? PILL_GAP : 0);
      var x = (w - total) / 2;
      var base = (h + m.up - m.down) / 2;
      for (i = 0; i < parts.length; i++) {
        ctx.fillText(parts[i], x, base);
        x += widths[i] + PILL_GAP;
      }
    }

    function allocSlot(sw, sh) {
      var rowH = Math.ceil(PILL_H * dpr) + 2;
      var p = atlas.cur;
      if (p && p.x + sw > ATLAS_W) { p.x = 0; p.y += rowH; }
      if (!p || p.y + rowH > ATLAS_H) {
        if (atlas.pages.length >= ATLAS_MAX_PAGES) return null;
        var c = doc.createElement('canvas');
        c.width = ATLAS_W;
        c.height = ATLAS_H;
        p = { canvas: c, ctx: c.getContext('2d'), x: 0, y: 0 };
        atlas.pages.push(p);
        atlas.cur = p;
      }
      var slot = { page: p, x: p.x, y: p.y };
      p.x += sw;
      return slot;
    }

    /* 알약 그림. kind 는 'num'(번호, mark 가 INLINE_MARKS 의 글자이면 번호 옆에 붙임)·'mark'('?')·'tag'(글).
       돌려주는 것: {w, h(CSS px), sw, sh(기기 px), canvas, sx, sy} 또는 그려 둘 자리가 없으면 canvas 가 null 인 것. */
    function sprite(kind, text, mark) {
      var key = kind + '|' + text + '|' + (mark || '');
      var sp = atlas.map.get(key);
      if (sp) return sp;
      var parts = mark ? [text, mark] : [text];
      var h = kind === 'mark' ? MARK_H : PILL_H;
      var probe = (atlas.cur || { ctx: octx }).ctx;
      probe.save();
      probe.font = style.font;
      var widths = parts.map(function (s) { return probe.measureText(s).width; });
      probe.restore();
      var total = 0;
      for (var i = 0; i < widths.length; i++) total += widths[i] + (i ? PILL_GAP : 0);
      var w = Math.max(h, Math.ceil(total + (kind === 'mark' ? 2 : 2 * PILL_PAD)));
      var sw = Math.ceil(w * dpr);
      var sh = Math.ceil(h * dpr);
      sp = { w: sw / dpr, h: sh / dpr, sw: sw, sh: sh, canvas: null, sx: 0, sy: 0, parts: parts, widths: widths };
      var slot = allocSlot(sw + 2, sh + 2);
      if (slot) {
        var ctx = slot.page.ctx;
        ctx.setTransform(dpr, 0, 0, dpr, slot.x + 1, slot.y + 1);
        paintPill(ctx, sp.w, sp.h, parts, widths);
        sp.canvas = slot.page.canvas;
        sp.sx = slot.x + 1;
        sp.sy = slot.y + 1;
        atlas.map.set(key, sp);
      } else {
        atlas.full = true;        // 이번에는 바로 그리고, 다 그린 뒤 그려 둔 것을 비웁니다
      }
      return sp;
    }

    function stamp(ctx, sp, dx, dy) {
      if (sp.canvas) {
        ctx.drawImage(sp.canvas, sp.sx, sp.sy, sp.sw, sp.sh, dx, dy, sp.sw, sp.sh);
      } else {
        ctx.setTransform(dpr, 0, 0, dpr, dx, dy);
        paintPill(ctx, sp.w, sp.h, sp.parts, sp.widths);
        ctx.setTransform(1, 0, 0, 1, 0, 0);
      }
    }

    /* 알약을 보일지 견줄 너비(CSS px). FIT_NUMBER_ONLY 글자가 붙은 번호 알약은 번호만 있을 때의 너비(sprite 와 같은 셈). */
    function fitWidth(o, sp) {
      if (o.userExcluded || !sp.parts || sp.parts.length < 2 || FIT_NUMBER_ONLY.indexOf(o.mark) < 0) return sp.w;
      return Math.ceil(Math.max(PILL_H, Math.ceil(sp.widths[0] + 2 * PILL_PAD)) * dpr) / dpr;
    }

    function labelSprite(o) {
      var c = o.sp;
      if (c && c.version === atlas.version && c.excluded === o.userExcluded) return c.sp;
      var sp = o.userExcluded ? sprite('tag', o.label + ' ' + USER_EXCLUDED_WORD)
        : sprite('num', String(o.label), INLINE_MARKS.indexOf(o.mark) >= 0 ? o.mark : '');
      o.sp = { version: atlas.version, excluded: o.userExcluded, sp: sp };
      return sp;
    }

    // -- 윤곽 ------------------------------------------------------------------
    function objectPath(o, lod) {
      var p = o.paths[lod];
      if (p) return p;
      var s = lod > 0 ? simplifyOutline(o.xs, o.ys, lodTolerance(lod)) : o;
      var xs = s.xs;
      var ys = s.ys;
      p = new win.Path2D();
      p.moveTo(xs[0], ys[0]);
      for (var i = 1; i < xs.length; i++) p.lineTo(xs[i], ys[i]);
      p.closePath();
      o.paths[lod] = p;
      o.counts[lod] = xs.length;
      return p;
    }

    function styleOf(o) {
      if (selection.has(o.label)) return STYLE_SELECTED;
      if (hover === o.label) return STYLE_HOVER;
      if (o.userExcluded) return STYLE_THIN;
      return o.dashed ? STYLE_DASH : STYLE_SOLID;
    }

    /* 보이는 물체의 윤곽 경로를 깊이·꼴마다 나눠 담습니다. 경로는 물체마다 따로 둡니다.
       (합성 큰 사진으로 재 보니, 한 경로로 묶어 긋는 것보다 물체마다 긋는 편이 두 배쯤 빨랐습니다.) */
    function outlineGroups(vis, sty, lod) {
      var groups = [];
      var vertices = 0;
      for (var k = 0; k < vis.length; k++) {
        var o = objects[vis[k]];
        var d = depths[vis[k]];
        var g = groups[d];
        if (!g) g = groups[d] = { all: [], by: [] };
        var p = objectPath(o, lod);
        vertices += o.counts[lod];
        g.all.push(p);
        if (!g.by[sty[k]]) g.by[sty[k]] = [];
        g.by[sty[k]].push(p);
      }
      return { groups: groups, vertices: vertices };
    }

    function drawOverlay() {
      dirtyOverlay = false;
      var ctx = octx;
      var W = overlayCanvas.width;
      var H = overlayCanvas.height;
      ctx.setTransform(1, 0, 0, 1, 0, 0);
      ctx.globalAlpha = 1;
      ctx.globalCompositeOperation = 'source-over';
      ctx.clearRect(0, 0, W, H);
      stats.objectsDrawn = 0;
      stats.vertices = 0;
      stats.labelsDrawn = 0;
      stats.measureLines = 0;
      if (!image || !style) return;
      var zoom = view.zoom;
      var a = zoom * dpr;
      var ox = Math.round(view.x * a);
      var oy = Math.round(view.y * a);
      var u = 1 / zoom;                                   // 화면 1 px 의 사진 길이
      var pad = 8 * u;
      var x0 = ox / a - pad;
      var y0 = oy / a - pad;
      var x1 = (ox + W) / a + pad;
      var y1 = (oy + H) / a + pad;
      var i, k, o, s, d, g;

      // 1) 보이는 물체
      var seen = [];
      var vis = [];
      var sty = [];
      for (i = 0; i < objects.length; i++) {
        o = objects[i];
        if (o.x1 < x0 || o.x0 > x1 || o.y1 < y0 || o.y0 > y1) continue;
        seen.push(i);
        s = styleOf(o);
        if (show.outlines || s >= STYLE_HOVER) {
          vis.push(i);
          sty.push(s);
        }
      }

      // 2) 윤곽. 바깥 선을 먼저 긋고 물체 안쪽을 지워, 바깥 선이 물체 밖에만 남게 합니다(물체 안쪽에는 바깥 선이 없음).
      if (vis.length) {
        var lod = lodForZoom(zoom);
        var cache = outlineGroups(vis, sty, lod);
        var groups = cache.groups;
        var lines = style.lines;
        stats.objectsDrawn = vis.length;
        stats.vertices = cache.vertices;
        stats.lod = lod;
        ctx.setTransform(a, 0, 0, a, -ox, -oy);
        ctx.lineJoin = 'miter';                           // 픽셀 계단의 직각 모서리는 각지게, 더 뾰족한 모서리는 깎아서 잇습니다
        ctx.miterLimit = 2;
        ctx.lineCap = 'butt';
        ctx.fillStyle = style.labelBg;                    // 지울 때는 색과 상관없이 불투명하기만 하면 됩니다
        var list, j;
        /* 윤곽 경로는 픽셀 경계 위에 있습니다. 그 위에 가운데 맞춰 긋는 선은 기기 픽셀로 짝수 굵기여야 양쪽이
           픽셀 경계에 떨어집니다. 홀수 굵기(DPR 1 에서 고른 물체·마우스 올린 물체 3 px, 내가 뺀 물체 1 px)는 양쪽
           끝이 반 픽셀에 걸쳐 흐려지므로, 바깥으로 반 픽셀 밀어 긋습니다(검증 D-07): 바깥쪽 (굵기+1)/2, 안쪽
           (굵기-1)/2 기기 픽셀. half[s] 는 그 반 픽셀을 두 번 더한 길이(CSS px)이고, 짝수 굵기이면 0 입니다. */
        var half = [];
        for (s = 0; s < STYLE_COUNT; s++) {
          var wd = lines[s].w * dpr;
          half[s] = Math.abs(wd - Math.round(wd)) < 0.01 && Math.round(wd) % 2 === 1 ? 1 / dpr : 0;
        }
        var strokeLine = function (paths, line, width) {   // 점선이면 밑색을 먼저 깔고 그 위에 긋습니다
          ctx.lineWidth = width;
          if (line.under) {
            ctx.setLineDash([]);
            ctx.strokeStyle = line.under;
            for (var q = 0; q < paths.length; q++) ctx.stroke(paths[q]);
          }
          ctx.setLineDash(line.dash ? [line.dash * u, line.dash * u] : []);
          ctx.strokeStyle = line.color;
          for (var r = 0; r < paths.length; r++) ctx.stroke(paths[r]);
          ctx.setLineDash([]);
        };
        for (d = 0; d < groups.length; d++) {
          g = groups[d];
          if (!g) continue;
          ctx.setLineDash([]);
          for (s = 0; s < STYLE_COUNT; s++) {
            list = g.by[s];
            if (!list) continue;
            ctx.strokeStyle = lines[s].outerColor;
            ctx.lineWidth = (lines[s].w + half[s] + 2 * lines[s].outer) * u;
            for (j = 0; j < list.length; j++) ctx.stroke(list[j]);
          }
          // 홀수 굵기 선의 바깥쪽 몫: 한 픽셀 굵게 가운데 맞춰 긋고 아래에서 물체 안쪽을 지웁니다.
          for (s = 0; s < STYLE_COUNT; s++) {
            list = g.by[s];
            if (list && half[s]) strokeLine(list, lines[s], (lines[s].w + half[s]) * u);
          }
          ctx.globalCompositeOperation = 'destination-out';
          for (j = 0; j < g.all.length; j++) ctx.fill(g.all[j]);
          ctx.globalCompositeOperation = 'source-over';
        }
        // 2b) SG 길이 선·폭 선(SG 화면 단계 C, DESIGN 2.4 '계측 선'). 바깥 선을 지운 뒤, 안쪽(흰) 선 앞에 그립니다.
        //     그래야 물체 안쪽 지우기에 지워지지 않고, 선 끝이 윤곽 흰 선 아래로 들어갑니다. 번호 알약은 그 위입니다.
        if (show.measureLines && show.outlines) {
          drawMeasureLines(ctx, vis, a, ox, oy);
          ctx.setTransform(a, 0, 0, a, -ox, -oy);
        }
        for (s = 0; s < STYLE_COUNT; s++) {               // 고른 물체의 선이 맨 위에 오게 꼴 순서로
          for (d = 0; d < groups.length; d++) {
            g = groups[d];
            list = g && g.by[s];
            if (!list) continue;
            // 홀수 굵기 선의 안쪽 몫은 한 픽셀 가늘게 긋습니다(굵기가 1 이면 안쪽 몫이 없습니다).
            if (lines[s].w - half[s] > 0.01) strokeLine(list, lines[s], (lines[s].w - half[s]) * u);
          }
        }
        ctx.setLineDash([]);
      }

      ctx.setTransform(1, 0, 0, 1, 0, 0);

      // 3) 프로그램이 뺀 물체: 가는 점선 상자 + 이유 알약
      if (show.autoExcluded && autoExcluded.length) drawAutoExcluded(ctx, a, ox, oy, x0, y0, x1, y1);

      // 3b) 부분 영역(Phase 6): 물체 윤곽 다음, 번호 알약 앞. 윤곽 숨기기와 상관없이 그립니다
      if (regionPaths.length) drawRegions(ctx, a, ox, oy, x0, y0, x1, y1);

      // 4) 표본색 점(Phase 5). 번호 알약 아래에 그립니다(DESIGN 2.4 그리는 순서 '… → 번호 알약', Phase 8 P8-01).
      //    알약이 점을 거의 다 가리면 알약을 점 옆으로 비킵니다(drawLabel).
      var rings = samplePoints.length ? drawSamplePoints(ctx, a, ox, oy) : [];

      // 5) 분석 중·다시 분석 필요(dimmed): 여기까지 그린 앞 결과(윤곽·영역·표본 점)만 흐리게 합니다. 번호 알약은 흐리지
      //    않습니다(DESIGN 2.4 '흰 사진 위에서도 5.7:1', Phase 8 P8-21). 전에는 캔버스 전체를 CSS 투명도로 흐렸습니다.
      if (show.dimmed) {
        ctx.save();
        ctx.setTransform(1, 0, 0, 1, 0, 0);
        ctx.globalCompositeOperation = 'destination-in';
        ctx.globalAlpha = DIM_ALPHA;
        ctx.fillStyle = style.labelBg;                    // 색과 상관없이 불투명하기만 하면 됩니다
        ctx.fillRect(0, 0, W, H);
        ctx.restore();
      }

      // 6) 번호. 물체보다 알약이 크면 숨깁니다('△'·'싸' 는 번호만의 너비로 견줌, fitWidth). 고른 물체와 마우스를 올린
      //    물체는 언제나 보이고 맨 위에 그립니다. 다만 화면에 든 고른 물체가 SELECTED_LABELS_MAX 보다 많으면 고른 물체의
      //    알약도 물체 안에 들 때만 맨 위에 그립니다(마우스를 올린 물체는 그대로 언제나).
      var manySelected = 0;
      if (selection.size > SELECTED_LABELS_MAX) {
        for (k = 0; k < seen.length; k++) {
          if (selection.has(objects[seen[k]].label)) manySelected++;
        }
      }
      var fitSelected = manySelected > SELECTED_LABELS_MAX;
      var top = [];
      for (k = 0; k < seen.length; k++) {
        o = objects[seen[k]];
        var picked = selection.has(o.label);
        var always = picked || hover === o.label;
        if (!always && !show.numbers) continue;
        var sp = labelSprite(o);
        var fits = labelFits(fitWidth(o, sp), sp.h, o.inset, o.x1 - o.x0, o.y1 - o.y0, zoom);
        if (hover === o.label || (picked && (!fitSelected || fits))) {
          top.push(o);
        } else if (!picked && fits) {
          drawLabel(ctx, o, sp, a, ox, oy, rings);
        }
      }
      stats.selectedLabelsFit = fitSelected;
      for (k = 0; k < top.length; k++) drawLabel(ctx, top[k], labelSprite(top[k]), a, ox, oy, rings);

      // 7) 두 점 축척의 점과 잇는 선
      if (points.length) drawPoints(ctx, a, ox, oy);

      // 8) 그리는 중인 다각형(Phase 6): 맨 위
      if (regionDraft) drawRegionDraft(ctx, a, ox, oy);

      // 9) 끄는 중인 고르기 사각형(Phase 10 P10-5): 맨 위. 흐리게 하지 않습니다
      if (gesture && gesture.type === 'box' && gesture.moved) drawBox(ctx, gesture, a, ox, oy);

      if (atlas.full) resetSprites();
    }

    /* 고르기 사각형(DESIGN 2.4 '사각형 고르기'): 흰 선(틸블루 선 + 양쪽 바깥 흰 선 굵기)을 먼저 긋고 그 위에 틸블루 선을
       긋습니다. 채우지 않습니다(안의 낟알이 다 보이게). 꼭짓점은 사진 좌표로 쥐고 있어, 끄는 중에 휠로 확대해도 처음 누른
       사진 자리에 붙어 있습니다. 선이 흐려지지 않게 기기 픽셀에 맞춥니다(굵기가 홀수 기기 px 이면 반 픽셀 밉니다). */
    function drawBox(ctx, g, a, ox, oy) {
      var X0 = Math.round(Math.min(g.bx0, g.bx1) * a - ox);
      var X1 = Math.round(Math.max(g.bx0, g.bx1) * a - ox);
      var Y0 = Math.round(Math.min(g.by0, g.by1) * a - oy);
      var Y1 = Math.round(Math.max(g.by0, g.by1) * a - oy);
      var inner = Math.max(1, Math.round(style.boxLinePx * dpr));
      var outer = inner + 2 * Math.max(1, Math.round(style.boxOuterPx * dpr));
      ctx.save();
      ctx.setTransform(1, 0, 0, 1, 0, 0);
      ctx.globalAlpha = 1;
      ctx.globalCompositeOperation = 'source-over';
      ctx.setLineDash([]);
      ctx.lineJoin = 'miter';
      [[outer, style.boxOuter], [inner, style.boxLine]].forEach(function (pass) {
        var off = pass[0] % 2 === 1 ? 0.5 : 0;
        ctx.lineWidth = pass[0];
        ctx.strokeStyle = pass[1];
        ctx.strokeRect(X0 + off, Y0 + off, Math.max(0, X1 - X0), Math.max(0, Y1 - Y0));
      });
      ctx.restore();
    }

    /* 번호 알약(과 분리 의심 '?' 알약)을 물체 번호 자리에 찍습니다. rings 는 표본색 점의 기기 px 자리
       [{x, y, r}](drawSamplePoints 가 돌려줌)입니다. 알약이 점을 거의 다 가리면(점을 감싼 네모의 절반 넘게 덮으면)
       알약을 점 위로, 위에 자리가 없으면 아래로 비켜 둘 다 보이게 합니다(Phase 8 P8-01). */
    function drawLabel(ctx, o, sp, a, ox, oy, rings) {
      var cx = o.ax * a - ox;
      var cy = o.ay * a - oy;
      var dx = Math.round(cx - sp.sw / 2);
      var dy = Math.round(cy - sp.sh / 2);
      var ring = ringUnder(rings, dx, dy, sp.sw, sp.sh);
      if (ring) {
        var gap = Math.round(PILL_GAP * dpr);
        var up = Math.floor(ring.y - ring.r - gap - sp.sh);
        dy = up >= 0 ? up : Math.ceil(ring.y + ring.r + gap);
        cy = dy + sp.sh / 2;
      }
      stamp(ctx, sp, dx, dy);
      if (o.mark === '?' && !o.userExcluded) {            // 분리 의심: 번호 옆 작은 '?' 알약(지시선 없음)
        var q = sprite('mark', '?');
        stamp(ctx, q, dx + sp.sw + Math.round(PILL_GAP * dpr), Math.round(cy - q.sh / 2));
      }
      stats.labelsDrawn++;
    }

    /* 알약 네모(기기 px)가 절반 넘게 덮는 표본색 점. 없으면 null. */
    function ringUnder(rings, x, y, w, h) {
      if (!rings || !rings.length) return null;
      for (var i = 0; i < rings.length; i++) {
        var g = rings[i];
        var ix = Math.min(x + w, g.x + g.r) - Math.max(x, g.x - g.r);
        var iy = Math.min(y + h, g.y + g.r) - Math.max(y, g.y - g.r);
        if (ix > 0 && iy > 0 && ix * iy > 0.5 * (2 * g.r) * (2 * g.r)) return g;
      }
      return null;
    }

    function drawAutoExcluded(ctx, a, ox, oy, x0, y0, x1, y1) {
      var t = dpr;                                        // 화면 1 px
      var thin = style.lines[STYLE_THIN];
      var inner = new win.Path2D();
      var outer = new win.Path2D();
      var tags = [];
      for (var i = 0; i < autoExcluded.length; i++) {
        var e = autoExcluded[i];
        if (e.x1 < x0 || e.x0 > x1 || e.y1 < y0 || e.y0 > y1) continue;
        var bx0 = Math.round(e.x0 * a) - ox;
        var by0 = Math.round(e.y0 * a) - oy;
        var bx1 = Math.round(e.x1 * a) - ox;
        var by1 = Math.round(e.y1 * a) - oy;
        var w = thin.w * t;
        var b = thin.outer * t;
        inner.rect(bx0 - w / 2, by0 - w / 2, bx1 - bx0 + w, by1 - by0 + w);            // 상자 바로 밖의 점선
        outer.rect(bx0 - w - b / 2, by0 - w - b / 2, bx1 - bx0 + 2 * w + b, by1 - by0 + 2 * w + b);   // 그 바깥 검은 선
        if (e.tag) tags.push({ e: e, x0: bx0, y0: by0, x1: bx1, y1: by1 });
      }
      ctx.lineJoin = 'miter';
      ctx.setLineDash([]);
      ctx.strokeStyle = thin.outerColor;
      ctx.lineWidth = thin.outer * t;
      ctx.stroke(outer);
      ctx.lineWidth = thin.w * t;
      ctx.strokeStyle = thin.under;
      ctx.stroke(inner);
      ctx.setLineDash([thin.dash * t, thin.dash * t]);
      ctx.strokeStyle = thin.color;
      ctx.stroke(inner);
      ctx.setLineDash([]);
      var gap = Math.round(4 * t);
      var imageRight = Math.round(image.width * a) - ox;
      var imageBottom = Math.round(image.height * a) - oy;
      for (var k = 0; k < tags.length; k++) {
        var g = tags[k];
        // 상자가 화면에서 알약 높이보다 작으면 이유 글을 숨깁니다(작은 잡티 수백 개가 글로 덮이지 않게). 확대하면 보입니다.
        if (Math.max(g.x1 - g.x0, g.y1 - g.y0) < PILL_H * t) continue;
        var sp = sprite('tag', g.e.tag);
        var dx = g.x0;
        var dy;
        if (sp.sw + 2 * gap <= g.x1 - g.x0 && sp.sh + 2 * gap <= g.y1 - g.y0) {
          dx = g.x0 + gap;                                 // 상자 안 왼쪽 위(뺀 물체 위라 다른 물체를 가리지 않습니다)
          dy = g.y0 + gap;
        } else {
          dy = g.y1 + gap;                                 // 상자가 작으면 상자 아래, 사진 아래로 나가면 상자 위
          if (dy + sp.sh > imageBottom && g.y0 - gap - sp.sh >= -oy) dy = g.y0 - gap - sp.sh;
          // 사진 오른쪽·왼쪽 끝의 상자: 알약이 사진 밖으로 걸치지 않게 안으로 당깁니다
          if (dx + sp.sw > imageRight) dx = imageRight - sp.sw;
          if (dx < -ox) dx = -ox;
        }
        stamp(ctx, sp, dx, dy);
      }
    }

    /* SG 길이 선·폭 선(SG 화면 단계 C, DESIGN 2.4 '계측 선'). 흰 선 + 양쪽 검은 선이고 새 색을 쓰지 않습니다.
       굵기(CSS px)는 윤곽 흰 선에 맞춘 DESIGN 2.4 의 식(readStyle 의 measureWhite·measureBlack: 윤곽 흰 선 2 px 이면 흰 1 px
       + 양쪽 검정 1 px)이고 화면 배율과 상관없습니다. QA 그림(plantimg.qa._draw_measure_lines)처럼 모든 선의 검은 띠를
       먼저 긋고 그다음 흰 선을 그어, 길이 선과 폭 선이 만나는 곳에서 검은 띠가 다른 선의 흰 선을 끊지 않게 합니다.
       선분은 엔진 값 그대로입니다(윤곽 픽셀의 중심을 잇는 선). 끝은 자르듯 긋습니다(butt): 선 끝은 윤곽 픽셀 가운데,
       곧 물체 경계에서 반 픽셀 안쪽에 있고, 200 % 까지는 그 자리가 윤곽 흰 선(경계 안쪽 1 px) 밑에 들어가 선 끝이 윤곽에
       닿아 보입니다. 더 확대하면 선 끝과 윤곽 사이에 그 반 픽셀이 보입니다(SG 가 재는 자리 그대로). 둥근 끝은 쓰지
       않습니다: 검은 띠의 둥근 끝이 물체 안에 어두운 점으로 남고, 고해상 화면에서 그리기가 느렸습니다.
       기기 픽셀 좌표로 긋고, 선 굵기가 기기 픽셀 정수이면 끝점을 기기 픽셀 격자에 맞춥니다(홀수 굵기는 픽셀 가운데,
       짝수 굵기는 픽셀 경계. 가로·세로 선이 번지지 않게. 옮기는 거리는 기기 픽셀 반 개 이하입니다).
       선분마다 따로 긋습니다(한 경로로 묶어 긋는 것보다 물체 600개, 화면 배율 200 % 에서 두 배쯤 빨랐습니다).
       내가 뺀 물체는 그리지 않습니다(QA 그림과 같음). 프로그램이 뺀 물체와 잴 수 없는 물체는 선이 없습니다. */
    function drawMeasureLines(ctx, vis, a, ox, oy) {
      var white = style.measureWhite * dpr;
      var full = (style.measureWhite + 2 * style.measureBlack) * dpr;
      var snap = -1;                                       // 끝점을 맞출 자리: 0.5(픽셀 가운데), 0(픽셀 경계), -1(맞추지 않음)
      if (Math.abs(white - Math.round(white)) < 0.01 && Math.abs(full - Math.round(full)) < 0.01) {
        snap = Math.round(white) % 2 === 1 ? 0.5 : 0;
      }
      var place = function (v) { return snap < 0 ? v : Math.round(v - snap) + snap; };
      var segs = [];
      for (var k = 0; k < vis.length; k++) {
        var o = objects[vis[k]];
        var p = o.lines;
        if (!p || o.userExcluded) continue;
        for (var q = 0; q < 8; q += 4) {
          segs.push(place(p[q] * a - ox), place(p[q + 1] * a - oy), place(p[q + 2] * a - ox), place(p[q + 3] * a - oy));
        }
      }
      var n = segs.length / 4;
      stats.measureLines = n;
      if (!n) return;
      ctx.setTransform(1, 0, 0, 1, 0, 0);
      ctx.setLineDash([]);
      ctx.lineCap = 'butt';
      var pass = function (color, width) {
        ctx.strokeStyle = color;
        ctx.lineWidth = width;
        for (var i = 0; i < segs.length; i += 4) {
          ctx.beginPath();
          ctx.moveTo(segs[i], segs[i + 1]);
          ctx.lineTo(segs[i + 2], segs[i + 3]);
          ctx.stroke();
        }
      };
      pass(style.outlineOuter, full);
      pass(style.outline, white);
      ctx.beginPath();
    }

    function drawPoints(ctx, a, ox, oy) {
      var t = dpr;
      var r = 6 * t;
      var pts = points.map(function (p) { return [p[0] * a - ox, p[1] * a - oy]; });
      var white = style.outlinePx * t;
      var black = (style.outlinePx + 2 * style.outlineOuterPx) * t;
      var line = new win.Path2D();
      var rings = new win.Path2D();
      var dots = new win.Path2D();
      var i;
      if (pts.length === 2) {
        var dx = pts[1][0] - pts[0][0];
        var dy = pts[1][1] - pts[0][1];
        var len = Math.sqrt(dx * dx + dy * dy);
        var cut = r + black / 2;                           // 표식 안은 비워 눈금이 보이게 합니다
        if (len > 2 * cut) {
          line.moveTo(pts[0][0] + dx / len * cut, pts[0][1] + dy / len * cut);
          line.lineTo(pts[1][0] - dx / len * cut, pts[1][1] - dy / len * cut);
        }
      }
      for (i = 0; i < pts.length; i++) {
        rings.moveTo(pts[i][0] + r, pts[i][1]);
        rings.arc(pts[i][0], pts[i][1], r, 0, 2 * Math.PI);
        dots.moveTo(pts[i][0] + 1.5 * t, pts[i][1]);
        dots.arc(pts[i][0], pts[i][1], 1.5 * t, 0, 2 * Math.PI);
      }
      ctx.setLineDash([]);
      ctx.lineCap = 'butt';
      ctx.strokeStyle = style.outlineOuter;
      ctx.lineWidth = black;
      ctx.stroke(line);
      ctx.stroke(rings);
      ctx.lineWidth = 2 * style.outlineOuterPx * t;
      ctx.stroke(dots);
      ctx.strokeStyle = style.outline;
      ctx.lineWidth = white;
      ctx.stroke(line);
      ctx.stroke(rings);
      ctx.fillStyle = style.outline;
      ctx.fill(dots);
    }

    /* 표본 점: 중심은 원본 픽셀 (x, y) 의 가운데. 반지름은 스포이트 원 지름 9 px 가 확대 때 그대로 보이게 4.5·a, 작아도
       6 기기 px. 바깥 검은 고리 → 흰 고리 → 안을 잰 색으로 채움. 고른 범주의 점은 검은 고리 바깥에 틸블루
       (--photo-selected) 고리를 하나 더 그립니다. 색만으로 범주를 가르지 않도록 범주 이름은 범례·표본색 칸에 있습니다. */
    function drawSamplePoints(ctx, a, ox, oy) {
      var t = dpr;
      var r = Math.max(4.5 * a, 6 * t);
      var white = style.outlinePx * t;
      var black = (style.outlinePx + 2 * style.outlineOuterPx) * t;
      var placed = [];
      ctx.save();
      ctx.setLineDash([]);
      for (var i = 0; i < samplePoints.length; i++) {
        var p = samplePoints[i];
        var cx = (p.x + 0.5) * a - ox;
        var cy = (p.y + 0.5) * a - oy;
        if (cx < -r - 8 * t || cy < -r - 8 * t || cx > overlayCanvas.width + r + 8 * t
            || cy > overlayCanvas.height + r + 8 * t) continue;
        if (p.active) {
          ctx.beginPath();
          ctx.arc(cx, cy, r + black / 2 + t, 0, 2 * Math.PI);
          ctx.strokeStyle = style.selected;
          ctx.lineWidth = 2 * t;
          ctx.stroke();
        }
        ctx.beginPath();
        ctx.arc(cx, cy, r, 0, 2 * Math.PI);
        ctx.strokeStyle = style.outlineOuter;
        ctx.lineWidth = black;
        ctx.stroke();
        ctx.strokeStyle = style.outline;
        ctx.lineWidth = white;
        ctx.stroke();
        ctx.beginPath();
        ctx.arc(cx, cy, Math.max(0, r - white / 2), 0, 2 * Math.PI);
        ctx.fillStyle = p.color;
        ctx.fill();
        placed.push({ x: cx, y: cy, r: r + black / 2 + (p.active ? 3 * t : 0) });
      }
      ctx.restore();
      return placed;
    }

    /* 부분 영역 다각형을 사진 좌표 그대로(변환 a) 채우고 긋습니다. 채움은 regionFillAlpha 로 짝홀 규칙, 선은 알파 1 의
       regionLinePx 실선(기기 px 로 regionLinePx × dpr)입니다. 보이는 자리 밖의 다각형은 건너뜁니다. */
    function drawRegions(ctx, a, ox, oy, x0, y0, x1, y1) {
      var shown = [];
      for (var i = 0; i < regionPaths.length; i++) {
        var r = regionPaths[i];
        if (r.x1 < x0 || r.x0 > x1 || r.y1 < y0 || r.y0 > y1) continue;
        shown.push(r.path);
      }
      if (!shown.length) return;
      ctx.save();
      ctx.setTransform(a, 0, 0, a, -ox, -oy);
      ctx.setLineDash([]);
      ctx.lineJoin = 'round';
      ctx.globalAlpha = style.regionFillAlpha;
      ctx.fillStyle = style.regionFill;
      for (var k = 0; k < shown.length; k++) ctx.fill(shown[k], 'evenodd');
      ctx.globalAlpha = 1;
      ctx.strokeStyle = style.regionLine;
      ctx.lineWidth = style.regionLinePx * dpr / a;
      for (var j = 0; j < shown.length; j++) ctx.stroke(shown[j]);
      ctx.restore();
    }

    /* 그리는 중인 다각형: 이은 선(닫는 변은 긋지 않음)과 꼭짓점마다 작은 원(바깥 --photo-outline-outer, 안
       --photo-outline). 첫 꼭짓점은 반지름 5 px 로 크게 그려 닫는 자리를 보입니다. */
    function drawRegionDraft(ctx, a, ox, oy) {
      var pts = regionDraft.points;
      if (!pts.length) return;
      var t = dpr;
      ctx.save();
      ctx.setTransform(1, 0, 0, 1, 0, 0);
      ctx.setLineDash([]);
      ctx.globalAlpha = 1;
      if (pts.length > 1) {
        ctx.beginPath();
        for (var i = 0; i < pts.length; i++) {
          var sx = pts[i][0] * a - ox;
          var sy = pts[i][1] * a - oy;
          if (i === 0) ctx.moveTo(sx, sy); else ctx.lineTo(sx, sy);
        }
        ctx.lineJoin = 'round';
        ctx.strokeStyle = style.regionLine;
        ctx.lineWidth = style.regionLinePx * t;
        ctx.stroke();
      }
      for (var k = pts.length - 1; k >= 0; k--) {
        var cx = pts[k][0] * a - ox;
        var cy = pts[k][1] * a - oy;
        ctx.beginPath();
        ctx.arc(cx, cy, (k === 0 ? 5 : 3) * t, 0, 2 * Math.PI);
        ctx.fillStyle = style.outline;
        ctx.fill();
        ctx.strokeStyle = style.outlineOuter;
        ctx.lineWidth = style.outlineOuterPx * t;
        ctx.stroke();
      }
      ctx.restore();
    }

    /* 받은 점 목록 → [[x, y], ...](유한한 수만, min 개 이상). 하나라도 어긋나면 null */
    function cleanPolygon(list, min) {
      if (!Array.isArray(list) || list.length < min) return null;
      var out = [];
      for (var i = 0; i < list.length; i++) {
        var p = list[i];
        if (!p || !isFinite(p[0]) || !isFinite(p[1])) return null;
        out.push([Number(p[0]), Number(p[1])]);
      }
      return out;
    }

    /* 부분 영역 목록을 받아 다각형마다 Path2D 와 경계 상자를 만들어 둡니다(그릴 때마다 만들지 않게). */
    function setRegions(list) {
      regionPaths = [];
      var total = 0;
      for (var i = 0; i < (list || []).length; i++) {
        var pts = cleanPolygon(list[i] && list[i].points, 3);
        if (!pts) continue;
        if (total + pts.length > REGION_VERTEX_MAX) continue;      // 상한을 넘는 다각형은 그리지 않습니다
        total += pts.length;
        var path = new Path2D();
        var box = [Infinity, Infinity, -Infinity, -Infinity];
        for (var k = 0; k < pts.length; k++) {
          if (k === 0) path.moveTo(pts[k][0], pts[k][1]); else path.lineTo(pts[k][0], pts[k][1]);
          box = [Math.min(box[0], pts[k][0]), Math.min(box[1], pts[k][1]), Math.max(box[2], pts[k][0]),
                 Math.max(box[3], pts[k][1])];
        }
        path.closePath();
        regionPaths.push({ path: path, x0: box[0], y0: box[1], x1: box[2], y1: box[3] });
      }
    }

    function frame(now) {
      raf = 0;
      if (destroyed) return;
      syncDpr();
      if (anim) {
        stepAnimation(now);
        dirtyTiles = true;
        dirtyOverlay = true;
      }
      if (needTileUpdate) updateTiles();
      var t0 = win.performance.now();
      if (dirtyTiles) drawTiles();
      var t1 = win.performance.now();
      var drew = dirtyOverlay;
      if (dirtyOverlay) drawOverlay();
      var t2 = win.performance.now();
      stats.frames++;
      stats.tilesMs = t1 - t0;
      if (drew) {
        stats.overlayMs = t2 - t1;
        if (stats.overlayMs > stats.overlayMaxMs) stats.overlayMaxMs = stats.overlayMs;
      }
      if (anim) schedule();
    }

    // -- 누르기·끌기·휠·키보드 ----------------------------------------------------
    var pointers = new Map();       // pointerId → {x, y}(root 왼쪽 위 기준)
    // {type: 'pan'|'pinch'|'box', ...}. 'box' 는 사각형 고르기(Phase 10 P10-5)입니다: 고르기 방식(mode 'box')에서 누른
    // 끌기, 또는 보통 방식(mode 'pan')에서 Shift 를 누른 채 누른 끌기. 끌기 거리가 누르기 문턱(CLICK_SLOP_*) 안이면 끌기가
    // 아니라 지금과 같은 누르기입니다(Shift+누르기는 더하기). bx0·by0 은 누른 자리, bx1·by1 은 지금 자리(사진 좌표)입니다.
    // 점 찍기 방식(mode 'points': 자·표본·영역 그리기)에서는 Shift+끌기도 지금처럼 이동입니다.
    var gesture = null;

    function localPoint(e) {
      var rect = root.getBoundingClientRect();
      return [e.clientX - rect.left, e.clientY - rect.top];
    }

    function pick(ix, iy, slopPx) {
      if (!objects.length) return null;
      return hitTest(objects, ix, iy, slopPx / targetView().zoom, grid);
    }

    function updateCursor() {
      var c = 'grab';
      if (gesture && gesture.type === 'box') c = 'crosshair';
      else if (gesture && gesture.moved) c = 'grabbing';
      else if (mode === 'points' || mode === 'box') c = 'crosshair';
      else if (hover !== null && gesture === null && hoverFromPointer) c = 'pointer';
      if (root.style.cursor !== c) root.style.cursor = c;
    }

    var hoverFromPointer = false;

    function setHoverInternal(label, fromPointer) {
      hoverFromPointer = fromPointer && label !== null;
      if (label === hover) { updateCursor(); return false; }
      hover = label;
      dirtyOverlay = true;
      schedule();
      updateCursor();
      return true;
    }

    function onPointerDown(e) {
      syncDpr();
      if (!image) return;
      if (e.pointerType === 'mouse' && e.button !== 0) return;
      finishAnimation();
      var p = localPoint(e);
      pointers.set(e.pointerId, { x: p[0], y: p[1] });
      try { root.setPointerCapture(e.pointerId); } catch (err) { /* 이미 끝난 포인터 */ }
      if (pointers.size === 1) {
        var boxed = mode === 'box' || (mode === 'pan' && e.shiftKey);
        gesture = {
          type: boxed ? 'box' : 'pan', id: e.pointerId, startX: p[0], startY: p[1], lastX: p[0], lastY: p[1],
          moved: false,
          slop: e.pointerType === 'mouse' ? CLICK_SLOP_MOUSE : CLICK_SLOP_TOUCH,
          pickSlop: e.pointerType === 'mouse' ? PICK_SLOP_MOUSE : PICK_SLOP_TOUCH,
          additive: !!(e.ctrlKey || e.metaKey || e.shiftKey)
        };
        if (boxed) {
          var q = screenToImage(drawnView(), p[0], p[1]);
          gesture.bx0 = gesture.bx1 = q[0];
          gesture.by0 = gesture.by1 = q[1];
        }
      } else if (pointers.size === 2) {
        startPinch();
      }
      updateCursor();
    }

    /* 끄는 중인 고르기 사각형을 버립니다(두 번째 손가락, Esc, 방식 바꾸기, 사진 바꾸기). 아무것도 고르지 않습니다.
       누른 포인터는 그대로라 손을 뗄 때까지 아무 일도 하지 않습니다. */
    function cancelBox() {
      if (!gesture || gesture.type !== 'box') return false;
      var drawn = gesture.moved;
      gesture = null;
      if (drawn) invalidate(false);
      updateCursor();
      return true;
    }

    /* 사각형 안에 경계 상자가 모두 든 결과 물체를 지금 고른 것에 더하고 onSelect 로 알립니다(일부만 걸친 물체는 고르지
       않습니다). 경계 상자는 픽셀 모서리 좌표 [x0, x1) × [y0, y1) 이고, 사각형은 누른 자리와 뗀 자리의 사진 좌표입니다.
       labels 는 사각형 안의 물체 전부(이미 고른 것 포함, 번호가 작은 것부터)이고, info.box 가 참입니다. */
    function finishBox(g) {
      var x0 = Math.min(g.bx0, g.bx1);
      var x1 = Math.max(g.bx0, g.bx1);
      var y0 = Math.min(g.by0, g.by1);
      var y1 = Math.max(g.by0, g.by1);
      var labels = [];
      for (var i = 0; i < objects.length; i++) {
        var o = objects[i];
        if (o.x0 >= x0 && o.x1 <= x1 && o.y0 >= y0 && o.y1 <= y1) labels.push(o.label);
      }
      labels.sort(function (p, q) { return p - q; });
      for (var k = 0; k < labels.length; k++) selection.add(labels[k]);
      invalidate(false);
      callSafely(opt.onSelect, labels, { additive: true, box: true, selection: Array.from(selection),
        rect: [x0, y0, x1, y1] });
    }

    function startPinch() {
      cancelBox();                                         // 두 번째 손가락이 닿으면 사각형은 버리고 확대·이동입니다
      var ps = Array.from(pointers.values());
      var mx = (ps[0].x + ps[1].x) / 2;
      var my = (ps[0].y + ps[1].y) / 2;
      var p = screenToImage(view, mx, my);
      gesture = { type: 'pinch', moved: true, zoom: view.zoom, px: p[0], py: p[1],
        dist: Math.max(1, Math.hypot(ps[0].x - ps[1].x, ps[0].y - ps[1].y)) };
    }

    function onPointerMove(e) {
      if (!image) return;
      var p = localPoint(e);
      var held = pointers.get(e.pointerId);
      if (!held) {
        // 누르지 않고 움직임: 마우스를 올린 물체를 알립니다
        if (e.pointerType === 'touch' || gesture) return;
        var label = null;
        if (mode === 'pan' || mode === 'box') {
          var q = screenToImage(drawnView(), p[0], p[1]);
          label = pick(q[0], q[1], PICK_SLOP_MOUSE);
        }
        if (setHoverInternal(label, true)) callSafely(opt.onHover, label);
        return;
      }
      held.x = p[0];
      held.y = p[1];
      if (!gesture) return;
      if (gesture.type === 'pinch') {
        if (pointers.size < 2) return;
        var ps = Array.from(pointers.values());
        var mx = (ps[0].x + ps[1].x) / 2;
        var my = (ps[0].y + ps[1].y) / 2;
        var d = Math.max(1, Math.hypot(ps[0].x - ps[1].x, ps[0].y - ps[1].y));
        var z = clampZoom(gesture.zoom * d / gesture.dist);
        go(clamped(z, gesture.px - mx / z, gesture.py - my / z), false);
        return;
      }
      if (e.pointerId !== gesture.id) return;
      if (!gesture.moved) {
        if (Math.hypot(p[0] - gesture.startX, p[1] - gesture.startY) <= gesture.slop) return;
        gesture.moved = true;                              // 여기서부터는 끌어서 이동(또는 사각형)입니다
        updateCursor();
      }
      if (gesture.type === 'box') {
        boxTo(p[0], p[1]);
        return;
      }
      panBy(gesture.lastX - p[0], gesture.lastY - p[1]);
      gesture.lastX = p[0];
      gesture.lastY = p[1];
    }

    /* 끄는 중인 사각형의 지금 꼭짓점을 화면 점 (sx, sy) 로 옮깁니다(그려진 자리 기준). */
    function boxTo(sx, sy) {
      var q = screenToImage(drawnView(), sx, sy);
      gesture.bx1 = q[0];
      gesture.by1 = q[1];
      gesture.lastX = sx;
      gesture.lastY = sy;
      invalidate(false);
    }

    function onPointerUp(e) {
      var held = pointers.get(e.pointerId);
      if (!held) return;
      pointers.delete(e.pointerId);
      try { root.releasePointerCapture(e.pointerId); } catch (err) { /* 이미 풀림 */ }
      var g = gesture;
      if (g && g.type === 'pinch') {
        if (pointers.size === 1) {
          // 손가락 하나가 남으면 끌어서 이동으로 이어 갑니다(누르기로 치지 않음)
          var rest = pointers.entries().next().value;
          gesture = { type: 'pan', id: rest[0], startX: rest[1].x, startY: rest[1].y, lastX: rest[1].x, lastY: rest[1].y,
            moved: true, slop: 0, pickSlop: PICK_SLOP_TOUCH, additive: false };
        } else if (pointers.size === 0) {
          gesture = null;
        }
        updateCursor();
        return;
      }
      if (!g || e.pointerId !== g.id) return;
      if (g.type === 'box' && g.moved) {
        if (e.type !== 'pointercancel' && image) {
          var up = localPoint(e);
          boxTo(up[0], up[1]);                             // 뗀 자리까지(마지막 움직임 뒤에 조금 더 갔을 수 있음)
          gesture = null;
          updateCursor();
          finishBox(g);
        } else {
          cancelBox();
        }
        return;
      }
      gesture = null;
      updateCursor();
      if (e.type === 'pointercancel' || g.moved || !image) return;
      click(held.x, held.y, g);
    }

    function click(sx, sy, g) {
      // 화면에 그려진 자리와 똑같이 셈합니다(그릴 때 왼쪽 위를 기기 픽셀 정수에 맞추기 때문입니다).
      var p = screenToImage(drawnView(), sx, sy);
      if (mode === 'points') {
        if (p[0] >= 0 && p[1] >= 0 && p[0] <= image.width && p[1] <= image.height) callSafely(opt.onPoint, p[0], p[1]);
        return;
      }
      var label = pick(p[0], p[1], g.pickSlop);
      var labels = label === null ? [] : [label];
      if (g.additive) {
        if (label !== null) {
          if (selection.has(label)) selection.delete(label); else selection.add(label);
        }
      } else {
        selection = new Set(labels);
      }
      invalidate(false);
      callSafely(opt.onSelect, labels, { additive: g.additive, selection: Array.from(selection) });
    }

    function onPointerLeave(e) {
      if (pointers.has(e.pointerId)) return;
      if (hoverFromPointer && setHoverInternal(null, true)) callSafely(opt.onHover, null);
    }

    function onWheel(e) {
      if (!image) return;
      e.preventDefault();
      syncDpr();
      finishAnimation();
      var dy = e.deltaY;
      if (e.deltaMode === 1) dy *= 40; else if (e.deltaMode === 2) dy *= 800;
      var factor = Math.exp(-dy * (e.ctrlKey ? 0.01 : 0.002));   // 휠 한 칸(100)에 약 1.22배
      factor = Math.min(2, Math.max(0.5, factor));
      var p = localPoint(e);
      zoomAt(p[0], p[1], view.zoom * factor, false);
      // 사각형을 끄는 중이면 누른 자리는 사진에 붙어 있고, 지금 꼭짓점은 포인터 아래의 새 사진 자리입니다
      if (gesture && gesture.type === 'box' && gesture.moved) boxTo(gesture.lastX, gesture.lastY);
    }

    function onDoubleClick(e) {
      if (!image || mode === 'points') return;
      e.preventDefault();
      var p = localPoint(e);
      var tv = targetView();
      zoomAt(p[0], p[1], nextZoomStep(tv.zoom, 1, minZoom, MAX_ZOOM), true);
    }

    function onKeyDown(e) {
      if (!image || e.ctrlKey || e.metaKey || e.altKey) return;
      if (e.target !== container && !root.contains(e.target)) return;
      if (e.key === 'Escape') {
        // 끄는 중인 사각형만 버립니다(고르지 않음). 처리했으면 화면(app.js)의 Esc 는 받지 않습니다(defaultPrevented)
        if (cancelBox()) e.preventDefault();
        return;
      }
      var step = e.shiftKey ? KEY_PAN * 4 : KEY_PAN;
      switch (e.key) {
        case '+': case '=': zoomStep(1); break;
        case '-': case '_': zoomStep(-1); break;
        case '0': fit(); break;
        case 'ArrowLeft': finishAnimation(); panBy(-step, 0); break;
        case 'ArrowRight': finishAnimation(); panBy(step, 0); break;
        case 'ArrowUp': finishAnimation(); panBy(0, -step); break;
        case 'ArrowDown': finishAnimation(); panBy(0, step); break;
        default: return;
      }
      e.preventDefault();
    }

    // -- 밖에서 부르는 것 --------------------------------------------------------
    function wantsAnimation(o) { return !(o && o.animate === false); }

    function fit(o) {
      if (!image) return;
      if (vw <= 0) { pendingFit = true; return; }
      go(fitView(), wantsAnimation(o));
    }

    function zoomTo(zoom, o) {
      if (!image || !(zoom > 0)) return;
      zoomAt(vw / 2, vh / 2, zoom, wantsAnimation(o));
    }

    function zoomBy(factor, o) {
      if (!image || !(factor > 0)) return;
      zoomAt(vw / 2, vh / 2, targetView().zoom * factor, wantsAnimation(o));
    }

    /* 확대 단계(ZOOM_STEPS)를 한 칸 옮깁니다. direction > 0 이면 확대, < 0 이면 축소. 키보드 + − 가 씁니다. */
    function zoomStep(direction, o) {
      if (!image) return;
      zoomAt(vw / 2, vh / 2, nextZoomStep(targetView().zoom, direction, minZoom, MAX_ZOOM), wantsAnimation(o));
    }

    function centerOn(label, o) {
      var obj = byLabel.get(label);
      if (!image || !obj || vw <= 0) return false;
      var tv = targetView();
      var r = viewRect(tv);
      if (obj.x0 >= r.x0 && obj.x1 <= r.x1 && obj.y0 >= r.y0 && obj.y1 <= r.y1) return false;   // 다 보이면 그대로
      var cx = (obj.x0 + obj.x1) / 2;
      var cy = (obj.y0 + obj.y1) / 2;
      go(clamped(tv.zoom, cx - vw / (2 * tv.zoom), cy - vh / (2 * tv.zoom)), wantsAnimation(o));
      return true;
    }

    function setImage(info) {
      var ok = info && info.width > 0 && info.height > 0 && info.levels && info.levels.length;
      if (!ok) {
        if (!image) return;
        cancelBox();
        image = null;
        notifiedZoom = null;
        anim = null;
        clearTiles();
        clearObjects();
        points = [];
        category.image = null;
        samplePoints = [];
        setRegions([]);
        regionDraft = null;
        invalidate(true);
        return;
      }
      var key = [info.id, info.tile_version, info.width, info.height].join('|');
      var levels = info.levels.slice().sort(function (p, q) { return p.level - q.level; });
      if (image && image.key === key) {
        image.levels = levels;                              // 같은 사진: 보던 자리를 지킵니다
        return;
      }
      cancelBox();                                          // 끄던 사각형은 앞 사진의 자리입니다
      clearTiles();
      clearObjects();
      points = [];
      setRegions([]);
      regionDraft = null;
      anim = null;
      image = { key: key, width: info.width, height: info.height, levels: levels };
      notifiedZoom = null;
      measure();
      if (vw > 0 && vh > 0) {
        minZoom = fitZoom(image.width, image.height, vw, vh, FIT_PAD);
        view = fitView();
        pendingFit = false;
      } else {
        pendingFit = true;
      }
      invalidate(true);
      notifyZoom();
    }

    function clearObjects() {
      objects = [];
      byLabel = new Map();
      grid = null;
      depths = new Int32Array(0);
      autoExcluded = [];
      selection = new Set();
      hover = null;
      hoverFromPointer = false;
    }

    function setObjects(data) {
      if (!data) {
        clearObjects();
        invalidate(false);
        return;
      }
      var outlines = data.outlines instanceof Map ? data.outlines : (data.outlines ? decodeOutlines(data.outlines) : null);
      var list = prepareObjects(data.rows || [], outlines);
      var excluded = [];
      (data.autoExcluded || []).forEach(function (e) {
        if (!e || !e.bbox) return;
        excluded.push({ x0: e.bbox[0], y0: e.bbox[1], x1: e.bbox[0] + e.bbox[2], y1: e.bbox[1] + e.bbox[3],
          tag: e.tag ? String(e.tag) : '' });
      });
      objects = list;
      autoExcluded = excluded;
      byLabel = new Map();
      for (var i = 0; i < objects.length; i++) {
        objects[i].paths = [];
        objects[i].counts = [];
        objects[i].sp = null;
        byLabel.set(objects[i].label, objects[i]);
      }
      grid = buildGrid(objects);
      depths = nestingDepths(objects, grid);
      if (hover !== null && !byLabel.has(hover)) { hover = null; hoverFromPointer = false; }
      invalidate(false);
    }

    function setUserExcluded(labels) {
      var set = new Set(labels || []);
      for (var i = 0; i < objects.length; i++) objects[i].userExcluded = set.has(objects[i].label);
      invalidate(false);
    }

    function setSelection(labels) {
      var next = new Set(labels || []);
      if (next.size === selection.size) {
        var same = true;
        next.forEach(function (v) { if (!selection.has(v)) same = false; });
        if (same) return;
      }
      selection = next;
      invalidate(false);
    }

    function setHover(label) {
      setHoverInternal(label === undefined ? null : label, false);
    }

    function setOptions(o) {
      if (!o) return;
      var dimmedBefore = show.dimmed;
      ['outlines', 'numbers', 'autoExcluded', 'dimmed', 'measureLines'].forEach(function (k) {
        if (typeof o[k] === 'boolean') show[k] = o[k];
      });
      // 색 범주 겹쳐 보기(Phase 5). 그림·진하기가 바뀌면 타일 층을 다시 그립니다(분석 중 흐리게 하기도 타일 층에 그림)
      var tilesToo = category.image !== null && show.dimmed !== dimmedBefore;
      if ('categoryImage' in o) {
        var img = o.categoryImage;
        category.image = img && img.width > 0 && img.height > 0 ? img : null;
        tilesToo = true;
      }
      if (typeof o.categoryAlpha === 'number' && isFinite(o.categoryAlpha)) {
        category.alpha = Math.max(0, Math.min(1, o.categoryAlpha));
        tilesToo = true;
      }
      if ('samplePoints' in o) {
        samplePoints = (o.samplePoints || []).filter(function (p) {
          return p && isFinite(p.x) && isFinite(p.y) && typeof p.color === 'string' && /^#[0-9a-f]{6}$/.test(p.color);
        }).map(function (p) {
          return { x: Number(p.x), y: Number(p.y), color: p.color, active: !!p.active };
        });
      }
      // 부분 영역(Phase 6 설계 6.4): 빈 목록이나 null 이면 지웁니다
      if ('regions' in o) setRegions(Array.isArray(o.regions) ? o.regions : []);
      if ('regionDraft' in o) {
        var draft = o.regionDraft ? cleanPolygon(o.regionDraft.points, 1) : null;
        regionDraft = draft ? { points: draft } : null;
      }
      invalidate(tilesToo);
    }

    /* 'pan'(보통: 끌면 이동, Shift+끌면 사각형 고르기), 'points'(자·표본·영역 그리기의 점 찍기), 'box'(사각형 고르기를
       켬: 끌면 사각형 고르기. Phase 10 P10-5). 그 밖의 값은 'pan' 입니다. 방식이 바뀌면 끄던 사각형은 버립니다. */
    function setMode(next) {
      var was = mode;
      mode = next === 'points' || next === 'box' ? next : 'pan';
      if (mode !== was) cancelBox();
      if (mode === 'points' && hoverFromPointer && setHoverInternal(null, true)) callSafely(opt.onHover, null);
      updateCursor();
    }

    function setPoints(list) {
      points = (list || []).slice(0, 2).map(function (p) { return [Number(p[0]), Number(p[1])]; });
      invalidate(false);
    }

    function snapView(v) {
      // 그릴 때와 같은 자리: 보이는 왼쪽 위를 기기 픽셀 정수에 맞춘 값
      var a = v.zoom * dpr;
      return { zoom: v.zoom, x: Math.round(v.x * a) / a, y: Math.round(v.y * a) / a };
    }

    function snappedView() { return snapView(targetView()); }   // 움직임이 끝났을 때의 자리(밖에 알려 주는 값)

    function drawnView() { return snapView(view); }             // 지금 화면에 그려진 자리(누르기·가리키기에 씁니다)

    function failedTiles() {
      var n = 0;
      tiles.forEach(function (t) { if (t.state === 'error' && t.tries >= TILE_RETRY_MAX) n++; });
      return n;
    }

    function getState() {
      var tv = image ? snappedView() : { zoom: 1, x: 0, y: 0 };
      var loading = 0;
      tiles.forEach(function (t) { if (t.state === 'loading') loading++; });
      return {
        zoom: tv.zoom, x: tv.x, y: tv.y, width: vw, height: vh,
        minZoom: image ? minZoom : null, maxZoom: MAX_ZOOM, fit: image ? atFit() : false,
        imageWidth: image ? image.width : 0, imageHeight: image ? image.height : 0,
        devicePixelRatio: dpr, mode: mode, animating: !!anim, pendingTiles: loading,
        idle: !anim && !raf && loading === 0, pixelated: !!image && tv.zoom > PIXEL_ZOOM,
        selection: Array.from(selection), hover: hover, failedTiles: failedTiles(),
        measureLines: show.measureLines && show.outlines
      };
    }

    function getStats() {
      var out = {};
      Object.keys(stats).forEach(function (k) { out[k] = stats[k]; });
      out.objects = objects.length;
      out.tiles = tiles.size;
      out.atlasPages = atlas.pages.length;
      return out;
    }

    /* 기다리지 않고 지금 그립니다(시험·재기용). flush 를 주면 두 캔버스에서 1픽셀씩 읽어 그리기가 끝난 뒤에 시간을 잽니다.
       돌려주는 것: {tilesMs, overlayMs, totalMs} */
    function drawNow(o) {
      if (destroyed) return null;
      if (anim) { view = anim.to; anim = null; }
      if (raf) { win.cancelAnimationFrame(raf); raf = 0; }
      updateTiles();
      var t0 = win.performance.now();
      drawTiles();
      if (o && o.flush) tctx.getImageData(0, 0, 1, 1);
      var t1 = win.performance.now();
      drawOverlay();
      if (o && o.flush) octx.getImageData(0, 0, 1, 1);
      var t2 = win.performance.now();
      stats.tilesMs = t1 - t0;
      stats.overlayMs = t2 - t1;
      return { tilesMs: t1 - t0, overlayMs: t2 - t1, totalMs: t2 - t0 };
    }

    function redraw() {
      readStyle();
      resetSprites();
      measure();
      invalidate(true);
    }

    // -- 붙이기와 떼기 -----------------------------------------------------------
    var resizeObserver = null;
    var dprQuery = null;

    function onDprChange() {
      watchDpr();
      measure();
    }

    /* 기기 배율이 바뀌었는데 알림(미디어 질의의 change, ResizeObserver)이 오지 않은 때를 위한 확인입니다.
       그릴 때와 마우스가 들어올 때·누를 때·휠을 굴릴 때 봅니다. 바뀌었으면 캔버스 크기를 다시 맞춥니다. */
    function syncDpr() {
      if (destroyed || (win.devicePixelRatio || 1) === dpr) return;
      watchDpr();
      measure();
    }

    function watchDpr() {
      if (!win.matchMedia) return;
      if (dprQuery) dprQuery.removeEventListener('change', onDprChange);
      dprQuery = win.matchMedia('(resolution: ' + (win.devicePixelRatio || 1) + 'dppx)');
      dprQuery.addEventListener('change', onDprChange);
    }

    function onFontsChanged() {
      if (destroyed) return;
      readStyle();
      resetSprites();
      invalidate(false);
    }

    function onResize(entries) {
      measure(entries && entries.length ? entries[entries.length - 1] : null);
    }

    function onWindowResize() {
      measure(null);
    }

    function destroy() {
      if (destroyed) return;
      destroyed = true;
      if (raf) win.cancelAnimationFrame(raf);
      raf = 0;
      if (resizeObserver) resizeObserver.disconnect();
      win.removeEventListener('resize', onWindowResize);
      if (dprQuery) dprQuery.removeEventListener('change', onDprChange);
      if (doc.fonts && doc.fonts.removeEventListener) doc.fonts.removeEventListener('loadingdone', onFontsChanged);
      container.removeEventListener('keydown', onKeyDown);
      clearTiles();
      if (root.parentNode === container) container.removeChild(root);
    }

    readStyle();
    root.addEventListener('pointerdown', onPointerDown);
    root.addEventListener('pointermove', onPointerMove);
    root.addEventListener('pointerup', onPointerUp);
    root.addEventListener('pointercancel', onPointerUp);
    root.addEventListener('pointerleave', onPointerLeave);
    root.addEventListener('pointerenter', syncDpr);
    root.addEventListener('wheel', onWheel, { passive: false });
    root.addEventListener('dblclick', onDoubleClick);
    container.addEventListener('keydown', onKeyDown);
    if (typeof win.ResizeObserver === 'function') {
      resizeObserver = new win.ResizeObserver(onResize);
      try {
        resizeObserver.observe(root, { box: 'device-pixel-content-box' });   // 기기 픽셀 크기와 배율 변화를 함께 따라갑니다
      } catch (err) {
        resizeObserver.observe(root);
      }
    }
    win.addEventListener('resize', onWindowResize);         // 브라우저 확대·창 크기. 달라진 것이 없으면 measure 가 바로 돌아옵니다
    watchDpr();
    if (doc.fonts) {
      if (doc.fonts.load) doc.fonts.load(style.font, '0 가').then(onFontsChanged, function () {});
      if (doc.fonts.addEventListener) doc.fonts.addEventListener('loadingdone', onFontsChanged);
    }
    measure();

    return {
      setImage: setImage,
      setObjects: setObjects,
      setUserExcluded: setUserExcluded,
      setSelection: setSelection,
      setHover: setHover,
      setOptions: setOptions,
      setMode: setMode,
      setPoints: setPoints,
      fit: fit,
      zoomTo: zoomTo,
      zoomBy: zoomBy,
      zoomStep: zoomStep,
      centerOn: centerOn,
      getZoom: function () { return image ? targetView().zoom : 1; },
      getState: getState,
      getStats: getStats,
      imageToScreen: function (x, y) {
        var v = snappedView();
        return imageToScreen(v, x, y);
      },
      screenToImage: function (sx, sy) {
        var v = snappedView();
        return screenToImage(v, sx, sy);
      },
      hitTest: function (x, y) { return pick(x, y, 0); },
      redraw: redraw,
      retryTiles: retryTiles,
      drawNow: drawNow,
      destroy: destroy
    };
  }

  // ---------------------------------------------------------------------------
  // 내놓기: 브라우저에서는 전역 PlantimgViewer 하나, Node 에서는 순수 함수만
  // ---------------------------------------------------------------------------
  if (typeof module === 'object' && module && module.exports) {
    module.exports = pure;
  }
  if (typeof window !== 'undefined') {
    var api = { create: create };
    Object.keys(pure).forEach(function (k) { api[k] = pure[k]; });
    window.PlantimgViewer = api;
  }
})();
