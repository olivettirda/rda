"""물체 하나를 ImageJ 1.x 의 Analyze Particles 와 같은 방법으로 재는 내부 모듈입니다.

바깥에서는 plantimg.measure 의 함수만 부르십시오. 이 파일은 ImageJ 1.54p 자바 소스를
줄 단위로 따라 옮긴 것이라서, 식이 낯설어 보여도 '정리'하지 않는 것이 원칙입니다.
(상수 0.08333333, 1.772453851, 1.5707963267949 는 소스에 적힌 그대로입니다.)

옮긴 곳
- ij/gui/Wand.java  autoOutline(legacy 모드 + 임계값 모드 = 8-연결), traceEdge
- ij/gui/PolygonRoi.java  getTracedPerimeter
- ij/process/EllipseFitter.java  getEllipseParam, computeSums, getMoments
- ij/process/FloatPolygon.java  getConvexHull(결과 꼭짓점과 순서가 같도록)
- ij/gui/Roi.java  getFeretValues
- ij/plugin/filter/Analyzer.java  saveResults, getArea

좌표 약속(ImageJ 와 같습니다)
- 픽셀 (x, y) 는 꼭짓점 (x, y) 와 (x+1, y+1) 사이의 정사각형입니다.
- 윤곽 꼭짓점은 픽셀 모서리의 정수 좌표입니다.
"""

import math

import numpy as np

# 꼭짓점에서 본 네 픽셀과 네 걷는 방향(Wand.java 의 그림과 같습니다).
#   걷는 방향: 0 = 오른쪽, 1 = 위, 2 = 왼쪽, 3 = 아래
#   픽셀 방향: 0 = (x, y), 1 = (x, y-1), 2 = (x-1, y-1), 3 = (x-1, y)

_SQRT_PI = 1.772453851          # EllipseFitter.java 의 sqrtPi
_HALFPI = 1.5707963267949       # EllipseFitter.java 의 HALFPI
_TWELFTH = 0.08333333           # EllipseFitter.java 의 픽셀 크기 보정(1/12 의 근삿값)
_CHUNK = 1 << 21                # 큰 물체를 나눠 계산할 때 한 번에 다루는 원소 수


# ---------------------------------------------------------------------------
# 1. 윤곽 추적 (Wand.java)
# ---------------------------------------------------------------------------

