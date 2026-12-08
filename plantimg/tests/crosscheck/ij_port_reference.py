"""ImageJ 1.54p Analyze Particles 의 두 번째(독립) 이식본입니다.

이 파일은 plantimg/measure.py 와 plantimg/_measure_imagej.py 를 읽기 전에
ImageJ 1.54p 자바 소스만 보고 줄 단위로 옮긴 것입니다. 빠르게 돌 필요가 없으므로
자바의 픽셀 반복문을 그대로 두었습니다. plantimg 의 어떤 코드도 불러오지 않습니다.

옮긴 자바 소스(괄호 안은 이 파일의 대응 부분)
- ij/plugin/filter/ParticleAnalyzer.java : analyze 의 훑기, analyzeParticle (analyze_particles)
- ij/gui/Wand.java : autoOutline(LEGACY_MODE | THRESHOLDED_MODE), traceEdge (_Wand)
- ij/gui/PolygonRoi.java : 생성자·finishPolygon·getTracedPerimeter·getFloatPolygon (_TracedRoi)
- ij/gui/Roi.java : getFeretValues·getConvexHull·getFloatConvexHull·toIntR (_TracedRoi)
- ij/process/FloatPolygon.java : getConvexHull (_float_convex_hull)
- ij/process/PolygonFiller.java : buildEdgeTable·fillByteProcessorMask (_PolygonFiller)
- ij/process/FloodFiller.java : particleAnalyzerFill (_FloodFiller)
- ij/process/ImageProcessor.java·ByteProcessor.java : setRoi·setMask·getMask·fill·getHistogram (_ByteProcessor)
- ij/process/ByteStatistics.java·ImageStatistics.java : 생성자·getRawStatistics·fitEllipse (_byte_statistics)
- ij/process/EllipseFitter.java : fit·getEllipseParam·computeSums·getMoments (_EllipseFitter)
- ij/plugin/filter/Analyzer.java : saveResults·getArea (_save_results)

가정(ImageJ 쪽 설정)
- 8비트 이진 영상, 물체 = 255, 임계 255~255 (ParticleAnalyzer.setThresholdLevels 의 level1 = level2 = 255, fillColor = 64).
- Analyze Particles 옵션: Include holes 꺼짐(floodFill = true), Exclude on edges 꺼짐, 크기 0~무한대, 원형도 0~1.
- Set Measurements: Area, Centroid, Perimeter, Bounding rectangle, Fit ellipse, Shape descriptors, Feret's diameter.
  Limit to threshold 는 꺼짐.
- 축척은 정사각 픽셀(pixelWidth = pixelHeight), 원점 0, Invert Y 꺼짐.

자바 자료형
- int 연산은 32비트 넘침을 그대로 흉내 냅니다(_i32).
- float 변수는 32비트로 반올림합니다(_f32).
- (int) 형변환은 0 쪽으로 버림, Math.floor 는 math.floor 입니다.
"""

import math
import struct

__all__ = ["analyze_particles", "IJ_KEYS"]

# ResultsTable 의 열 이름입니다.
IJ_KEYS = (
    "Area", "X", "Y", "Perim.", "BX", "BY", "Width", "Height",
    "Major", "Minor", "Angle", "Circ.", "Feret", "FeretX", "FeretY",
    "FeretAngle", "MinFeret", "AR", "Round", "Solidity",
)

_FILL_COLOR = 64      # ParticleAnalyzer.setThresholdLevels: fillColor = 64
_LEVEL1 = 255.0
_LEVEL2 = 255.0
_JAVA_INT_MAX = 2147483647
_JAVA_INT_MIN = -2147483648
_FLOAT_MAX = 3.4028234663852886e38
_DOUBLE_MAX = 1.7976931348623157e308


def _i32(v):
    """자바 int 의 32비트 넘침을 흉내 냅니다."""
    v &= 0xFFFFFFFF
    if v >= 0x80000000:
        v -= 0x100000000
    return v


def _f32(v):
    """자바 float(32비트)로 반올림한 값을 돌려줍니다."""
    return struct.unpack("<f", struct.pack("<f", float(v)))[0]


class _Rect(object):
    """java.awt.Rectangle 입니다."""

    def __init__(self, x, y, width, height):
        self.x = x
        self.y = y
        self.width = width
        self.height = height