def trace_outline(obj):
    """물체의 바깥 윤곽을 ImageJ 의 Wand 와 같은 순서로 추적합니다.

    obj 는 물체의 경계 상자에 꼭 맞게 잘라 낸 2차원 bool 배열이고, 8-연결 한 덩어리여야
    합니다. 돌려주는 값은 꼭짓점의 (xs, ys) 정수 배열이며 좌표는 잘라 낸 배열 기준입니다.

    ParticleAnalyzer 는 영상을 위에서 아래로, 왼쪽에서 오른쪽으로 훑다가 처음 만난 물체
    픽셀에서 wand.autoOutline(x, y, level1, level2, Wand.LEGACY_MODE) 를 부릅니다.
    임계값 모드이므로 fourConnected 는 거짓(8-연결)이고, legacy 모드이므로 traceEdge 를
    한 번만 부르고 끝냅니다. 시작점이 물체의 맨 윗줄에 있으므로 추적되는 것은 항상
    바깥 윤곽입니다.
    """
    h, w = obj.shape
    w2 = w + 2
    padded = np.zeros((h + 2, w2), dtype=np.uint8)
    padded[1:-1, 1:-1] = obj
    buf = padded.tobytes()          # buf[(y+1)*w2 + (x+1)] 이 inside(x, y) 입니다

    # autoOutline: 시작 픽셀에서 오른쪽으로 가며 물체가 끝나는 곳을 찾습니다.
    #   do {x++;} while (inside(x,y));
    row0 = buf[w2 + 1: w2 + 1 + w]
    start_x = row0.find(b"\x01")
    if start_x < 0:
        raise ValueError("잘라 낸 배열의 첫 줄에 물체 픽셀이 없습니다. 경계 상자에 맞게 잘라 주십시오.")
    x = start_x
    while True:
        x += 1
        if not buf[w2 + 1 + x]:
            break
    start_y = 0

    # traceEdge(x, y, fourConnected=false)
    #   if (inside(startX,startY)) startDirection = 1;
    #   else { startDirection = 3; startY++; }
    if buf[(start_y + 1) * w2 + (x + 1)]:
        start_direction = 1
    else:
        start_direction = 3
        start_y += 1

    # 꼭짓점 (x, y) 를 덧댄 배열의 한 줄 번호 v = (y+1)*w2 + (x+1) 로 들고 다닙니다.
    # 픽셀 방향별 위치: 0 → v, 1 → v-w2, 2 → v-w2-1, 3 → v-1
    # 걷는 방향별 이동: 0 → +1, 1 → -w2, 2 → -1, 3 → +w2
    pix = (0, -w2, -w2 - 1, -1)
    move = (1, -w2, -1, w2)
    v0 = (start_y + 1) * w2 + (x + 1)
    v = v0
    direction = start_direction
    points = []
    append = points.append
    while True:
        # 8-연결: 왼쪽으로 꺾을 수 있으면 꺾고, 아니면 곧게, 그것도 아니면 오른쪽으로.
        #   newDirection = direction + 1;
        #   do { if (inside(x, y, newDirection)) break; newDirection--; }
        #   while (newDirection >= direction);
        new_direction = (direction + 1) & 3
        if not buf[v + pix[new_direction]]:
            new_direction = direction
            if not buf[v + pix[new_direction]]:
                new_direction = (direction - 1) & 3
        if new_direction != direction:
            append(v)               # 방향이 바뀌는 곳만 꼭짓점으로 남깁니다(allPoints = false)
        v += move[new_direction]
        direction = new_direction
        if v == v0 and direction == start_direction:
            break
    pts = np.asarray(points, dtype=np.int64)
    ys, xs = np.divmod(pts, w2)
    xs -= 1
    ys -= 1
    # if (xpoints[0]!=x && !allPoints) addPoint(x, y);
    end_x = v0 % w2 - 1
    end_y = v0 // w2 - 1
    if int(xs[0]) != end_x:
        xs = np.append(xs, end_x)
        ys = np.append(ys, end_y)
    return xs, ys


# ---------------------------------------------------------------------------
# 2. 둘레 (PolygonRoi.getTracedPerimeter)
# ---------------------------------------------------------------------------

def traced_perimeter_parts(xs, ys):
    """getTracedPerimeter 의 세 정수(sumdx, sumdy, nCorners)를 돌려줍니다.

    둘레 = sumdx*w + sumdy*h - nCorners*((w+h) - sqrt(w*w + h*h)) 입니다(w, h = 픽셀 크기).
    길이 1 인 변이 계단처럼 이어지면 모서리를 하나 걸러 세므로, 꼭짓점의 순서와
    시작점이 값에 영향을 줍니다. 그래서 반복문을 소스 그대로 옮겼습니다.
    """
    xp = [int(t) for t in xs]
    yp = [int(t) for t in ys]
    n_points = len(xp)
    if n_points < 4:
        return 0, 0, 0
    sumdx = 0
    sumdy = 0
    n_corners = 0
    dx1 = xp[0] - xp[n_points - 1]
    dy1 = yp[0] - yp[n_points - 1]
    side1 = abs(dx1) + abs(dy1)     # 둘 중 하나는 0 입니다
    corner = False
    for i in range(n_points):
        nexti = i + 1
        if nexti == n_points:
            nexti = 0
        dx2 = xp[nexti] - xp[i]
        dy2 = yp[nexti] - yp[i]
        sumdx += abs(dx1)
        sumdy += abs(dy1)
        side2 = abs(dx2) + abs(dy2)
        if side1 > 1 or not corner:
            corner = True
            n_corners += 1
        else:
            corner = False
        dx1 = dx2
        dy1 = dy2
        side1 = side2
    return sumdx, sumdy, n_corners