class _ByteProcessor(object):
    """ij.process.ByteProcessor 중 입자 분석이 쓰는 부분만 옮겼습니다."""

    def __init__(self, width, height, pixels=None):
        self.width = width
        self.height = height
        if pixels is None:
            pixels = bytearray(width * height)
        self.pixels = pixels
        # ImageProcessor.resetRoi 와 같은 초기 상태입니다.
        self.roiX = 0
        self.roiY = 0
        self.roiWidth = width
        self.roiHeight = height
        self.mask = None
        self.fgColor = 0
        self.clipXMin = 0
        self.clipXMax = width - 1
        self.clipYMin = 0
        self.clipYMax = height - 1

    def duplicate(self):
        return _ByteProcessor(self.width, self.height, bytearray(self.pixels))

    def setValue(self, value):
        # ByteProcessor.setValue
        self.fgColor = int(value)
        if self.fgColor < 0:
            self.fgColor = 0
        if self.fgColor > 255:
            self.fgColor = 255

    def setColor(self, value):
        self.setValue(value)

    def getPixel(self, x, y):
        # ByteProcessor.getPixel: 영상 밖은 0 입니다.
        if 0 <= x < self.width and 0 <= y < self.height:
            return self.pixels[y * self.width + x] & 0xFF
        return 0

    def drawPixel(self, x, y):
        # ByteProcessor.drawPixel
        if self.clipXMin <= x <= self.clipXMax and self.clipYMin <= y <= self.clipYMax:
            self.pixels[y * self.width + x] = self.fgColor & 0xFF

    def getRoi(self):
        return _Rect(self.roiX, self.roiY, self.roiWidth, self.roiHeight)

    def setRoi(self, r):
        # ImageProcessor.setRoi(Rectangle) -> setRoi(int, int, int, int)
        x, y, rwidth, rheight = r.x, r.y, r.width, r.height
        if x < 0 or y < 0 or x + rwidth > self.width or y + rheight > self.height:
            # 추적한 윤곽은 항상 영상 안에 있으므로 이 갈래는 오지 않습니다.
            raise AssertionError("ROI 가 영상 밖으로 나갔습니다")
        self.roiX = x
        self.roiY = y
        self.roiWidth = rwidth
        self.roiHeight = rheight
        if self.mask is not None and (self.mask.width != self.roiWidth or self.mask.height != self.roiHeight):
            self.mask = None

    def setMask(self, mask):
        self.mask = mask

    def getMask(self):
        return self.mask

    def getMaskArray(self):
        return self.mask.pixels if self.mask is not None else None

    def fill(self, mask=None):
        # ByteProcessor.fill(ImageProcessor mask). mask 가 null 이면 fill() = ROI 사각형 전체.
        roiWidth, roiHeight = self.roiWidth, self.roiHeight
        roiX, roiY = self.roiX, self.roiY
        if mask is None:
            for y in range(roiY, roiY + roiHeight):
                i = y * self.width + roiX
                for _x in range(roiX, roiX + roiWidth):
                    self.pixels[i] = self.fgColor & 0xFF
                    i += 1
            return
        if mask.width != roiWidth or mask.height != roiHeight:
            mask = self.getMask()
            if mask is None or mask.width != roiWidth or mask.height != roiHeight:
                return
        mpixels = mask.pixels
        my = 0
        for y in range(roiY, roiY + roiHeight):
            i = y * self.width + roiX
            mi = my * roiWidth
            for _x in range(roiX, roiX + roiWidth):
                if mpixels[mi] != 0:
                    self.pixels[i] = self.fgColor & 0xFF
                mi += 1
                i += 1
            my += 1

    def getHistogram(self):
        # ByteProcessor.getHistogram() 과 getHistogram(ImageProcessor mask)
        histogram = [0] * 256
        if self.mask is not None:
            mask = self.mask
            rx, ry, rw, rh = self.roiX, self.roiY, self.roiWidth, self.roiHeight
            if mask.width != rw or mask.height != rh:
                raise ValueError("마스크 크기가 ROI 와 다릅니다")
            mpixels = mask.pixels
            my = 0
            for y in range(ry, ry + rh):
                i = y * self.width + rx
                mi = my * rw
                for _x in range(rx, rx + rw):
                    if mpixels[mi] != 0:
                        histogram[self.pixels[i] & 0xFF] += 1
                    mi += 1
                    i += 1
                my += 1
            return histogram
        for y in range(self.roiY, self.roiY + self.roiHeight):
            i = y * self.width + self.roiX
            for _x in range(self.roiX, self.roiX + self.roiWidth):
                histogram[self.pixels[i] & 0xFF] += 1
                i += 1
        return histogram


class _Wand(object):
    """ij.gui.Wand 입니다. ParticleAnalyzer 는 wandMode = LEGACY_MODE 로 부릅니다."""

    FOUR_CONNECTED = 4
    EIGHT_CONNECTED = 8
    LEGACY_MODE = 1
    THRESHOLDED_MODE = 256

    def __init__(self, ip):
        self.ip = ip
        self.bpixels = ip.pixels
        self.width = ip.width
        self.height = ip.height
        self.npoints = 0
        self.xpoints = []
        self.ypoints = []
        self.lowerThreshold = 0.0
        self.upperThreshold = 0.0
        self.xmin = 0
        self.allPoints = False     # Wand.allPoints 의 기본값입니다.

    def autoOutline(self, startX, startY, lower, upper, mode):
        # autoOutline(int, int, double, double, int)
        self.lowerThreshold = _f32(lower)
        self.upperThreshold = _f32(upper)
        self._autoOutline(startX, startY, 0.0, mode | self.THRESHOLDED_MODE)

    def _autoOutline(self, startX, startY, tolerance, mode):
        # autoOutline(int, int, double, int)
        if startX < 0 or startX >= self.width or startY < 0 or startY >= self.height:
            return
        thresholdMode = (mode & self.THRESHOLDED_MODE) != 0
        legacyMode = (mode & self.LEGACY_MODE) != 0 and tolerance == 0
        if not thresholdMode:
            startValue = self._getPixel(startX, startY)
            self.lowerThreshold = _f32(startValue - tolerance)
            self.upperThreshold = _f32(startValue + tolerance)
        x = startX
        y = startY
        if self._inside(x, y):
            seedX = x
            x += 1
            while self._inside(x, y):
                x += 1
        else:
            while True:
                x += 1
                if x >= self.width:
                    return
                if self._inside(x, y):
                    break
            seedX = x
        if legacyMode:
            fourConnected = (not thresholdMode) and (not self._isLine(x, y))
        else:
            fourConnected = (mode & self.FOUR_CONNECTED) != 0
        first = True
        while True:
            insideSelected = self._traceEdge(x, y, fourConnected)
            if legacyMode:
                return
            # 아래는 LEGACY_MODE 가 아닐 때만 오는 갈래입니다(입자 분석에서는 오지 않습니다).
            if insideSelected:
                if first:
                    return
                if self.xmin <= seedX:
                    raise NotImplementedError("LEGACY_MODE 가 아닌 갈래는 옮기지 않았습니다")
            first = False
            if not self._inside(x, y):
                while True:
                    x += 1
                    if x > self.width:
                        raise RuntimeError("Wand Malfunction")
                    if self._inside(x, y):
                        break
            x += 1
            while self._inside(x, y):
                x += 1

    def _traceEdge(self, startX, startY, fourConnected):
        self.npoints = 0
        self.xpoints = []
        self.ypoints = []
        self.xmin = self.width
        if self._inside(startX, startY):
            startDirection = 1
        else:
            startDirection = 3
            startY += 1
        x = startX
        y = startY
        direction = startDirection
        while True:
            if fourConnected:
                newDirection = direction
                while True:
                    if not self._insideDir(x, y, newDirection):
                        break
                    newDirection += 1
                    if not (newDirection < direction + 2):
                        break
                newDirection -= 1
            else:
                newDirection = direction + 1
                while True:
                    if self._insideDir(x, y, newDirection):
                        break
                    newDirection -= 1
                    if not (newDirection >= direction):
                        break
            if self.allPoints or newDirection != direction:
                self._addPoint(x, y)
            d = newDirection & 3
            if d == 0:
                x += 1
            elif d == 1:
                y -= 1
            elif d == 2:
                x -= 1
            else:
                y += 1
            direction = newDirection
            if not (x != startX or y != startY or (direction & 3) != startDirection):
                break
        if self.xpoints[0] != x and not self.allPoints:
            self._addPoint(x, y)
        return direction <= 0

    def _addPoint(self, x, y):
        self.xpoints.append(x)
        self.ypoints.append(y)
        self.npoints += 1
        if self.xmin > x:
            self.xmin = x

    def _inside(self, x, y):
        if x < 0 or x >= self.width or y < 0 or y >= self.height:
            return False
        value = self._getPixel(x, y)
        return value >= self.lowerThreshold and value <= self.upperThreshold

    def _insideDir(self, x, y, direction):
        d = direction & 3
        if d == 0:
            return self._inside(x, y)
        if d == 1:
            return self._inside(x, y - 1)
        if d == 2:
            return self._inside(x - 1, y - 1)
        return self._inside(x - 1, y)

    def _getPixel(self, x, y):
        if x < 0 or x >= self.width or y < 0 or y >= self.height:
            return float("nan")
        return float(self.bpixels[y * self.width + x] & 0xFF)

    def _isLine(self, xs, ys):
        r = 5
        xmin = xs
        xmax = xs + 2 * r
        if xmax >= self.width:
            xmax = self.width - 1
        ymin = ys - r
        if ymin < 0:
            ymin = 0
        ymax = ys + r
        if ymax >= self.height:
            ymax = self.height - 1
        area = 0
        insideCount = 0
        for x in range(xmin, xmax + 1):
            for y in range(ymin, ymax + 1):
                area += 1
                if self._inside(x, y):
                    insideCount += 1
        return float(insideCount) / area < 0.25