def traced_perimeter(xs, ys):
    """픽셀 단위(w = h = 1)의 ImageJ 둘레입니다."""
    sumdx, sumdy, n_corners = traced_perimeter_parts(xs, ys)
    w = 1.0
    h = 1.0
    return sumdx * w + sumdy * h - (n_corners * ((w + h) - math.sqrt(w * w + h * h)))


# ---------------------------------------------------------------------------
# 3. 타원 (EllipseFitter.java)
# ---------------------------------------------------------------------------

def _moment_sums(obj):
    """EllipseFitter.computeSums 의 합계를 정수로 정확히 구합니다.

    소스는 픽셀을 하나씩 더하지만 더하는 값이 모두 정수라서(2^53 미만이면) 순서와
    관계없이 같은 값이 됩니다. 돌려주는 값: bitCount, xsum, ysum, x2sum, y2sum, xysum.
    좌표는 잘라 낸 배열 기준(0 부터)입니다.
    """
    h, w = obj.shape
    col_count = np.count_nonzero(obj, axis=0).astype(np.int64)
    row_count = np.count_nonzero(obj, axis=1).astype(np.int64)
    xs = np.arange(w, dtype=np.int64)
    ys = np.arange(h, dtype=np.int64)
    bit_count = int(row_count.sum())
    xsum = int((col_count * xs).sum())
    x2sum = int((col_count * xs * xs).sum())
    ysum = int((row_count * ys).sum())
    y2sum = int((row_count * ys * ys).sum())
    # xysum = Σ_y y · (그 줄의 x 합). 큰 물체는 줄 묶음으로 나눠 메모리를 아낍니다.
    xysum = 0
    step = max(1, _CHUNK // max(1, w))
    for a in range(0, h, step):
        block = obj[a:a + step]
        x_sum_of_line = block.astype(np.int64) @ xs
        xysum += int((x_sum_of_line * ys[a:a + step]).sum())
    return bit_count, xsum, ysum, x2sum, y2sum, xysum


def fit_ellipse(obj, left, top, has_mask):
    """EllipseFitter.getEllipseParam 을 그대로 옮긴 것입니다.

    돌려주는 값: (major, minor, angle, xCenter, yCenter). 길이는 픽셀 단위, 각도는 도입니다.
    has_mask 가 거짓이면(폭이나 높이가 1 인 물체. ParticleAnalyzer 가 마스크를 만들지
    않습니다) 소스의 'mask==null' 가지를 탑니다.
    """
    height, width = obj.shape
    if not has_mask:
        major = (width * 2) / _SQRT_PI
        minor = (height * 2) / _SQRT_PI
        angle = 0.0
        if major < minor:
            major, minor = minor, major
            angle = 90.0
        x_center = left + width / 2.0
        y_center = top + height / 2.0
        return major, minor, angle, x_center, y_center

    # computeSums()
    bit_count, xsum_i, ysum_i, x2sum_i, y2sum_i, xysum_i = _moment_sums(obj)
    xsum = float(xsum_i)
    ysum = float(ysum_i)
    x2sum = float(x2sum_i)
    y2sum = float(y2sum_i)
    xysum = float(xysum_i)

    # getMoments()
    x2sum += _TWELFTH * bit_count
    y2sum += _TWELFTH * bit_count
    n = float(bit_count)
    x1 = xsum / n
    y1 = ysum / n
    x2 = x2sum / n
    y2 = y2sum / n
    xy = xysum / n
    xm = x1
    ym = y1
    u20 = x2 - (x1 * x1)
    u02 = y2 - (y1 * y1)
    u11 = xy - x1 * y1

    # getEllipseParam()
    m4 = 4.0 * abs(u02 * u20 - u11 * u11)
    if m4 < 0.000001:
        m4 = 0.000001
    a11 = u02 / m4
    a12 = u11 / m4
    a22 = u20 / m4
    xoffset = xm
    yoffset = ym

    tmp = a11 - a22
    if tmp == 0.0:
        tmp = 0.000001
    theta = 0.5 * math.atan(2.0 * a12 / tmp)
    if theta < 0.0:
        theta += _HALFPI
    if a12 > 0.0:
        theta += _HALFPI
    elif a12 == 0.0:
        if a22 > a11:
            theta = 0.0
            tmp = a22
            a22 = a11
            a11 = tmp
        elif a11 != a22:
            theta = _HALFPI
    tmp = math.sin(theta)
    if tmp == 0.0:
        tmp = 0.000001
    z = a12 * math.cos(theta) / tmp
    major = math.sqrt(1.0 / abs(a22 + z))
    minor = math.sqrt(1.0 / abs(a11 - z))
    scale = math.sqrt(bit_count / (math.pi * major * minor))    # 넓이를 픽셀 수에 맞춥니다
    major = major * scale * 2.0
    minor = minor * scale * 2.0
    angle = 180.0 * theta / math.pi
    if angle == 180.0:
        angle = 0.0
    if major < minor:
        major, minor = minor, major
    x_center = left + xoffset + 0.5
    y_center = top + yoffset + 0.5
    return major, minor, angle, x_center, y_center


# ---------------------------------------------------------------------------
# 4. 볼록껍질 (FloatPolygon.getConvexHull 과 같은 꼭짓점·같은 순서)
# ---------------------------------------------------------------------------

def convex_hull(xs, ys):
    """윤곽 꼭짓점의 볼록껍질을 ImageJ 와 같은 순서로 돌려줍니다(정수 좌표 목록 둘).

    ImageJ 는 선물 포장(gift wrap) 방식으로, y 가 가장 작은 점 중 x 가 가장 작은 점에서
    시작해 화면에서 볼 때 시계 반대 방향(아래로 먼저)으로 돌고, 한 직선 위의 점은 가장
    먼 것만 남깁니다. 여기서는 같은 결과를 내는 단조 사슬(monotone chain) 방식을
    정수 연산으로 쓰고, 시작점과 도는 방향을 ImageJ 에 맞춥니다. 순서를 맞추는 이유는
    최대 지름이 같은 꼭짓점 쌍이 여럿일 때 ImageJ 가 먼저 만난 쌍을 고르기 때문입니다.
    """
    pts = sorted(set(zip((int(t) for t in xs), (int(t) for t in ys))))
    if len(pts) <= 2:
        hull = pts
    else:
        lower = []
        for p in pts:
            while len(lower) >= 2 and _cross(lower[-2], lower[-1], p) <= 0:
                lower.pop()
            lower.append(p)
        upper = []
        for p in reversed(pts):
            while len(upper) >= 2 and _cross(upper[-2], upper[-1], p) <= 0:
                upper.pop()
            upper.append(p)
        hull = lower[:-1] + upper[:-1]
        # 지금 순서는 (x 오른쪽, y 위쪽) 좌표계에서 시계 반대 방향입니다.
        # ImageJ 의 순서는 그 반대(영상 화면에서 시계 반대 방향)입니다.
        hull.reverse()
    start = min(range(len(hull)), key=lambda i: (hull[i][1], hull[i][0]))
    hull = hull[start:] + hull[:start]
    return [p[0] for p in hull], [p[1] for p in hull]


def _cross(o, a, b):
    return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])