def _float_convex_hull(xpoints, ypoints, npoints):
    """ij.process.FloatPolygon.getConvexHull 입니다(선물 포장법, 반시계 방향)."""
    xx = [0.0] * npoints
    yy = [0.0] * npoints
    n2 = 0
    smallestY = _FLOAT_MAX
    for i in range(npoints):
        y = ypoints[i]
        if y < smallestY:
            smallestY = y
    smallestX = _FLOAT_MAX
    p1 = 0
    for i in range(npoints):
        x = xpoints[i]
        y = ypoints[i]
        if y == smallestY and x < smallestX:
            smallestX = x
            p1 = i
    pstart = p1
    while True:
        x1 = xpoints[p1]
        y1 = ypoints[p1]
        p2 = p1
        x2 = 0.0
        y2 = 0.0
        while True:
            p2 += 1
            if p2 == npoints:
                p2 = 0
            if p2 == p1:
                break
            x2 = xpoints[p2]
            y2 = ypoints[p2]
            if not (x2 == x1 and y2 == y1):
                break
        p3 = p2 + 1
        if p3 == npoints:
            p3 = 0
        if p2 != p1:
            while True:
                x3 = xpoints[p3]
                y3 = ypoints[p3]
                determinate = x1 * (y2 - y3) - y1 * (x2 - x3) + (y3 * x2 - y2 * x3)
                collinearAndFurther = False
                if determinate == 0 and p3 != p2:
                    d2sqr = (x2 - x1) * (x2 - x1) + (y2 - y1) * (y2 - y1)
                    d3sqr = (x3 - x1) * (x3 - x1) + (y3 - y1) * (y3 - y1)
                    collinearAndFurther = d3sqr > d2sqr
                if determinate > 0 or collinearAndFurther:
                    x2 = x3
                    y2 = y3
                    p2 = p3
                p3 += 1
                if p3 == npoints:
                    p3 = 0
                if p3 == p1:
                    break
        xx[n2] = _f32(x1)
        yy[n2] = _f32(y1)
        n2 += 1
        if p2 == p1:
            break
        p1 = p2
        if n2 > 1 and xpoints[p1] == xx[0] and ypoints[p1] == yy[0]:
            break
        if p1 == pstart:
            break
    return xx, yy, n2


class _TracedRoi(object):
    """new PolygonRoi(wand.xpoints, wand.ypoints, wand.npoints, Roi.TRACED_ROI) 입니다."""

    def __init__(self, xPoints, yPoints, nPoints):
        # PolygonRoi(int[], int[], int, int) + finishPolygon (정수 좌표 갈래)
        self.nPoints = nPoints
        self.xp = xPoints          # TRACED_ROI 는 배열을 복사하지 않습니다.
        self.yp = yPoints
        minx = min(self.xp[:nPoints])
        maxx = max(self.xp[:nPoints])
        miny = min(self.yp[:nPoints])
        maxy = max(self.yp[:nPoints])
        self.x = minx
        self.y = miny
        self.width = maxx - minx
        self.height = maxy - miny
        for i in range(nPoints):
            self.xp[i] = self.xp[i] - self.x
            self.yp[i] = self.yp[i] - self.y
        self.pw = 1.0              # roi.setImage(imp) 뒤의 imp.getCalibration()
        self.ph = 1.0

    def getBounds(self):
        return _Rect(self.x, self.y, self.width, self.height)

    def getLength(self):
        # PolygonRoi.getLength -> isTraced() -> getTracedPerimeter(imp)
        xp, yp, nPoints = self.xp, self.yp, self.nPoints
        if nPoints < 4:
            return 0.0
        sumdx = 0
        sumdy = 0
        nCorners = 0
        dx1 = xp[0] - xp[nPoints - 1]
        dy1 = yp[0] - yp[nPoints - 1]
        side1 = abs(dx1) + abs(dy1)
        corner = False
        for i in range(nPoints):
            nexti = i + 1
            if nexti == nPoints:
                nexti = 0
            dx2 = xp[nexti] - xp[i]
            dy2 = yp[nexti] - yp[i]
            sumdx = _i32(sumdx + abs(dx1))
            sumdy = _i32(sumdy + abs(dy1))
            side2 = abs(dx2) + abs(dy2)
            if side1 > 1 or not corner:
                corner = True
                nCorners += 1
            else:
                corner = False
            dx1 = dx2
            dy1 = dy2
            side1 = side2
        w = self.pw
        h = self.ph
        return sumdx * w + sumdy * h - (nCorners * ((w + h) - math.sqrt(w * w + h * h)))

    def getFloatPolygon(self):
        # PolygonRoi.getFloatPolygon 의 정수 좌표 갈래: xpoints2[i] = xp[i] + x (float)
        n = self.nPoints
        xpoints2 = [_f32(self.xp[i] + self.x) for i in range(n)]
        ypoints2 = [_f32(self.yp[i] + self.y) for i in range(n)]
        return xpoints2, ypoints2, n

    def getFloatConvexHull(self):
        # Roi.getFloatConvexHull -> getFloatPolygon("") -> FloatPolygon.getConvexHull
        xs, ys, n = self.getFloatPolygon()
        if n > 1:       # isArea() 는 TRACED_ROI 에서 참입니다.
            isClosed = xs[0] == xs[n - 1] and ys[0] == ys[n - 1]
            if isClosed:
                n -= 1
        return _float_convex_hull(xs, ys, n)

    def getConvexHull(self):
        # Roi.getConvexHull: toIntR = (int)Math.floor(v + 0.5)
        xs, ys, n = self.getFloatConvexHull()
        xi = [int(math.floor(xs[i] + 0.5)) for i in range(n)]
        yi = [int(math.floor(ys[i] + 0.5)) for i in range(n)]
        return xi, yi, n

    def getFeretValues(self):
        # Roi.getFeretValues
        pw = self.pw
        ph = self.ph
        xpts, ypts, npoints = self.getFloatConvexHull()
        if npoints == 0:
            return None
        a = [0.0] * 16
        p1 = 0
        p2 = 0
        diameterSqr = 0.0
        for i in range(npoints):
            for j in range(i + 1, npoints):
                dx = _f32(xpts[i] - xpts[j]) * pw
                dy = _f32(ypts[i] - ypts[j]) * ph
                dsqr = dx * dx + dy * dy
                if dsqr > diameterSqr:
                    diameterSqr = dsqr
                    p1 = i
                    p2 = j
        if xpts[p1] > xpts[p2]:
            p1, p2 = p2, p1
        xf1 = xpts[p1]
        yf1 = ypts[p1]
        xf2 = xpts[p2]
        yf2 = ypts[p2]
        angle = (180.0 / math.pi) * math.atan2((yf1 - yf2) * ph, (xf2 - xf1) * pw)
        if angle < 0.0:
            angle += 180.0
        a[0] = math.sqrt(diameterSqr)
        a[1] = angle
        a[3] = xf1
        a[4] = yf1
        a[8] = xpts[p1]
        a[9] = ypts[p1]
        a[10] = xpts[p2]
        a[11] = ypts[p2]
        x0 = xpts[npoints - 1]
        y0 = ypts[npoints - 1]
        minFeret = _DOUBLE_MAX
        xyEnd = [0.0] * 4
        xyEi = [0.0] * 4
        for i in range(npoints):
            xprev = x0
            yprev = y0
            x0 = xpts[i]
            y0 = ypts[i]
            xnorm = (y0 - yprev) * ph
            ynorm = (xprev - x0) * pw
            normalizationFactor = 1 / math.sqrt(xnorm * xnorm + ynorm * ynorm)
            xnorm *= normalizationFactor * pw
            ynorm *= normalizationFactor * ph
            maxDist = 0.0
            for j in range(npoints):
                x1 = xpts[j]
                y1 = ypts[j]
                dx = x1 - x0
                dy = y1 - y0
                dist = dx * xnorm + dy * ynorm
                if dist > maxDist:
                    maxDist = dist
                    xyEi[0] = x1
                    xyEi[1] = y1
                    xyEi[2] = xyEi[0] - (xnorm / pw * dist) / pw
                    xyEi[3] = xyEi[1] - (ynorm / ph * dist) / ph
            if maxDist < minFeret:
                minFeret = maxDist
                xyEnd = list(xyEi)
        a[2] = minFeret
        a[12:16] = xyEnd
        return a


class _PolygonFiller(object):
    """ij.process.PolygonFiller 의 정수 좌표 갈래입니다."""

    def setPolygon(self, x, y, n):
        self.x = x
        self.y = y
        self.n = n

    def _buildEdgeTable(self):
        n = self.n
        x = self.x
        y = self.y
        self.ex = [0.0] * n
        self.ey1 = [0] * n
        self.ey2 = [0] * n
        self.sedge = [0] * n
        self.aedge = [0] * n
        self.eslope = [0.0] * n
        self.yMin = _JAVA_INT_MAX
        self.yMax = _JAVA_INT_MIN
        self.edges = 0
        polyStart = 0
        for i in range(n):
            iplus1 = polyStart if i == n - 1 else i + 1
            y1 = y[i]
            y2 = y[iplus1]
            x1 = x[i]
            x2 = x[iplus1]
            if y1 == y2:
                continue
            if y1 > y2:
                y1, y2 = y2, y1
                x1, x2 = x2, x1
            slope = float(x2 - x1) / (y2 - y1)
            self.ex[self.edges] = x1 + 0.5 * slope + 1e-8
            self.ey1[self.edges] = y1
            self.ey2[self.edges] = y2
            self.eslope[self.edges] = slope
            if y1 < self.yMin:
                self.yMin = y1
            if y2 > self.yMax:
                self.yMax = y2
            self.edges += 1
        for i in range(self.edges):
            self.sedge[i] = i
        self.activeEdges = 0

    def getMask(self, width, height):
        mask = _ByteProcessor(width, height)
        pixels = mask.pixels
        self._buildEdgeTable()
        yStart = self.yMin if self.yMin > 0 else 0
        if self.yMin != 0:
            self._shiftXValuesAndActivate(yStart)
        for y in range(yStart, min(height, self.yMax + 1)):
            self._removeInactiveEdges(y)
            self._activateEdges(y)
            offset = y * width
            i = 0
            while i < self.activeEdges:
                x1 = int(self.ex[self.aedge[i]] + 0.5)
                if x1 < 0:
                    x1 = 0
                if x1 > width:
                    x1 = width
                x2 = int(self.ex[self.aedge[i + 1]] + 0.5)
                if x2 < 0:
                    x2 = 0
                if x2 > width:
                    x2 = width
                for xx in range(x1, x2):
                    pixels[offset + xx] = 255
                i += 2
            self._updateXCoordinates()
        return mask

    def _shiftXValuesAndActivate(self, yStart):
        for i in range(self.edges):
            index = self.sedge[i]
            if self.ey1[index] < yStart and self.ey2[index] >= yStart:
                self.ex[index] += self.eslope[index] * (yStart - self.ey1[index])
                self.aedge[self.activeEdges] = index
                self.activeEdges += 1
        self._sortActiveEdges()

    def _updateXCoordinates(self):
        x1 = -_DOUBLE_MAX
        isSorted = True
        for i in range(self.activeEdges):
            index = self.aedge[i]
            x2 = self.ex[index] + self.eslope[index]
            self.ex[index] = x2
            if x2 < x1:
                isSorted = False
            x1 = x2
        if not isSorted:
            self._sortActiveEdges()

    def _sortActiveEdges(self):
        for i in range(self.activeEdges):
            mn = i
            for j in range(i, self.activeEdges):
                if self.ex[self.aedge[j]] < self.ex[self.aedge[mn]]:
                    mn = j
            tmp = self.aedge[mn]
            self.aedge[mn] = self.aedge[i]
            self.aedge[i] = tmp

    def _removeInactiveEdges(self, y):
        i = 0
        while i < self.activeEdges:
            index = self.aedge[i]
            if y < self.ey1[index] or y >= self.ey2[index]:
                for j in range(i, self.activeEdges - 1):
                    self.aedge[j] = self.aedge[j + 1]
                self.activeEdges -= 1
            else:
                i += 1

    def _activateEdges(self, y):
        for i in range(self.edges):
            edge = self.sedge[i]
            if y == self.ey1[edge]:
                index = 0
                while index < self.activeEdges and self.ex[edge] > self.ex[self.aedge[index]]:
                    index += 1
                j = self.activeEdges - 1
                while j >= index:
                    self.aedge[j + 1] = self.aedge[j]
                    j -= 1
                self.aedge[index] = edge
                self.activeEdges += 1