def polygon_area(xs, ys):
    """Analyzer.getArea(Polygon) 과 같은 다각형 넓이(신발끈 공식)입니다.

    자바는 int 로 더하지만 여기서는 파이썬 정수라 넘침이 없습니다.
    """
    carea = 0
    n = len(xs)
    for i in range(n):
        iminus1 = i - 1
        if iminus1 < 0:
            iminus1 = n - 1
        carea += (xs[i] + xs[iminus1]) * (ys[i] - ys[iminus1])
    return abs(carea / 2.0)


# ---------------------------------------------------------------------------
# 5. Feret (Roi.getFeretValues) 와 최소 넓이 사각형
# ---------------------------------------------------------------------------

def feret_values(hx, hy, across=None):
    """Roi.getFeretValues 를 픽셀 단위(pw = ph = 1)로 옮긴 것입니다.

    hx, hy 는 convex_hull 이 돌려준 꼭짓점입니다. across 는 edge_calipers 가 돌려준
    변별 폭이고, 주지 않으면 여기서 구합니다(같은 계산을 두 번 하지 않으려는 것입니다).
    돌려주는 값: (Feret, FeretAngle, MinFeret, FeretX, FeretY).
    """
    x = np.asarray(hx, dtype=np.int64)
    y = np.asarray(hy, dtype=np.int64)
    n = x.size
    step = max(1, _CHUNK // max(1, n))

    # 최대 지름: 모든 쌍 (i < j) 중 거리가 가장 큰 것. 같으면 먼저 만난 쌍(소스의 '>' 비교).
    diameter_sqr = 0
    p1 = 0
    p2 = 0
    for a in range(0, n, step):
        b = min(n, a + step)
        dx = x[a:b, None] - x[None, :]
        dy = y[a:b, None] - y[None, :]
        dsqr = dx * dx + dy * dy
        # j <= i 인 칸은 0 으로 지웁니다(소스는 j = i+1 부터 봅니다).
        rows = np.arange(a, b)[:, None]
        dsqr[np.arange(n)[None, :] <= rows] = 0
        k = int(np.argmax(dsqr))                 # 줄 우선 순서로 처음 나오는 최댓값
        i_loc, j_loc = divmod(k, n)
        best = int(dsqr[i_loc, j_loc])
        if best > diameter_sqr:
            diameter_sqr = best
            p1 = a + i_loc
            p2 = j_loc
    if x[p1] > x[p2]:
        p1, p2 = p2, p1
    xf1 = float(x[p1])
    yf1 = float(y[p1])
    xf2 = float(x[p2])
    yf2 = float(y[p2])
    angle = (180.0 / math.pi) * math.atan2(yf1 - yf2, xf2 - xf1)
    if angle < 0.0:
        angle += 180.0
    feret = math.sqrt(float(diameter_sqr))

    if across is None:
        across, _ = edge_calipers(hx, hy, want_along=False)
    min_feret = float(across.min())
    return feret, angle, min_feret, xf1, yf1


def edge_calipers(hx, hy, want_along=True):
    """껍질의 변마다, 그 변에 캘리퍼스 한쪽을 댔을 때의 폭을 구합니다.

    Roi.getFeretValues 의 최소 지름 부분과 같은 순서로 계산합니다.
      xnorm = (y0 - yprev), ynorm = (xprev - x0) 를 길이 1 로 만든 뒤
      dist = (x1 - x0)*xnorm + (y1 - y0)*ynorm 의 최댓값(0 보다 클 때만)
    want_along 이 참이면 변과 나란한 방향으로 잰 껍질의 길이도 함께 돌려줍니다
    (최소 넓이 사각형에 씁니다).
    """
    xf = np.asarray(hx, dtype=np.float64)
    yf = np.asarray(hy, dtype=np.float64)
    n = xf.size
    xprev = np.concatenate((xf[-1:], xf[:-1]))      # i 번째 변은 꼭짓점 i-1 → i 입니다
    yprev = np.concatenate((yf[-1:], yf[:-1]))
    xnorm = yf - yprev
    ynorm = xprev - xf
    normalization = 1.0 / np.sqrt(xnorm * xnorm + ynorm * ynorm)
    xnorm = xnorm * normalization
    ynorm = ynorm * normalization
    max_dist = np.empty(n, dtype=np.float64)
    along = np.empty(n, dtype=np.float64) if want_along else None
    step = max(1, _CHUNK // max(1, n))
    for a in range(0, n, step):
        b = min(n, a + step)
        dx = xf[None, :] - xf[a:b, None]
        dy = yf[None, :] - yf[a:b, None]
        dist = dx * xnorm[a:b, None] + dy * ynorm[a:b, None]
        max_dist[a:b] = np.maximum(dist.max(axis=1), 0.0)
        if want_along:
            # 변의 방향 단위벡터는 법선 (xnorm, ynorm) 을 90도 돌린 (-ynorm, xnorm) 입니다.
            t = dy * xnorm[a:b, None] - dx * ynorm[a:b, None]
            along[a:b] = t.max(axis=1) - t.min(axis=1)
    return max_dist, along


def min_area_rect(across, along):
    """볼록껍질을 감싸는 넓이 최소의 회전 사각형의 (긴 변, 짧은 변)입니다.

    across, along 은 edge_calipers 가 돌려준 변별 폭과 길이입니다.
    넓이 최소 사각형은 반드시 껍질의 변 하나와 나란하므로(회전 캘리퍼스의 성질),
    변마다 사각형을 만들어 넓이가 가장 작은 것을 고릅니다. 넓이가 같은 사각형이
    여럿이면 긴 변이 가장 긴 것을 고릅니다. ImageJ 기본 측정에는 없는 항목입니다.
    """
    area = across * along
    smallest = float(area.min())
    tied = np.flatnonzero(area <= smallest * (1.0 + 1e-12))
    longer = np.maximum(across[tied], along[tied])
    k = int(tied[int(np.argmax(longer))])
    a = float(across[k])
    b = float(along[k])
    return (a, b) if a >= b else (b, a)


# ---------------------------------------------------------------------------
# 6. 물체 하나의 측정값 모으기 (ParticleAnalyzer.analyzeParticle, Analyzer.saveResults)
# ---------------------------------------------------------------------------

def measure_one(obj, bx, by):
    """8-연결 한 덩어리인 물체 하나를 재서 픽셀 단위 값의 dict 로 돌려줍니다.

    obj 는 경계 상자에 꼭 맞게 잘라 낸 2차원 bool 배열, (bx, by) 는 그 왼쪽 위 좌표입니다.
    """
    height, width = obj.shape

    # 윤곽(TRACED_ROI). 구멍은 추적하지 않으므로 둘레·Feret·볼록껍질은 바깥 윤곽 기준입니다.
    xs, ys = trace_outline(obj)

    # ParticleAnalyzer.analyzeParticle:
    #   if (r.width>1 && r.height>1) { 마스크를 만들고 floodFill 로 물체 픽셀만 칠합니다 }
    # 폭이나 높이가 1 이면 마스크가 없어서 경계 상자 전체를 물체로 봅니다(값은 같습니다).
    has_mask = width > 1 and height > 1

    # ImageStatistics.getRawStatistics: pixelCount = 마스크 안의 픽셀 수(구멍은 빠집니다)
    if has_mask:
        pixel_count = int(np.count_nonzero(obj))
    else:
        pixel_count = width * height
    area = float(pixel_count)

    # ImageStatistics.fitEllipse: major, minor, angle, 그리고 무게중심(xCentroid = ef.xCenter)
    major, minor, angle, x_centroid, y_centroid = fit_ellipse(obj, bx, by, has_mask)

    # Analyzer.saveResults
    perimeter = traced_perimeter(xs, ys)
    circularity = 0.0 if perimeter == 0.0 else 4.0 * math.pi * (area / (perimeter * perimeter))
    if circularity > 1.0:
        circularity = 1.0

    hx, hy = convex_hull(xs, ys)
    convex_area = polygon_area(hx, hy)
    across, along = edge_calipers(hx, hy, want_along=True)
    feret, feret_angle, min_feret, feret_x, feret_y = feret_values(hx, hy, across)
    rect_l, rect_w = min_area_rect(across, along)

    return {
        "Area": area,
        "X": float(x_centroid),
        "Y": float(y_centroid),
        "Perim.": float(perimeter),
        "BX": float(bx),
        "BY": float(by),
        "Width": float(width),
        "Height": float(height),
        "Major": float(major),
        "Minor": float(minor),
        "Angle": float(angle),
        "Circ.": float(circularity),
        "Feret": float(feret),
        "FeretX": float(feret_x + bx),
        "FeretY": float(feret_y + by),
        "FeretAngle": float(feret_angle),
        "MinFeret": float(min_feret),
        "AR": float(major / minor),
        "Round": float(4.0 * area / (math.pi * major * major)),
        "Solidity": float(pixel_count / convex_area),
        "RectL": float(rect_l),
        "RectW": float(rect_w),
    }