class _FloodFiller(object):
    """ij.process.FloodFiller 의 particleAnalyzerFill 입니다."""

    def __init__(self, ip):
        self.ip = ip
        self.stack = []

    def _inParticle(self, x, y, level1, level2):
        v = self.ip.getPixel(x, y)
        return v >= level1 and v <= level2

    def _fillLine(self, ip, x1, x2, y):
        if x1 > x2:
            x1, x2 = x2, x1
        for x in range(x1, x2 + 1):
            ip.drawPixel(x, y)

    def particleAnalyzerFill(self, x, y, level1, level2, mask, bounds):
        ip = self.ip
        width = ip.width
        height = ip.height
        # (x==0 && y==0 && level1==0.0 && level2==255.0) 갈래는 임계 255~255 에서는 오지 않습니다.
        mask.setColor(0)
        saved = (mask.roiX, mask.roiY, mask.roiWidth, mask.roiHeight)
        mask.fill()
        assert saved == (0, 0, mask.width, mask.height)
        mask.setColor(255)
        self.stack = []
        self.stack.append((x, y))
        while True:
            if not self.stack:
                return
            x, y = self.stack.pop()
            if not self._inParticle(x, y, level1, level2):
                continue
            x1 = x
            x2 = x
            while self._inParticle(x1, y, level1, level2) and x1 >= 0:
                x1 -= 1
            x1 += 1
            while self._inParticle(x2, y, level1, level2) and x2 < width:
                x2 += 1
            x2 -= 1
            self._fillLine(mask, x1 - bounds.x, x2 - bounds.x, y - bounds.y)
            self._fillLine(ip, x1, x2, y)
            inScanLine = False
            if x1 > 0:
                x1 -= 1
            if x2 < width - 1:
                x2 += 1
            for i in range(x1, x2 + 1):
                if (not inScanLine) and y > 0 and self._inParticle(i, y - 1, level1, level2):
                    self.stack.append((i, y - 1))
                    inScanLine = True
                elif inScanLine and y > 0 and not self._inParticle(i, y - 1, level1, level2):
                    inScanLine = False
            inScanLine = False
            for i in range(x1, x2 + 1):
                if (not inScanLine) and y < height - 1 and self._inParticle(i, y + 1, level1, level2):
                    self.stack.append((i, y + 1))
                    inScanLine = True
                elif inScanLine and y < height - 1 and not self._inParticle(i, y + 1, level1, level2):
                    inScanLine = False


class _EllipseFitter(object):
    """ij.process.EllipseFitter 입니다."""

    HALFPI = 1.5707963267949

    def __init__(self):
        self.bitCount = 0          # 자바에서는 int 필드이고 fit 마다 새 객체를 씁니다.
        self.xsum = 0.0
        self.ysum = 0.0
        self.x2sum = 0.0
        self.y2sum = 0.0
        self.xysum = 0.0
        self.xm = 0.0
        self.ym = 0.0
        self.u20 = 0.0
        self.u02 = 0.0
        self.u11 = 0.0

    def fit(self, ip):
        self.mask = ip.getMaskArray()
        r = ip.getRoi()
        self.left = r.x
        self.top = r.y
        self.width = r.width
        self.height = r.height
        self._getEllipseParam()

    def _getEllipseParam(self):
        sqrtPi = 1.772453851
        width = self.width
        height = self.height
        if self.mask is None:
            self.major = (_i32(width * 2)) / sqrtPi
            self.minor = (_i32(height * 2)) / sqrtPi
            self.angle = 0.0
            self.theta = 0.0
            if self.major < self.minor:
                tmp = self.major
                self.major = self.minor
                self.minor = tmp
                self.angle = 90.0
                self.theta = math.pi / 2.0
            self.xCenter = self.left + width / 2.0
            self.yCenter = self.top + height / 2.0
            return
        self._computeSums()
        self._getMoments()
        u02, u20, u11 = self.u02, self.u20, self.u11
        m4 = 4.0 * abs(u02 * u20 - u11 * u11)
        if m4 < 0.000001:
            m4 = 0.000001
        a11 = u02 / m4
        a12 = u11 / m4
        a22 = u20 / m4
        xoffset = self.xm
        yoffset = self.ym
        tmp = a11 - a22
        if tmp == 0.0:
            tmp = 0.000001
        theta = 0.5 * math.atan(2.0 * a12 / tmp)
        if theta < 0.0:
            theta += self.HALFPI
        if a12 > 0.0:
            theta += self.HALFPI
        elif a12 == 0.0:
            if a22 > a11:
                theta = 0.0
                tmp = a22
                a22 = a11
                a11 = tmp
            elif a11 != a22:
                theta = self.HALFPI
        tmp = math.sin(theta)
        if tmp == 0.0:
            tmp = 0.000001
        z = a12 * math.cos(theta) / tmp
        major = math.sqrt(1.0 / abs(a22 + z))
        minor = math.sqrt(1.0 / abs(a11 - z))
        scale = math.sqrt(self.bitCount / (math.pi * major * minor))
        major = major * scale * 2.0
        minor = minor * scale * 2.0
        angle = 180.0 * theta / math.pi
        if angle == 180.0:
            angle = 0.0
        if major < minor:
            tmp = major
            major = minor
            minor = tmp
        self.major = major
        self.minor = minor
        self.angle = angle
        self.theta = theta
        self.xCenter = self.left + xoffset + 0.5
        self.yCenter = self.top + yoffset + 0.5

    def _computeSums(self):
        mask = self.mask
        width = self.width
        height = self.height
        self.xsum = 0.0
        self.ysum = 0.0
        self.x2sum = 0.0
        self.y2sum = 0.0
        self.xysum = 0.0
        for y in range(height):
            bitcountOfLine = 0
            xSumOfLine = 0
            offset = y * width
            for x in range(width):
                if mask[offset + x] != 0:
                    bitcountOfLine += 1
                    xSumOfLine = _i32(xSumOfLine + x)
                    self.x2sum += _i32(x * x)          # x * x 는 int 곱입니다.
            self.xsum += xSumOfLine
            self.ysum += _i32(bitcountOfLine * y)      # int * int 입니다.
            ye = float(y)
            xe = float(xSumOfLine)
            self.xysum += xe * ye
            self.y2sum += ye * ye * bitcountOfLine
            self.bitCount = _i32(self.bitCount + bitcountOfLine)

    def _getMoments(self):
        if self.bitCount == 0:
            return
        self.x2sum += 0.08333333 * self.bitCount
        self.y2sum += 0.08333333 * self.bitCount
        n = float(self.bitCount)
        x1 = self.xsum / n
        y1 = self.ysum / n
        x2 = self.x2sum / n
        y2 = self.y2sum / n
        xy = self.xysum / n
        self.xm = x1
        self.ym = y1
        self.u20 = x2 - (x1 * x1)
        self.u02 = y2 - (y1 * y1)
        self.u11 = xy - x1 * y1


class _Stats(object):
    pass


def _byte_statistics(ip, pw, ph):
    """new ByteStatistics(ip, measurements, calibration) 입니다(LIMIT 꺼짐, cTable 없음)."""
    st = _Stats()
    histogram = ip.getHistogram()
    # ImageStatistics.setup
    roi = ip.getRoi()
    rx, ry, rw, rh = roi.x, roi.y, roi.width, roi.height
    st.roiX = rx * pw              # cal.getX(rx) = (rx - xOrigin) * pixelWidth
    st.roiY = ry * ph              # cal.getY(ry, height) = (ry - yOrigin) * pixelHeight
    st.roiWidth = rw * pw
    st.roiHeight = rh * ph
    # ImageStatistics.getRawStatistics(0, 255)
    longPixelCount = 0
    for i in range(256):
        longPixelCount += histogram[i]
    st.pixelCount = _i32(longPixelCount)
    st.area = longPixelCount * pw * ph
    # ImageStatistics.fitEllipse (ELLIPSE 또는 SHAPE_DESCRIPTORS 가 켜져 있으면 불립니다)
    ef = _EllipseFitter()
    ef.fit(ip)
    psize = pw if (abs(pw - ph) / pw) < .01 else 0.0
    st.major = ef.major * psize
    st.minor = ef.minor * psize
    st.angle = ef.angle
    st.xCentroid = ef.xCenter * pw   # cal.getX
    st.yCentroid = ef.yCenter * ph   # cal.getY
    return st


def _polygon_area(xpoints, ypoints, npoints):
    """Analyzer.getArea(Polygon) 입니다. carea 는 int 입니다."""
    carea = 0
    for i in range(npoints):
        iminus1 = i - 1
        if iminus1 < 0:
            iminus1 = npoints - 1
        carea = _i32(carea + _i32(_i32(xpoints[i] + xpoints[iminus1]) * _i32(ypoints[i] - ypoints[iminus1])))
    return abs(carea / 2.0)


def _save_results(stats, roi):
    """Analyzer.saveResults 입니다."""
    row = {}
    row["Area"] = stats.area
    row["X"] = stats.xCentroid
    row["Y"] = stats.yCentroid
    perimeter = roi.getLength()
    row["Perim."] = perimeter
    circularity = 0.0 if perimeter == 0.0 else 4.0 * math.pi * (stats.area / (perimeter * perimeter))
    if circularity > 1.0:
        circularity = 1.0
    row["Circ."] = circularity
    hx, hy, hn = roi.getConvexHull()
    convexArea = _polygon_area(hx, hy, hn)
    row["AR"] = stats.major / stats.minor
    row["Round"] = 4.0 * stats.area / (math.pi * stats.major * stats.major)
    row["Solidity"] = stats.pixelCount / convexArea
    row["BX"] = stats.roiX
    row["BY"] = stats.roiY
    row["Width"] = stats.roiWidth
    row["Height"] = stats.roiHeight
    row["Major"] = stats.major
    row["Minor"] = stats.minor
    row["Angle"] = stats.angle
    a = roi.getFeretValues()
    row["Feret"] = a[0]
    row["FeretAngle"] = a[1]
    row["MinFeret"] = a[2]
    row["FeretX"] = a[3]
    row["FeretY"] = a[4]
    return row


def analyze_particles(mask, pixel_size=1.0, return_debug=False):
    """이진 마스크를 ImageJ 1.54p Analyze Particles 와 같은 순서·같은 값으로 잽니다.

    mask: 2차원 배열(행의 목록이나 numpy 배열). 0 이 아닌 값이 물체입니다.
    pixel_size: 픽셀 한 변의 길이(예: mm/px). ImageJ 의 pixelWidth = pixelHeight 에 해당합니다.
    돌려주는 값: 물체마다 IJ_KEYS 를 가진 dict 의 목록(ImageJ 결과표의 행 순서).
    return_debug 가 참이면 dict 에 'XStart', 'YStart', '_pixelCount', '_polygon' 을 더합니다.
    """
    height = len(mask)
    width = len(mask[0]) if height else 0
    pixels = bytearray(width * height)
    for y in range(height):
        row = mask[y]
        off = y * width
        for x in range(width):
            if row[x]:
                pixels[off + x] = 255
    ip = _ByteProcessor(width, height, pixels)
    pw = float(pixel_size)
    ph = float(pixel_size)
    level1 = _LEVEL1
    level2 = _LEVEL2
    fillColor = _FILL_COLOR

    # ParticleAnalyzer.analyze
    r = ip.getRoi()
    wand = _Wand(ip)
    pf = _PolygonFiller()
    ipf = ip.duplicate()
    ipf.setValue(fillColor)
    ff = _FloodFiller(ipf)
    results = []
    for y in range(r.y, r.y + r.height):
        offset = y * width
        for x in range(r.x, r.x + r.width):
            value = float(pixels[offset + x] & 255)
            if value >= level1 and value <= level2:
                results.append(_analyze_particle(x, y, ip, wand, pf, ff, level1, level2, fillColor, pw, ph, return_debug))
    return results


def _analyze_particle(x, y, ip, wand, pf, ff, level1, level2, fillColor, pw, ph, return_debug):
    """ParticleAnalyzer.analyzeParticle 입니다."""
    wand.autoOutline(x, y, level1, level2, _Wand.LEGACY_MODE)
    if wand.npoints == 0:
        raise RuntimeError("wand error: %d %d" % (x, y))
    roi = _TracedRoi(wand.xpoints, wand.ypoints, wand.npoints)
    r = roi.getBounds()
    if r.width > 1 and r.height > 1:
        pf.setPolygon(roi.xp, roi.yp, roi.nPoints)
        ip.setMask(pf.getMask(r.width, r.height))
        ff.particleAnalyzerFill(x, y, level1, level2, ip.getMask(), r)   # floodFill = true
    ip.setRoi(r)
    ip.setValue(fillColor)
    stats = _byte_statistics(ip, pw, ph)
    mask = ip.getMask()
    roi.pw = pw        # roi.setImage(imp): 둘레와 Feret 에 축척이 들어갑니다.
    roi.ph = ph
    row = _save_results(stats, roi)
    if return_debug:
        row["XStart"] = x
        row["YStart"] = y
        row["_pixelCount"] = stats.pixelCount
        row["_polygon"] = [(roi.xp[i] + roi.x, roi.yp[i] + roi.y) for i in range(roi.nPoints)]
        row["_mask_is_null"] = mask is None
    ip.setRoi(r)
    ip.fill(mask)
    return row
